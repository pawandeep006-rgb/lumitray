from __future__ import annotations

from typing import Protocol


class BrightnessBackendError(RuntimeError):
    """The operating system could not read or set display brightness."""


class BrightnessBackend(Protocol):
    def get_brightness(self) -> int: ...

    def set_brightness(self, percent: int) -> None: ...
