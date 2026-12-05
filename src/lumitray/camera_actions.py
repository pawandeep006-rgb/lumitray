from __future__ import annotations

import os
import subprocess
import sys

PRIVACY_SETTINGS_URI = "ms-settings:privacy-webcam"
DEVICE_MANAGER_URI = "devmgmt.msc"
TROUBLESHOOTING_URI = "ms-settings:troubleshoot"


def open_windows_uri(uri: str, *, platform=None, startfile=None) -> bool:
    if (platform or sys.platform) != "win32":
        return False
    opener = startfile or getattr(os, "startfile", None)
    if opener is None:
        return False
    try:
        opener(uri)
    except OSError:
        return False
    return True


def rescan_camera_devices(*, platform=None, runner=None, timeout: float = 5.0) -> bool:
    if (platform or sys.platform) != "win32":
        return False
    run = runner or subprocess.run
    kwargs = {
        "capture_output": True,
        "text": True,
        "timeout": timeout,
        "check": False,
    }
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        result = run(["pnputil", "/scan-devices"], **kwargs)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


class CameraActions:
    def open_privacy_settings(self) -> bool:
        return open_windows_uri(PRIVACY_SETTINGS_URI)

    def open_device_manager(self) -> bool:
        return open_windows_uri(DEVICE_MANAGER_URI)

    def open_troubleshooting(self) -> bool:
        return open_windows_uri(TROUBLESHOOTING_URI)

    def rescan_devices(self) -> bool:
        return rescan_camera_devices()
