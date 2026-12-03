from __future__ import annotations

import psutil

from lumitray.models import PowerState


class PsutilPowerMonitor:
    def power_state(self) -> PowerState:
        try:
            battery = psutil.sensors_battery()
        except (AttributeError, OSError):
            return PowerState.UNKNOWN
        if battery is None or battery.power_plugged is None:
            return PowerState.UNKNOWN
        return PowerState.AC if battery.power_plugged else PowerState.BATTERY
