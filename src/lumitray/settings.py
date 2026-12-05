from __future__ import annotations

import sys
from dataclasses import replace

from lumitray.config import AppConfig, ConfigStore
from lumitray.release import debug_mode_available


def update_settings(
    store: ConfigStore,
    minimum: int | None = None,
    maximum: int | None = None,
    capture_interval_minutes: int | None = None,
    disable_on_battery: bool | None = None,
    debug_mode: bool | None = None,
) -> AppConfig:
    config = store.load()
    available = debug_mode_available()
    if debug_mode is True and not available:
        raise ValueError("Debug mode is not available in release builds")
    if not available:
        debug_value = False
    elif debug_mode is None:
        debug_value = config.debug_mode
    else:
        debug_value = debug_mode

    updated = replace(
        config,
        min_brightness_percent=(
            config.min_brightness_percent if minimum is None else minimum
        ),
        max_brightness_percent=(
            config.max_brightness_percent if maximum is None else maximum
        ),
        capture_interval_minutes=(
            config.capture_interval_minutes
            if capture_interval_minutes is None
            else capture_interval_minutes
        ),
        disable_on_battery=(
            config.disable_on_battery
            if disable_on_battery is None
            else disable_on_battery
        ),
        debug_mode=debug_value,
    )
    store.save(updated)
    return updated


def update_brightness_limits(
    store: ConfigStore,
    minimum: int | None = None,
    maximum: int | None = None,
) -> AppConfig:
    return update_settings(store, minimum=minimum, maximum=maximum)


def settings_process_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "settings"]
    return [sys.executable, "-m", "lumitray", "settings"]
