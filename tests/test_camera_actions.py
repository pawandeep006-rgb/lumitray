from types import SimpleNamespace

import pytest

from lumitray import camera_actions
from lumitray.camera_actions import (
    DEVICE_MANAGER_URI,
    PRIVACY_SETTINGS_URI,
    TROUBLESHOOTING_URI,
    open_windows_uri,
    rescan_camera_devices,
)


def test_recovery_uris_are_stable():
    assert PRIVACY_SETTINGS_URI == "ms-settings:privacy-webcam"
    assert DEVICE_MANAGER_URI == "devmgmt.msc"
    assert TROUBLESHOOTING_URI == "ms-settings:troubleshoot"


def test_open_windows_uri_uses_startfile_on_windows():
    opened = []

    assert open_windows_uri(
        PRIVACY_SETTINGS_URI, platform="win32", startfile=opened.append
    )
    assert opened == [PRIVACY_SETTINGS_URI]


def test_open_windows_uri_is_noop_outside_windows():
    def fail(_uri):
        raise AssertionError("must not open a Windows URI on another platform")

    assert (
        open_windows_uri(PRIVACY_SETTINGS_URI, platform="linux", startfile=fail)
        is False
    )


def test_open_windows_uri_reports_startfile_failure():
    def fail(_uri):
        raise OSError("no handler")

    assert (
        open_windows_uri(PRIVACY_SETTINGS_URI, platform="win32", startfile=fail)
        is False
    )


def test_camera_actions_open_stable_windows_uris(monkeypatch):
    opened = []
    monkeypatch.setattr(
        camera_actions, "open_windows_uri", lambda uri: opened.append(uri) or True
    )
    actions = camera_actions.CameraActions()

    assert actions.open_privacy_settings() is True
    assert actions.open_device_manager() is True
    assert actions.open_troubleshooting() is True
    assert opened == [
        PRIVACY_SETTINGS_URI,
        DEVICE_MANAGER_URI,
        TROUBLESHOOTING_URI,
    ]


def test_camera_actions_rescan_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(
        camera_actions,
        "rescan_camera_devices",
        lambda: calls.append("rescan") or True,
    )

    assert camera_actions.CameraActions().rescan_devices() is True
    assert calls == ["rescan"]


def test_rescan_camera_devices_runs_pnputil():
    calls = []

    def runner(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    assert rescan_camera_devices(platform="win32", runner=runner) is True
    assert calls[0][0] == ["pnputil", "/scan-devices"]
    assert calls[0][1]["timeout"] == 5.0
    assert calls[0][1]["check"] is False


def test_rescan_camera_devices_is_windows_only():
    def fail(*_args, **_kwargs):
        raise AssertionError("must not run pnputil outside Windows")

    assert rescan_camera_devices(platform="linux", runner=fail) is False


@pytest.mark.parametrize(
    "error",
    [
        OSError("access is denied"),
        __import__("subprocess").TimeoutExpired("pnputil", 5.0),
    ],
)
def test_rescan_camera_devices_handles_errors(error):
    def runner(*_args, **_kwargs):
        raise error

    assert rescan_camera_devices(platform="win32", runner=runner) is False


def test_rescan_camera_devices_handles_nonzero_exit():
    def runner(*_args, **_kwargs):
        return SimpleNamespace(returncode=5)

    assert rescan_camera_devices(platform="win32", runner=runner) is False
