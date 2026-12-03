from __future__ import annotations

import math

from lumitray.config import AppConfig


_GENERIC_POINTS = (
    (0.0, 20.0),
    (0.08, 25.0),
    (0.2, 40.0),
    (0.4, 55.0),
    (0.6, 70.0),
    (0.8, 85.0),
    (1.0, 95.0),
)


def _interpolate(points: list[tuple[float, float]] | tuple, x: float) -> float:
    ordered = sorted(points)
    if x <= ordered[0][0]:
        return ordered[0][1]
    if x >= ordered[-1][0]:
        return ordered[-1][1]
    for (left_x, left_y), (right_x, right_y) in zip(ordered, ordered[1:]):
        if left_x <= x <= right_x:
            if right_x == left_x:
                return right_y
            fraction = (x - left_x) / (right_x - left_x)
            return left_y + fraction * (right_y - left_y)
    return ordered[-1][1]


class BrightnessPolicy:
    def __init__(self, config: AppConfig):
        self.config = config
        self._smoothed_luminance: float | None = None

    def reset_smoothing(self) -> None:
        self._smoothed_luminance = None

    @staticmethod
    def _validate_luminance(luminance: float) -> None:
        if not math.isfinite(luminance) or not 0.0 <= luminance <= 1.0:
            raise ValueError("Luminance must be a finite value between 0 and 1")

    def target_for_luminance(self, luminance: float) -> int:
        self._validate_luminance(luminance)
        points = self.config.calibration_points
        if len(points) == 1:
            calibrated_luminance, calibrated_brightness = points[0]
            offset = calibrated_brightness - _interpolate(
                _GENERIC_POINTS, calibrated_luminance
            )
            target = _interpolate(_GENERIC_POINTS, luminance) + offset
        elif len(points) >= 2:
            target = _interpolate(
                [(float(x), float(y)) for x, y in points], luminance
            )
        else:
            target = _interpolate(_GENERIC_POINTS, luminance)
        target = target + self.config.bias_percent
        return round(
            max(
                self.config.min_brightness_percent,
                min(self.config.max_brightness_percent, target),
            )
        )

    def choose_brightness(self, luminance: float, current: int) -> int | None:
        self._validate_luminance(luminance)
        current = max(0, min(100, int(current)))
        if self._smoothed_luminance is None:
            self._smoothed_luminance = luminance
        else:
            alpha = self.config.smoothing_factor
            self._smoothed_luminance += alpha * (
                luminance - self._smoothed_luminance
            )

        target = self.target_for_luminance(self._smoothed_luminance)
        difference = target - current
        if abs(difference) < self.config.deadband_percent:
            return None
        step = max(
            -self.config.max_step_percent,
            min(self.config.max_step_percent, difference),
        )
        return max(0, min(100, round(current + step)))
