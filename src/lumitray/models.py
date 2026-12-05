from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class PowerState(str, Enum):
    AC = "ac"
    BATTERY = "battery"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class CameraSample:
    luminance: float
    acquisition_seconds: float


@dataclass(frozen=True)
class SampleResult:
    status: str
    power: str
    luminance: float | None = None
    current_brightness: int | None = None
    target_brightness: int | None = None
    changed: bool = False
    acquisition_seconds: float | None = None
    message: str | None = None
    error_category: str | None = None
