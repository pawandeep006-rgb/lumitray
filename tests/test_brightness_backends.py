import sys
from types import ModuleType

import pytest

from lumitray.backends.factory import create_brightness_backend
from lumitray.backends.linux_brightness import LinuxBrightnessBackend
from lumitray.backends.windows_brightness import WindowsBrightnessBackend


class FakeSbc(ModuleType):
    def __init__(self, current=40):
        super().__init__("screen_brightness_control")
        self.current = current
        self.set_calls = []

    def get_brightness(self, display=0):
        return self.current

    def set_brightness(self, value, display=0):
        self.set_calls.append((value, display))
        self.current = value


def test_windows_backend_uses_internal_display_zero(monkeypatch):
    fake = FakeSbc(current=40)
    monkeypatch.setitem(sys.modules, "screen_brightness_control", fake)
    backend = WindowsBrightnessBackend()

    assert backend.get_brightness() == 40
    backend.set_brightness(45)
    assert fake.set_calls == [(45, 0)]


def test_windows_backend_accepts_single_item_list(monkeypatch):
    fake = FakeSbc()
    fake.get_brightness = lambda display=0: [42]
    monkeypatch.setitem(sys.modules, "screen_brightness_control", fake)

    assert WindowsBrightnessBackend().get_brightness() == 42


def test_factory_rejects_unsupported_platform():
    with pytest.raises(RuntimeError, match="Unsupported"):
        create_brightness_backend("plan9")


def test_linux_backend_uses_brightnessctl_without_shell(monkeypatch):
    calls = []

    class Result:
        def __init__(self, stdout):
            self.stdout = stdout

    responses = [Result("50\n"), Result("100\n")]

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if args[:2] == ["brightnessctl", "set"]:
            return Result("")
        return responses.pop(0)

    monkeypatch.setattr("lumitray.backends.linux_brightness.subprocess.run", run)
    backend = LinuxBrightnessBackend()

    assert backend.get_brightness() == 50
    backend.set_brightness(55)

    assert calls[0][0] == ["brightnessctl", "get"]
    assert calls[-1][0] == ["brightnessctl", "set", "55%"]
    assert all(call[1]["shell"] is False for call in calls)
