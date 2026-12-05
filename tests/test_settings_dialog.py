import pytest

from lumitray.settings_dialog import validate_dialog_values, validate_interval_value


def test_dialog_validation_accepts_integer_limits():
    assert validate_dialog_values(20, 90) == (20, 90)


def test_dialog_validation_rejects_inverted_limits():
    with pytest.raises(ValueError, match="5 <= minimum < maximum <= 100"):
        validate_dialog_values(90, 20)


def test_dialog_validation_rounds_fractional_slider_values():
    assert validate_dialog_values(60.7, 96.6) == (61, 97)


def test_interval_validation_accepts_bounds_and_rounds_fractional_values():
    assert validate_interval_value(1) == 1
    assert validate_interval_value(10) == 10
    assert validate_interval_value(1.6) == 2


def test_interval_validation_rejects_out_of_range_values():
    with pytest.raises(ValueError, match="1 to 10"):
        validate_interval_value(0.4)
