import logging

import pytest

from lumitray.app import LumiTrayService
from lumitray.camera import CameraUnavailableError
from lumitray.camera_recovery import CameraErrorCategory
from lumitray.config import AppConfig
from lumitray.models import CameraSample, PowerState


class FakeSampler:
    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    def sample(self):
        self.calls += 1
        if self.error:
            raise self.error
        return CameraSample(luminance=0.4, acquisition_seconds=0.1)


class FakePower:
    def __init__(self, state=PowerState.AC):
        self.state = state

    def power_state(self):
        return self.state


class FakeBrightness:
    def __init__(self, value=50):
        self.value = value
        self.set_values = []
        self.read_calls = 0

    def get_brightness(self):
        self.read_calls += 1
        return self.value

    def set_brightness(self, value):
        self.value = value
        self.set_values.append(value)


class FakeStore:
    def __init__(self):
        self.saved = []

    def save(self, config):
        self.saved.append(config)


def make_service(
    last_applied=None,
    reported_brightness=50,
    camera_error=None,
    power_state=PowerState.AC,
    debug_mode=False,
):
    service = LumiTrayService(
        config=AppConfig(debug_mode=debug_mode),
        sampler=FakeSampler(camera_error),
        power_monitor=FakePower(power_state),
        brightness=FakeBrightness(reported_brightness),
        config_store=FakeStore(),
        clock=lambda: 1000.0,
    )
    service.last_applied = last_applied
    return service


def test_external_brightness_change_pauses_for_15_minutes():
    service = make_service(last_applied=50, reported_brightness=65)

    result = service.run_once()

    assert result.status == "manual_override"
    assert service.pause_until == pytest.approx(service.now() + 900)
    assert service.sampler.calls == 0


def test_failure_preserves_brightness():
    service = make_service(camera_error=CameraUnavailableError("busy"))

    result = service.run_once()

    assert result.status == "camera_error"
    assert service.brightness.set_values == []
    assert service.failures == 1


def test_valid_sample_applies_limited_change():
    service = make_service(reported_brightness=20)

    result = service.run_once()

    assert result.status == "adjusted"
    assert result.current_brightness == 20
    assert result.target_brightness == 28
    assert service.brightness.set_values == [28]
    assert service.last_applied == 28


def test_disabled_service_does_not_touch_camera_or_display():
    service = make_service()
    service.config.enabled = False

    result = service.run_once()

    assert result.status == "disabled"
    assert service.sampler.calls == 0


def test_quick_calibration_uses_current_brightness_and_saves():
    service = make_service(reported_brightness=65)

    brightness = service.quick_calibrate()

    assert brightness == 65
    assert service.config.calibration_points == [(0.4, 65)]
    assert len(service.config_store.saved) == 1


def test_resume_clears_manual_override_history():
    service = make_service(last_applied=50, reported_brightness=65)
    service.run_once()

    service.resume()

    assert service.pause_until == 0
    assert service.last_applied is None


def test_reload_config_replaces_policy_without_camera_or_unpause(tmp_path):
    from lumitray.config import ConfigStore

    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig())
    service = LumiTrayService(
        config=store.load(),
        sampler=FakeSampler(),
        power_monitor=FakePower(),
        brightness=FakeBrightness(),
        config_store=store,
        clock=lambda: 1000.0,
    )
    service.pause_until = 1900.0
    store.save(AppConfig(min_brightness_percent=35, max_brightness_percent=80))

    loaded = service.reload_config()

    assert loaded.min_brightness_percent == 35
    assert service.config.max_brightness_percent == 80
    assert service.policy.config is loaded
    assert service.pause_until == 1900.0
    assert service.sampler.calls == 0


def test_apply_saved_settings_reloads_and_runs_immediately(tmp_path):
    from lumitray.config import ConfigStore

    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig(min_brightness_percent=35, max_brightness_percent=80))
    service = LumiTrayService(
        config=store.load(),
        sampler=FakeSampler(),
        power_monitor=FakePower(),
        brightness=FakeBrightness(value=50),
        config_store=store,
        clock=lambda: 1000.0,
    )
    store.save(AppConfig(min_brightness_percent=70, max_brightness_percent=100))

    result = service.apply_saved_settings()

    assert result.status == "adjusted"
    assert result.target_brightness == 58
    assert service.config.min_brightness_percent == 70
    assert service.config.max_brightness_percent == 100
    assert service.sampler.calls == 1
    assert service.brightness.set_values == [58]


def test_battery_skip_does_not_open_camera_or_change_brightness():
    service = make_service(power_state=PowerState.BATTERY, reported_brightness=50)

    result = service.run_once()

    assert result.status == "battery_skipped"
    assert service.sampler.calls == 0
    assert service.brightness.read_calls == 0
    assert service.brightness.set_values == []


def test_battery_behavior_can_use_normal_capture_and_adjustment():
    service = make_service(power_state=PowerState.BATTERY, reported_brightness=20)
    service.config.disable_on_battery = False

    result = service.run_once()

    assert result.status == "adjusted"
    assert result.target_brightness == 28
    assert service.sampler.calls == 1


def test_normal_operation_resumes_when_ac_power_returns():
    power = FakePower(PowerState.BATTERY)
    service = LumiTrayService(
        config=AppConfig(),
        sampler=FakeSampler(),
        power_monitor=power,
        brightness=FakeBrightness(20),
        config_store=FakeStore(),
        clock=lambda: 1000.0,
    )

    assert service.run_once().status == "battery_skipped"

    power.state = PowerState.AC

    result = service.run_once()

    assert result.status == "adjusted"
    assert service.sampler.calls == 1
    assert service.brightness.set_values == [28]


def test_debug_mode_logs_luminance_and_brightness_details(caplog):
    service = make_service(reported_brightness=20, debug_mode=True)

    with caplog.at_level(logging.INFO):
        service.run_once()

    assert "debug luminance=0.400000" in caplog.text
    assert "current_brightness=20" in caplog.text
    assert "target_brightness=28" in caplog.text
    assert "acquisition_seconds=0.100" in caplog.text


def test_release_build_suppresses_debug_details(caplog, monkeypatch):
    monkeypatch.setattr("lumitray.release.RELEASE_BUILD", True)
    service = make_service(reported_brightness=20, debug_mode=True)

    with caplog.at_level(logging.INFO):
        service.run_once()

    assert "debug luminance=" not in caplog.text


def test_camera_error_exposes_category_and_technical_message():
    service = make_service(
        camera_error=CameraUnavailableError("0x800700AA: camera is busy")
    )

    result = service.run_once()
    info = service.camera_error_info()

    assert result.status == "camera_error"
    assert result.error_category == "busy"
    assert info is not None
    assert info.category is CameraErrorCategory.BUSY
    assert info.technical_message == "0x800700AA: camera is busy"
    assert service.status_text() == "Camera Error: Camera in use · ac"
    assert info.technical_message in service.error_detail_text()


def test_successful_capture_clears_camera_error_state():
    service = make_service(
        camera_error=CameraUnavailableError("Camera 0 is not available")
    )
    assert service.run_once().status == "camera_error"
    assert service.camera_error_info() is not None

    service.sampler.error = None
    result = service.run_once()

    assert result.status == "adjusted"
    assert result.error_category is None
    assert service.camera_error_info() is None


def test_successful_capture_clears_camera_error_before_brightness_error():
    service = make_service(
        camera_error=CameraUnavailableError("Camera 0 is not available")
    )
    assert service.run_once().status == "camera_error"
    assert service.camera_error_info() is not None

    service.sampler.error = None

    def fail_set(_value):
        raise RuntimeError("brightness write failed")

    service.brightness.set_brightness = fail_set
    result = service.run_once()

    assert result.status == "brightness_error"
    assert result.error_category is None
    assert service.camera_error_info() is None
    assert "Camera Error" not in service.status_text()


def test_reset_camera_invokes_sampler_reset():
    service = make_service()
    calls = []
    service.sampler.reset = lambda: calls.append("reset")

    service.reset_camera()

    assert calls == ["reset"]


def test_reset_camera_swallows_backend_failure():
    service = make_service()

    def fail():
        raise RuntimeError("reset failed")

    service.sampler.reset = fail

    service.reset_camera()
