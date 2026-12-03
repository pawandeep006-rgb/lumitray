from types import SimpleNamespace

from lumitray.backends import power as power_module
from lumitray.backends.power import PsutilPowerMonitor
from lumitray.models import PowerState


def test_ac_power(monkeypatch):
    monkeypatch.setattr(
        power_module.psutil,
        "sensors_battery",
        lambda: SimpleNamespace(power_plugged=True),
    )
    assert PsutilPowerMonitor().power_state() == PowerState.AC


def test_battery_power(monkeypatch):
    monkeypatch.setattr(
        power_module.psutil,
        "sensors_battery",
        lambda: SimpleNamespace(power_plugged=False),
    )
    assert PsutilPowerMonitor().power_state() == PowerState.BATTERY


def test_unknown_power_without_battery(monkeypatch):
    monkeypatch.setattr(power_module.psutil, "sensors_battery", lambda: None)
    assert PsutilPowerMonitor().power_state() == PowerState.UNKNOWN
