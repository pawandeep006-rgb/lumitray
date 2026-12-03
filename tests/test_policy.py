import pytest

from lumitray.config import AppConfig
from lumitray.policy import BrightnessPolicy


def test_small_difference_does_not_change_brightness():
    policy = BrightnessPolicy(AppConfig())
    target = policy.target_for_luminance(0.4)

    assert policy.choose_brightness(0.4, target) is None


def test_step_is_limited_and_clamped():
    policy = BrightnessPolicy(AppConfig())

    assert policy.choose_brightness(1.0, 50) == 58
    assert policy.choose_brightness(0.0, 5) == 13


def test_bias_and_single_point_calibration_shift_target():
    config = AppConfig(bias_percent=5)
    config.calibration_points = [(0.4, 70)]
    policy = BrightnessPolicy(config)

    assert policy.target_for_luminance(0.4) == 75


def test_two_point_calibration_interpolates():
    config = AppConfig(min_brightness_percent=5, max_brightness_percent=100)
    config.calibration_points = [(0.2, 30), (0.8, 90)]
    policy = BrightnessPolicy(config)

    assert policy.target_for_luminance(0.5) == 60
    assert policy.target_for_luminance(0.0) == 30
    assert policy.target_for_luminance(1.0) == 90


def test_smoothing_reduces_repeated_changes_and_can_reset():
    policy = BrightnessPolicy(AppConfig(smoothing_factor=0.5))

    first = policy.choose_brightness(1.0, 50)
    second = policy.choose_brightness(1.0, first)
    policy.reset_smoothing()
    after_reset = policy.choose_brightness(1.0, second)

    assert first == 58
    assert second == 66
    assert after_reset == 74


def test_invalid_luminance_is_rejected():
    policy = BrightnessPolicy(AppConfig())

    with pytest.raises(ValueError):
        policy.choose_brightness(float("nan"), 50)


def test_research_informed_curve_anchors_and_monotonicity():
    policy = BrightnessPolicy(
        AppConfig(min_brightness_percent=5, max_brightness_percent=100)
    )
    anchors = [
        (0.0, 20),
        (0.08, 25),
        (0.2, 40),
        (0.4, 55),
        (0.6, 70),
        (0.8, 85),
        (1.0, 95),
    ]

    assert [policy.target_for_luminance(x) for x, _ in anchors] == [
        y for _, y in anchors
    ]
    values = [policy.target_for_luminance(x / 100) for x in range(101)]
    assert values == sorted(values)


def test_limits_clamp_generic_and_biased_targets():
    config = AppConfig(
        min_brightness_percent=30,
        max_brightness_percent=80,
        bias_percent=10,
    )
    policy = BrightnessPolicy(config)

    assert policy.target_for_luminance(0.0) == 30
    assert policy.target_for_luminance(1.0) == 80


def test_limits_clamp_calibrated_targets():
    config = AppConfig(min_brightness_percent=30, max_brightness_percent=80)
    config.calibration_points = [(0.0, 0), (1.0, 100)]
    policy = BrightnessPolicy(config)

    assert policy.target_for_luminance(0.0) == 30
    assert policy.target_for_luminance(0.5) == 50
    assert policy.target_for_luminance(1.0) == 80
