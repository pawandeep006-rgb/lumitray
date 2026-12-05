import threading

import pytest

from lumitray.config import AppConfig
from lumitray.models import PowerState, SampleResult
from lumitray.scheduler import Scheduler, capture_interval_seconds, failure_backoff


@pytest.mark.parametrize(
    "minutes,seconds",
    [
        (1, 60.0),
        (2, 120.0),
        (10, 600.0),
    ],
)
def test_capture_interval_seconds_comes_from_config(minutes, seconds):
    config = AppConfig(capture_interval_minutes=minutes)

    assert capture_interval_seconds(config) == seconds


def test_failure_backoff_grows_and_caps():
    assert failure_backoff(0) == 30
    assert failure_backoff(3) == 240
    assert failure_backoff(20) == 900


class FakePower:
    def __init__(self):
        self.state = PowerState.AC

    def power_state(self):
        return self.state


class FakeService:
    def __init__(self):
        self.config = AppConfig(capture_interval_minutes=1)
        self.calls = 0
        self.called = threading.Event()

    def run_once(self):
        self.calls += 1
        self.called.set()
        return SampleResult(status="unchanged", power="ac")


def wait_for_calls(service, count):
    for _ in range(100):
        if service.calls >= count:
            return True
        service.called.wait(0.02)
        service.called.clear()
    return service.calls >= count


def test_scheduler_samples_immediately_and_stops_cleanly():
    service = FakeService()
    scheduler = Scheduler(service, FakePower(), power_poll_seconds=0.01)

    scheduler.start()
    assert wait_for_calls(service, 1)
    scheduler.stop()

    assert service.calls == 1
    assert not scheduler.is_running()


def test_power_transition_tracks_new_source_without_busy_loop():
    service = FakeService()
    power = FakePower()
    scheduler = Scheduler(service, power, power_poll_seconds=0.01)

    scheduler.start()
    assert wait_for_calls(service, 1)
    power.state = PowerState.BATTERY
    assert wait_for_calls(service, 2)
    scheduler.stop()

    assert service.calls == 2
    assert not scheduler.is_running()
