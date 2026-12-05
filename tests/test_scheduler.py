import threading
import time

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


class RecordingService(FakeService):
    def __init__(self):
        super().__init__()
        self.order = []

    def run_once(self):
        self.order.append((threading.current_thread().name, "sample"))
        return super().run_once()


class BlockingService(FakeService):
    def __init__(self):
        super().__init__()
        self.started = threading.Event()
        self.release = threading.Event()

    def run_once(self):
        self.calls += 1
        self.started.set()
        self.release.wait(2.0)
        self.called.set()
        return SampleResult(status="unchanged", power="ac")


def test_scheduler_forwards_results_to_callback():
    service = FakeService()
    results = []
    scheduler = Scheduler(
        service,
        FakePower(),
        power_poll_seconds=0.01,
        on_result=results.append,
    )

    scheduler.start()
    assert wait_for_calls(service, 1)
    scheduler.stop()

    assert [result.status for result in results] == ["unchanged"]


def test_request_sample_runs_hook_before_capture_in_scheduler_thread():
    service = RecordingService()
    scheduler = Scheduler(service, FakePower(), power_poll_seconds=0.01)

    scheduler.start()
    assert wait_for_calls(service, 1)
    scheduler.request_sample(
        lambda: service.order.append((threading.current_thread().name, "reset"))
    )
    assert wait_for_calls(service, 2)
    scheduler.stop()

    assert [action for _, action in service.order] == ["sample", "reset", "sample"]
    assert len({thread for thread, _ in service.order}) == 1


def test_repeated_requests_during_capture_coalesce():
    service = BlockingService()
    scheduler = Scheduler(service, FakePower(), power_poll_seconds=0.01)

    scheduler.start()
    assert service.started.wait(1.0)
    assert service.calls == 1

    scheduler.request_sample()
    scheduler.request_sample()
    scheduler.request_sample()
    service.release.set()

    assert wait_for_calls(service, 2)
    time.sleep(0.1)
    scheduler.stop()

    assert service.calls == 2