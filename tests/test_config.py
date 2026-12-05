import json

import pytest

from lumitray.config import AppConfig, ConfigStore


def test_defaults_use_capture_interval_and_privacy_settings(tmp_path):
    store = ConfigStore(tmp_path / "config.json")

    config = store.load()

    assert config.capture_interval_minutes == 2
    assert config.disable_on_battery is True
    assert config.debug_mode is False
    assert config.deadband_percent == 3
    assert config.max_step_percent == 8


def test_round_trip_and_corrupt_recovery(tmp_path):
    path = tmp_path / "config.json"
    store = ConfigStore(path)
    config = store.load()
    config.bias_percent = 7
    store.save(config)

    assert store.load().bias_percent == 7

    path.write_text("not json", encoding="utf-8")

    assert store.load().bias_percent == 0
    assert path.with_suffix(".json.bak").exists()


def test_validation_clamps_unsafe_values(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"capture_interval_minutes": 99, '
        '"bias_percent": 500, "smoothing_factor": 4, "camera_index": -2}',
        encoding="utf-8",
    )

    config = ConfigStore(path).load()

    assert config.capture_interval_minutes == 10
    assert config.bias_percent == 100
    assert config.smoothing_factor == 1.0
    assert config.camera_index == 0


def test_calibration_points_are_sorted_and_replaced(tmp_path):
    config = AppConfig()

    config.add_calibration_point(0.8, 80)
    config.add_calibration_point(0.2, 30)
    config.add_calibration_point(0.8, 85)

    assert config.calibration_points == [(0.2, 30), (0.8, 85)]


def test_brightness_limit_defaults_and_round_trip(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    config = store.load()

    assert config.min_brightness_percent == 70
    assert config.max_brightness_percent == 100

    config.min_brightness_percent = 75
    config.max_brightness_percent = 90
    store.save(config)
    loaded = store.load()

    assert loaded.min_brightness_percent == 75
    assert loaded.max_brightness_percent == 90


@pytest.mark.parametrize(
    "raw",
    [
        {"min_brightness_percent": 80, "max_brightness_percent": 20},
        {"min_brightness_percent": 20, "max_brightness_percent": 20},
        {"min_brightness_percent": 4, "max_brightness_percent": 90},
        {"min_brightness_percent": True, "max_brightness_percent": 90},
        {"min_brightness_percent": 20, "max_brightness_percent": 101},
    ],
)
def test_invalid_brightness_limits_reset_both_to_defaults(tmp_path, raw):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    config = ConfigStore(path).load()

    assert config.min_brightness_percent == 70
    assert config.max_brightness_percent == 100


def test_direct_invalid_brightness_limits_are_rejected():
    with pytest.raises(ValueError, match="5 <= minimum < maximum <= 100"):
        AppConfig(min_brightness_percent=90, max_brightness_percent=20)


def test_capture_and_debug_settings_round_trip(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    config = store.load()
    config.capture_interval_minutes = 7
    config.disable_on_battery = False
    config.debug_mode = True
    store.save(config)

    loaded = store.load()

    assert loaded.capture_interval_minutes == 7
    assert loaded.disable_on_battery is False
    assert loaded.debug_mode is True


@pytest.mark.parametrize(
    "raw_value,expected",
    [
        (0, 1),
        (11, 10),
        ("fast", 2),
        (True, 2),
    ],
)
def test_capture_interval_parsing_clamps_or_defaults(tmp_path, raw_value, expected):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"capture_interval_minutes": raw_value}),
        encoding="utf-8",
    )

    assert ConfigStore(path).load().capture_interval_minutes == expected


def test_direct_invalid_capture_interval_is_rejected():
    with pytest.raises(ValueError, match="1 to 10"):
        AppConfig(capture_interval_minutes=0)


def test_legacy_interval_keys_are_ignored(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"ac_interval_seconds": 10, "battery_interval_seconds": 20}',
        encoding="utf-8",
    )

    assert ConfigStore(path).load().capture_interval_minutes == 2
