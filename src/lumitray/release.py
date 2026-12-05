from __future__ import annotations

from typing import Protocol


RELEASE_BUILD = False


class DebugConfig(Protocol):
    debug_mode: bool


def debug_mode_available() -> bool:
    return not RELEASE_BUILD


def debug_logging_enabled(config: DebugConfig) -> bool:
    return not RELEASE_BUILD and config.debug_mode is True
