import sys

import pytest

from lumitray.config import AppConfig, ConfigStore
from lumitray.settings import settings_process_command, update_brightness_limits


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
