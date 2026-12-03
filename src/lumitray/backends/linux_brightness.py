from __future__ import annotations

import subprocess

from lumitray.backends.base import BrightnessBackendError


class LinuxBrightnessBackend:
    def _run(self, *args: str) -> str:
        try:
            result = subprocess.run(
                ["brightnessctl", *args],
                capture_output=True,
                text=True,
                check=True,
                timeout=5,
                shell=False,
            )
            return result.stdout.strip()
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise BrightnessBackendError(
                "brightnessctl failed; install it and check backlight permissions"
            ) from error

    def get_brightness(self) -> int:
        current = int(self._run("get"))
        maximum = int(self._run("max"))
        if maximum <= 0:
            raise BrightnessBackendError("Backlight reported an invalid maximum")
        return max(0, min(100, round(current * 100 / maximum)))

    def set_brightness(self, percent: int) -> None:
        if not 0 <= int(percent) <= 100:
            raise ValueError("Brightness must be between 0 and 100")
        self._run("set", f"{int(percent)}%")
