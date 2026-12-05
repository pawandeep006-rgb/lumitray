from __future__ import annotations

import logging
import threading
import time

from lumitray.config import AppConfig
from lumitray.models import PowerState


def capture_interval_seconds(config: AppConfig) -> float:
    return float(config.capture_interval_minutes * 60)


def failure_backoff(failures: int) -> float:
    exponent = min(5, max(0, int(failures)))
    return min(900.0, 30.0 * (2**exponent))


class Scheduler:
    def __init__(
        self,
        service,
        power_monitor,
        power_poll_seconds: float = 30.0,
        clock=time.monotonic,
        on_result=None,
    ):
        self.service = service
        self.power_monitor = power_monitor
        self.power_poll_seconds = power_poll_seconds
        self._clock = clock
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._request_lock = threading.Lock()
        self._requested = False
        self._pending_hook = None
        self._thread: threading.Thread | None = None
        self.on_result = on_result

    def start(self) -> None:
        if self.is_running():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self.run, name="LumiTrayScheduler", daemon=True
        )
        self._thread.start()

    def request_sample(self, before_sample=None) -> None:
        with self._request_lock:
            self._requested = True
            if before_sample is not None:
                self._pending_hook = before_sample
        self._wake_event.set()

    def _take_request(self):
        with self._request_lock:
            requested = self._requested
            hook = self._pending_hook
            self._requested = False
            self._pending_hook = None
        return requested, hook

    def run(self) -> None:
        next_sample = 0.0
        next_power_check = 0.0
        last_power: PowerState | None = None
        failures = 0
        logger = logging.getLogger(__name__)

        while not self._stop_event.is_set():
            now = self._clock()
            requested, requested_hook = self._take_request()
            if requested:
                next_sample = now
            if now >= next_power_check:
                try:
                    power = self.power_monitor.power_state()
                except Exception:
                    power = PowerState.UNKNOWN
                if last_power is not None and power != last_power:
                    next_sample = now
                last_power = power
                next_power_check = now + self.power_poll_seconds

            if now >= next_sample:
                if requested_hook is not None:
                    try:
                        requested_hook()
                    except Exception:
                        logger.warning("Camera recovery step failed", exc_info=True)
                result = self.service.run_once()
                if self.on_result is not None:
                    try:
                        self.on_result(result)
                    except Exception:
                        logger.warning("Result callback failed", exc_info=True)
                failures = failures + 1 if result.status.endswith("_error") else 0
                delay = (
                    failure_backoff(failures)
                    if result.status.endswith("_error")
                    else capture_interval_seconds(self.service.config)
                )
                next_sample = self._clock() + delay

            wake_at = min(next_sample, next_power_check)
            wait_seconds = max(0.01, wake_at - self._clock())
            self._wake_event.wait(wait_seconds)
            self._wake_event.clear()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3.0)
        self._thread = None

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
