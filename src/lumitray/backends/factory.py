from __future__ import annotations

import platform

from lumitray.backends.linux_brightness import LinuxBrightnessBackend
from lumitray.backends.windows_brightness import WindowsBrightnessBackend


def create_brightness_backend(platform_name: str | None = None):
    system = (platform_name or platform.system()).lower()
    if system == "windows":
        return WindowsBrightnessBackend()
    if system == "linux":
        return LinuxBrightnessBackend()
    raise RuntimeError(f"Unsupported platform: {system}")
