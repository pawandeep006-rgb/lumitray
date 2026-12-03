import pytest

from lumitray.cli import tray_main, verify_brightness_change


class SequenceBrightness:
    def __init__(self, reads):
        self.reads = list(reads)
        self.set_values = []

    def get_brightness(self):
        return self.reads.pop(0)

    def set_brightness(self, value):
        self.set_values.append(value)


def test_brightness_test_changes_and_restores_original():
    backend = SequenceBrightness(reads=[40, 45, 40])

    result = verify_brightness_change(backend, delta=5)

    assert result == {
        "original": 40,
        "target": 45,
        "observed": 45,
        "restored": 40,
        "change_detected": True,
    }
    assert backend.set_values == [45, 40]


def test_brightness_test_restores_original_on_verification_failure():
    backend = SequenceBrightness(reads=[40, 40, 40])

    with pytest.raises(RuntimeError, match="did not change"):
        verify_brightness_change(backend, delta=5)

    assert backend.set_values[-1] == 40


def test_brightness_test_reverses_near_maximum():
    backend = SequenceBrightness(reads=[100, 95, 100])

    result = verify_brightness_change(backend, delta=5)

    assert result["target"] == 95
    assert result["restored"] == 100


def test_brightness_test_rejects_large_delta():
    backend = SequenceBrightness(reads=[40])

    with pytest.raises(ValueError, match="between 1 and 20"):
        verify_brightness_change(backend, delta=50)


def test_tray_entry_point_preserves_command_line_arguments(monkeypatch):
    calls = []

    def fake_main(argv=None):
        calls.append(argv)
        return 7

    monkeypatch.setattr("lumitray.cli.main", fake_main)

    assert tray_main() == 7
    assert calls == [None]
