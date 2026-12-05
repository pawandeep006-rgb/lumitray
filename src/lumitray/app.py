from __future__ import annotations

import logging
import time

from lumitray.camera import CameraUnavailableError
from lumitray.camera_recovery import CameraErrorInfo, classify_camera_error
from lumitray.config import AppConfig
from lumitray.estimator import InvalidFrameError
from lumitray.models import PowerState, SampleResult
from lumitray.policy import BrightnessPolicy
from lumitray.release import debug_logging_enabled


class LumiTrayService:
    def __init__(
        self,
        config: AppConfig,
        sampler,
        power_monitor,
        brightness,
        config_store=None,
        clock=time.monotonic,
    ):
        self.config = config
        self.sampler = sampler
        self.power_monitor = power_monitor
        self.brightness = brightness
        self.config_store = config_store
        self._clock = clock
        self.policy = BrightnessPolicy(config)
        self.pause_until = 0.0
        self.last_applied: int | None = None
        self.failures = 0
        self.last_camera_error: CameraErrorInfo | None = None
        self.last_result = SampleResult(
            status="starting", power=PowerState.UNKNOWN.value
        )
        self.logger = logging.getLogger(__name__)

    def now(self) -> float:
        return self._clock()

    def _power_state(self) -> PowerState:
        try:
            return self.power_monitor.power_state()
        except Exception:
            return PowerState.UNKNOWN

    def _finish(
        self,
        result: SampleResult,
        failed: bool = False,
        camera_error: CameraErrorInfo | None = None,
    ) -> SampleResult:
        self.failures = self.failures + 1 if failed else 0
        self.last_result = result
        if camera_error is not None:
            self.last_camera_error = camera_error
        elif result.status in {"adjusted", "unchanged"}:
            self.last_camera_error = None
        self.logger.info(
            "status=%s power=%s luminance=%s current=%s target=%s changed=%s message=%s",
            result.status,
            result.power,
            result.luminance,
            result.current_brightness,
            result.target_brightness,
            result.changed,
            result.message,
        )
        if debug_logging_enabled(self.config) and result.luminance is not None:
            self.logger.info(
                "debug luminance=%.6f current_brightness=%s target_brightness=%s "
                "changed=%s acquisition_seconds=%.3f",
                result.luminance,
                result.current_brightness,
                result.target_brightness,
                result.changed,
                result.acquisition_seconds or 0.0,
            )
        return result

    def run_once(self) -> SampleResult:
        power = self._power_state()
        if not self.config.enabled:
            return self._finish(SampleResult("disabled", power.value))
        if self.config.disable_on_battery and power == PowerState.BATTERY:
            return self._finish(SampleResult("battery_skipped", power.value))
        now = self.now()
        if self.pause_until > now:
            return self._finish(SampleResult("paused", power.value))

        try:
            current = self.brightness.get_brightness()
        except Exception as error:
            return self._finish(
                SampleResult("brightness_error", power.value, message=str(error)),
                failed=True,
            )

        if (
            self.last_applied is not None
            and abs(current - self.last_applied) > self.config.deadband_percent
        ):
            self.pause_until = now + self.config.manual_pause_seconds
            return self._finish(
                SampleResult(
                    "manual_override",
                    power.value,
                    current_brightness=current,
                    message="Automatic adjustment paused for 15 minutes",
                )
            )

        try:
            sample = self.sampler.sample()
        except (CameraUnavailableError, InvalidFrameError, OSError) as error:
            info = classify_camera_error(error)
            return self._finish(
                SampleResult(
                    "camera_error",
                    power.value,
                    current_brightness=current,
                    message=info.technical_message,
                    error_category=info.category.value,
                ),
                failed=True,
                camera_error=info,
            )

        self.last_camera_error = None
        try:
            target = self.policy.choose_brightness(sample.luminance, current)
            if target is None:
                return self._finish(
                    SampleResult(
                        "unchanged",
                        power.value,
                        sample.luminance,
                        current,
                        current,
                        False,
                        sample.acquisition_seconds,
                    )
                )
            self.brightness.set_brightness(target)
        except Exception as error:
            return self._finish(
                SampleResult(
                    "brightness_error",
                    power.value,
                    sample.luminance,
                    current,
                    message=str(error),
                    acquisition_seconds=sample.acquisition_seconds,
                ),
                failed=True,
            )

        self.last_applied = target
        return self._finish(
            SampleResult(
                "adjusted",
                power.value,
                sample.luminance,
                current,
                target,
                True,
                sample.acquisition_seconds,
            )
        )

    def reset_camera(self) -> None:
        reset = getattr(self.sampler, "reset", None)
        if not callable(reset):
            return
        try:
            reset()
        except Exception:
            self.logger.warning("Camera reset failed", exc_info=True)

    def pause(self) -> None:
        self.pause_until = self.now() + self.config.manual_pause_seconds

    def resume(self) -> None:
        self.pause_until = 0.0
        self.last_applied = None
        self.policy.reset_smoothing()

    def set_enabled(self, enabled: bool) -> None:
        self.config.enabled = enabled
        self.resume()
        self._save()

    def adjust_bias(self, delta: int) -> int:
        self.config.bias_percent = max(-100, min(100, self.config.bias_percent + delta))
        self.policy.reset_smoothing()
        self._save()
        return self.config.bias_percent

    def quick_calibrate(self) -> int:
        sample = self.sampler.sample()
        brightness = self.brightness.get_brightness()
        self.config.add_calibration_point(sample.luminance, brightness)
        self.policy.reset_smoothing()
        self._save()
        return brightness

    def reload_config(self) -> AppConfig:
        if self.config_store is not None:
            self.config = self.config_store.load()
        self.policy = BrightnessPolicy(self.config)
        self.last_applied = None
        return self.config

    def apply_saved_settings(self) -> SampleResult:
        self.reload_config()
        return self.run_once()

    def _save(self) -> None:
        if self.config_store is not None:
            self.config_store.save(self.config)

    def camera_error_info(self) -> CameraErrorInfo | None:
        return self.last_camera_error

    def error_detail_text(self) -> str | None:
        if self.last_camera_error is None:
            return None
        return (
            f"{self.last_camera_error.user_message} "
            f"{self.last_camera_error.technical_message}"
        )

    def status_text(self) -> str:
        result = self.last_result
        if self.last_camera_error is not None:
            text = f"Camera Error: {self.last_camera_error.tooltip} · {result.power}"
        else:
            text = f"{result.status.replace('_', ' ').title()} · {result.power}"
        if self.pause_until > self.now():
            remaining = max(0, round((self.pause_until - self.now()) / 60))
            text += f" · resumes in {remaining} min"
        return text
