from lumitray.config import AppConfig, ConfigStore


def test_defaults_use_required_intervals(tmp_path):
    store = ConfigStore(tmp_path / "config.json")

    config = store.load()

    assert config.ac_interval_seconds == 30
    assert config.battery_interval_seconds == 300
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
        '{"ac_interval_seconds": -1, "battery_interval_seconds": 0, '
        '"bias_percent": 500, "smoothing_factor": 4, "camera_index": -2}',
        encoding="utf-8",
    )

    config = ConfigStore(path).load()

    assert config.ac_interval_seconds == 30
    assert config.battery_interval_seconds == 300
    assert config.bias_percent == 100
    assert config.smoothing_factor == 1.0
    assert config.camera_index == 0


def test_calibration_points_are_sorted_and_replaced(tmp_path):
    config = AppConfig()

    config.add_calibration_point(0.8, 80)
    config.add_calibration_point(0.2, 30)
    config.add_calibration_point(0.8, 85)

    assert config.calibration_points == [(0.2, 30), (0.8, 85)]
