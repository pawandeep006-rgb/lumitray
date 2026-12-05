import sys

import pytest

from lumitray.config import AppConfig, ConfigStore
from lumitray.settings import (
    settings_process_command,
    update_brightness_limits,
    update_settings,
)


def test_update_one_limit_preserves_other_settings(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    config = AppConfig(bias_percent=7)
    store.save(config)

    updated = update_brightness_limits(store, minimum=25)

    assert updated.min_brightness_percent == 25
    assert updated.max_brightness_percent == 100
    assert updated.bias_percent == 7
    assert store.load().min_brightness_percent == 25


def test_invalid_update_leaves_file_unchanged(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig(min_brightness_percent=25, max_brightness_percent=90))

    with pytest.raises(ValueError, match="5 <= minimum < maximum <= 100"):
        update_brightness_limits(store, minimum=95)

    assert store.load().min_brightness_percent == 25
    assert store.load().max_brightness_percent == 90


def test_update_capture_preferences_preserves_unrelated_settings(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig(bias_percent=7))

    updated = update_settings(
        store,
        capture_interval_minutes=5,
        disable_on_battery=False,
        debug_mode=True,
    )

    assert updated.capture_interval_minutes == 5
    assert updated.disable_on_battery is False
    assert updated.debug_mode is True
    assert updated.bias_percent == 7
    loaded = store.load()
    assert loaded.capture_interval_minutes == 5
    assert loaded.disable_on_battery is False
    assert loaded.debug_mode is True


def test_invalid_capture_interval_leaves_file_unchanged(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig(capture_interval_minutes=2))

    with pytest.raises(ValueError, match="1 to 10"):
        update_settings(store, capture_interval_minutes=11)

    assert store.load().capture_interval_minutes == 2


def test_release_build_rejects_enabling_debug(tmp_path, monkeypatch):
    monkeypatch.setattr("lumitray.release.RELEASE_BUILD", True)
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig(debug_mode=False))

    with pytest.raises(ValueError, match="not available in release builds"):
        update_settings(store, debug_mode=True)

    assert store.load().debug_mode is False


def test_settings_command_uses_module_for_normal_python():
    assert settings_process_command() == [
        sys.executable,
        "-m",
        "lumitray",
        "settings",
    ]


def test_frozen_settings_command_dispatches_to_current_executable(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "lumitray-tray.exe")

    assert settings_process_command() == ["lumitray-tray.exe", "settings"]
