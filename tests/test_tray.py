from lumitray.camera import CameraUnavailableError
from lumitray.camera_recovery import classify_camera_error
from lumitray.estimator import InvalidFrameError
from lumitray.models import SampleResult
from lumitray.tray import DEFAULT_TITLE, TrayApplication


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
        self.visible = False

    def run(self, setup=None):
        if self.fail_on_run:
            raise RuntimeError("tray failure")
        self.visible = True
        if setup is not None:
            setup(self)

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


class ImmediateScheduler(FakeScheduler):
    def __init__(self):
        super().__init__()
        self.on_result = None

    def start(self):
        super().start()
        self.on_result(SampleResult(status="camera_error", power="ac"))


class ReadinessIcon(FakeIcon):
    def __init__(self):
        super().__init__()
        self.ready = False
        self.delivered = []
        self.dropped = []

    def run(self, setup=None):
        self.ready = True
        if setup is not None:
            setup(self)
        self.ready = False

    def notify(self, message, title):
        target = self.delivered if self.ready else self.dropped
        target.append((message, title))


def test_first_notification_is_not_lost_before_icon_readiness():
    icon = ReadinessIcon()
    service = FakeCameraService()
    service.info = make_error("camera is in use")
    scheduler = ImmediateScheduler()
    tray = TrayApplication(service, scheduler, icon)

    tray.run()

    assert scheduler.start_calls == 1
    assert icon.dropped == []
    assert len(icon.delivered) == 1
    assert icon.visible is True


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
    monkeypatch.setattr(
        "lumitray.tray.subprocess.run", lambda *args, **kwargs: Result()
    )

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
    monkeypatch.setattr(
        "lumitray.tray.subprocess.run", lambda *args, **kwargs: Result()
    )

    tray.open_settings(None, None)

    assert service.reload_calls == 0


class NotifyingIcon(FakeIcon):
    def __init__(self):
        super().__init__()
        self.title = ""
        self.notifications = []

    def notify(self, message, title):
        self.notifications.append((message, title))


class FakeCameraService(FakeService):
    def __init__(self):
        super().__init__()
        self.info = None
        self.reset_calls = 0

    def camera_error_info(self):
        return self.info

    def error_detail_text(self):
        if self.info is None:
            return None
        return f"{self.info.user_message} {self.info.technical_message}"

    def reset_camera(self):
        self.reset_calls += 1


class RecordingScheduler(FakeScheduler):
    def __init__(self):
        super().__init__()
        self.requests = []
        self.on_result = None

    def request_sample(self, before_sample=None):
        self.requests.append(before_sample)


class FakeActions:
    def __init__(self):
        self.privacy_calls = 0
        self.device_manager_calls = 0
        self.troubleshooting_calls = 0
        self.rescan_calls = 0

    def open_privacy_settings(self):
        self.privacy_calls += 1
        return True

    def open_device_manager(self):
        self.device_manager_calls += 1
        return True

    def open_troubleshooting(self):
        self.troubleshooting_calls += 1
        return True

    def rescan_devices(self):
        self.rescan_calls += 1
        return True


def make_error(message):
    return classify_camera_error(CameraUnavailableError(message))


def test_camera_error_notifies_once_and_restores_title_after_success():
    icon = NotifyingIcon()
    service = FakeCameraService()
    service.info = make_error("camera is in use")
    tray = TrayApplication(service, RecordingScheduler(), icon)

    tray.handle_result(SampleResult(status="camera_error", power="ac"))
    tray.handle_result(SampleResult(status="camera_error", power="ac"))

    assert icon.title == "LumiTray: Camera in use"
    assert len(icon.notifications) == 1

    service.info = None
    tray.handle_result(SampleResult(status="adjusted", power="ac"))

    assert icon.title == DEFAULT_TITLE

    service.info = make_error("camera is in use")
    tray.handle_result(SampleResult(status="camera_error", power="ac"))

    assert len(icon.notifications) == 2


def test_error_detail_menu_row_contains_user_and_technical_message():
    service = FakeCameraService()
    service.info = make_error("camera is in use")
    tray = TrayApplication(service, RecordingScheduler(), FakeIcon())

    items = list(tray._create_menu())
    detail = next(item for item in items if "Close apps using it" in str(item))

    assert detail.visible
    assert service.info.technical_message in str(detail)

    service.info = None
    assert all("Close apps using it" not in str(item) for item in tray._create_menu())


def test_retry_now_requests_an_immediate_sample():
    scheduler = RecordingScheduler()
    tray = TrayApplication(FakeCameraService(), scheduler, FakeIcon())

    tray.retry_now(None, None)

    assert scheduler.requests == [None]


def test_missing_camera_quick_fix_resets_rescans_then_retries():
    service = FakeCameraService()
    service.info = make_error("Camera 0 is not available")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.quick_fix(None, None)

    assert len(scheduler.requests) == 1
    scheduler.requests[0]()
    assert service.reset_calls == 1
    assert actions.rescan_calls == 1


def test_busy_quick_fix_resets_without_rescanning():
    service = FakeCameraService()
    service.info = make_error("camera is in use")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.quick_fix(None, None)
    scheduler.requests[0]()

    assert service.reset_calls == 1
    assert actions.rescan_calls == 0


def test_dark_quick_fix_retries_without_resetting_backend():
    service = FakeCameraService()
    service.info = classify_camera_error(
        InvalidFrameError("Camera frame is too dark; the lens may be covered")
    )
    scheduler = RecordingScheduler()
    tray = TrayApplication(service, scheduler, FakeIcon())

    tray.quick_fix(None, None)

    assert scheduler.requests == [None]
    assert service.reset_calls == 0


def test_privacy_quick_fix_opens_settings_without_retrying():
    service = FakeCameraService()
    service.info = make_error("Access is denied by privacy settings")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.quick_fix(None, None)

    assert actions.privacy_calls == 1
    assert scheduler.requests == []


def test_persistent_missing_error_offers_device_manager():
    service = FakeCameraService()
    service.info = make_error("Camera 0 is not available")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.handle_result(SampleResult(status="camera_error", power="ac"))
    tray.quick_fix(None, None)
    scheduler.requests[0]()
    tray.handle_result(SampleResult(status="camera_error", power="ac"))

    assert tray._quick_fix_label() == "Open Device Manager"

    tray.quick_fix(None, None)

    assert actions.device_manager_calls == 1
    assert len(scheduler.requests) == 1


def test_persistent_driver_error_offers_troubleshooting():
    service = FakeCameraService()
    service.info = make_error("Native Windows camera capture failed: driver error")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.handle_result(SampleResult(status="camera_error", power="ac"))
    tray.quick_fix(None, None)
    scheduler.requests[0]()
    tray.handle_result(SampleResult(status="camera_error", power="ac"))

    assert tray._quick_fix_label() == "Open camera troubleshooting"

    tray.quick_fix(None, None)

    assert actions.troubleshooting_calls == 1
    assert len(scheduler.requests) == 1
