import pytest

from lumitray.app import LumiTrayService
from lumitray.camera import CameraUnavailableError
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
    def power_state(self):
        return PowerState.AC


class FakeBrightness:
    def __init__(self, value=50):
        self.value = value
        self.set_values = []

    def get_brightness(self):
        return self.value

    def set_brightness(self, value):
        self.value = value
        self.set_values.append(value)


class FakeStore:
    def __init__(self):
        self.saved = []

    def save(self, config):
        self.saved.append(config)


def make_service(last_applied=None, reported_brightness=50, camera_error=None):
    service = LumiTrayService(
        config=AppConfig(),
        sampler=FakeSampler(camera_error),
        power_monitor=FakePower(),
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
