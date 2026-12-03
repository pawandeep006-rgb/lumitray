from lumitray.tray import TrayApplication


class FakeScheduler:
    def __init__(self):
        self.start_calls = 0
        self.stop_calls = 0

    def start(self):
        self.start_calls += 1

    def stop(self):
        self.stop_calls += 1


class FakeIcon:
    def __init__(self, fail_on_run=False):
        self.stop_calls = 0
        self.fail_on_run = fail_on_run

    def run(self):
        if self.fail_on_run:
            raise RuntimeError("tray failure")

    def stop(self):
        self.stop_calls += 1


class FakeService:
    def __init__(self):
        self.pause_calls = 0
        self.resume_calls = 0

    def status_text(self):
        return "Testing · ac"

    def pause(self):
        self.pause_calls += 1

    def resume(self):
        self.resume_calls += 1


def test_exit_stops_scheduler_and_icon():
    scheduler = FakeScheduler()
    icon = FakeIcon()
    tray = TrayApplication(service=FakeService(), scheduler=scheduler, icon=icon)

    tray.exit(icon, None)

    assert scheduler.stop_calls == 1
    assert icon.stop_calls == 1


def test_run_starts_and_finally_stops_scheduler():
    scheduler = FakeScheduler()
    icon = FakeIcon()
    tray = TrayApplication(service=FakeService(), scheduler=scheduler, icon=icon)

    tray.run()

    assert scheduler.start_calls == 1
    assert scheduler.stop_calls == 1


def test_pause_and_resume_delegate_to_service():
    service = FakeService()
    tray = TrayApplication(service, FakeScheduler(), FakeIcon())

    tray.pause(None, None)
    tray.resume(None, None)

    assert service.pause_calls == 1
    assert service.resume_calls == 1


def test_saved_settings_apply_to_running_service(monkeypatch):
    class Result:
        returncode = 0

    service = FakeService()
    service.apply_calls = 0
    service.apply_saved_settings = lambda: setattr(
        service, "apply_calls", service.apply_calls + 1
    )
    tray = TrayApplication(service, FakeScheduler(), FakeIcon())
    monkeypatch.setattr("lumitray.tray.subprocess.run", lambda *args, **kwargs: Result())

    tray.open_settings(None, None)

    assert service.apply_calls == 1


def test_cancelled_settings_do_not_reload(monkeypatch):
    class Result:
        returncode = 1

    service = FakeService()
    service.reload_calls = 0
    service.reload_config = lambda: setattr(
        service, "reload_calls", service.reload_calls + 1
    )
    tray = TrayApplication(service, FakeScheduler(), FakeIcon())
    monkeypatch.setattr("lumitray.tray.subprocess.run", lambda *args, **kwargs: Result())

    tray.open_settings(None, None)

    assert service.reload_calls == 0
