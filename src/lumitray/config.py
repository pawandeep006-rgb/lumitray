from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _bounded_int(value: Any, default: int, low: int, high: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        return default
    return max(low, min(high, value))


def validate_brightness_limits(minimum: int, maximum: int) -> None:
    if (
        type(minimum) is not int
        or type(maximum) is not int
        or not 5 <= minimum < maximum <= 100
    ):
        raise ValueError("Brightness limits must satisfy 5 <= minimum < maximum <= 100")


def validate_capture_interval_minutes(minutes: int) -> None:
    if type(minutes) is not int or not 1 <= minutes <= 10:
        raise ValueError("Capture interval must be an integer from 1 to 10 minutes")


@dataclass
class AppConfig:
    capture_interval_minutes: int = 2
    disable_on_battery: bool = True
    debug_mode: bool = False
    camera_index: int = 0
    enabled: bool = True
    bias_percent: int = 0
    smoothing_factor: float = 0.35
    deadband_percent: int = 3
    max_step_percent: int = 8
    manual_pause_seconds: int = 900
    autostart: bool = False
    min_brightness_percent: int = 70
    max_brightness_percent: int = 100
    calibration_points: list[tuple[float, int]] = field(default_factory=list)

    def __post_init__(self) -> None:
        validate_brightness_limits(
            self.min_brightness_percent, self.max_brightness_percent
        )
        validate_capture_interval_minutes(self.capture_interval_minutes)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AppConfig:
        defaults = cls()
        capture_interval = _bounded_int(
            raw.get("capture_interval_minutes"),
            defaults.capture_interval_minutes,
            1,
            10,
        )
        bias = raw.get("bias_percent", defaults.bias_percent)
        smoothing = raw.get("smoothing_factor", defaults.smoothing_factor)
        deadband = raw.get("deadband_percent", defaults.deadband_percent)
        max_step = raw.get("max_step_percent", defaults.max_step_percent)
        camera_index = raw.get("camera_index", defaults.camera_index)
        pause = raw.get("manual_pause_seconds", defaults.manual_pause_seconds)
        minimum = raw.get("min_brightness_percent", defaults.min_brightness_percent)
        maximum = raw.get("max_brightness_percent", defaults.max_brightness_percent)
        try:
            validate_brightness_limits(minimum, maximum)
        except ValueError:
            minimum = defaults.min_brightness_percent
            maximum = defaults.max_brightness_percent

        points: list[tuple[float, int]] = []
        raw_points = raw.get("calibration_points", [])
        if isinstance(raw_points, list):
            for point in raw_points:
                try:
                    luminance, brightness = point
                    points.append(
                        (
                            round(_clamp(float(luminance), 0.0, 1.0), 4),
                            round(_clamp(float(brightness), 0.0, 100.0)),
                        )
                    )
                except (TypeError, ValueError):
                    continue

        return cls(
            capture_interval_minutes=capture_interval,
            disable_on_battery=raw.get("disable_on_battery", True) is not False,
            debug_mode=raw.get("debug_mode", False) is True,
            camera_index=max(0, camera_index) if isinstance(camera_index, int) else 0,
            enabled=raw.get("enabled", True) is not False,
            bias_percent=round(_clamp(float(bias), -100.0, 100.0)),
            smoothing_factor=_clamp(float(smoothing), 0.01, 1.0),
            deadband_percent=round(_clamp(float(deadband), 0.0, 50.0)),
            max_step_percent=round(_clamp(float(max_step), 1.0, 100.0)),
            manual_pause_seconds=max(0, pause) if isinstance(pause, int) else 900,
            autostart=raw.get("autostart", False) is True,
            min_brightness_percent=minimum,
            max_brightness_percent=maximum,
            calibration_points=sorted(set(points)),
        )

    def add_calibration_point(self, luminance: float, brightness: int) -> None:
        point = (
            round(_clamp(float(luminance), 0.0, 1.0), 4),
            round(_clamp(float(brightness), 0.0, 100.0)),
        )
        self.calibration_points = [
            existing
            for existing in self.calibration_points
            if round(existing[0], 4) != point[0]
        ]
        self.calibration_points.append(point)
        self.calibration_points.sort()


class ConfigStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> AppConfig:
        if not self.path.exists():
            return AppConfig()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("Configuration root must be an object")
            return AppConfig.from_dict(raw)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            backup = self.path.with_suffix(self.path.suffix + ".bak")
            try:
                self.path.replace(backup)
            except OSError:
                pass
            return AppConfig()

    def save(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(asdict(config), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)
