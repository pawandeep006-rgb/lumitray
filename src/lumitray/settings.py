from __future__ import annotations

import sys
from dataclasses import replace

from lumitray.config import AppConfig, ConfigStore


def update_brightness_limits(
    store: ConfigStore,
    minimum: int | None = None,
    maximum: int | None = None,
) -> AppConfig:
    config = store.load()
    updated = replace(
        config,
        min_brightness_percent=(
            config.min_brightness_percent if minimum is None else minimum
        ),
        max_brightness_percent=(
            config.max_brightness_percent if maximum is None else maximum
        ),
    )
    store.save(updated)
    return updated


def settings_process_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "settings"]
    return [sys.executable, "-m", "lumitray", "settings"]
