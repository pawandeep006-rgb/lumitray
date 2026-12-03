from __future__ import annotations

from lumitray.backends.base import BrightnessBackendError


class WindowsBrightnessBackend:
    def _module(self):
        try:
            import screen_brightness_control as sbc
        except ImportError as error:
            raise BrightnessBackendError(
                "screen-brightness-control is not installed"
            ) from error
        return sbc

    def get_brightness(self) -> int:
        try:
            value = self._module().get_brightness(display=0)
            if isinstance(value, list):
                if not value:
                    raise BrightnessBackendError("No controllable internal display found")
                value = value[0]
            brightness = int(value)
        except BrightnessBackendError:
            raise
        except Exception as error:
            raise BrightnessBackendError(
                f"Unable to read internal display brightness: {error}"
            ) from error
        if not 0 <= brightness <= 100:
            raise BrightnessBackendError(f"Invalid brightness value: {brightness}")
        return brightness

    def set_brightness(self, percent: int) -> None:
        if not 0 <= int(percent) <= 100:
            raise ValueError("Brightness must be between 0 and 100")
        try:
            self._module().set_brightness(int(percent), display=0)
        except Exception as error:
            raise BrightnessBackendError(
                f"Unable to set internal display brightness: {error}"
            ) from error
