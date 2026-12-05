from __future__ import annotations

import logging
import subprocess

import pystray
from PIL import Image, ImageDraw

from lumitray.autostart import set_autostart
from lumitray.camera_actions import CameraActions
from lumitray.camera_recovery import (
    CameraErrorCategory,
    RecoveryAction,
    quick_fix_for,
)
from lumitray.instance_lock import SingleInstance
from lumitray.models import SampleResult
from lumitray.settings import settings_process_command

DEFAULT_TITLE = "LumiTray automatic brightness"


def create_icon_image() -> Image.Image:
    image = Image.new("RGBA", (64, 64), (24, 28, 36, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((14, 14, 50, 50), fill=(255, 196, 66, 255))
    draw.ellipse((23, 23, 41, 41), fill=(255, 239, 170, 255))
    return image


class TrayApplication:
    def __init__(self, service, scheduler, icon=None, actions=None):
        self.service = service
        self.scheduler = scheduler
        self.actions = actions or CameraActions()
        self._notified_category: CameraErrorCategory | None = None
        self._quick_fix_attempted: CameraErrorCategory | None = None
        self.icon = icon or pystray.Icon(
            "LumiTray",
            create_icon_image(),
            DEFAULT_TITLE,
            menu=self._create_menu(),
        )
        self.scheduler.on_result = self.handle_result

    def _create_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(
                lambda item: self.service.status_text(), None, enabled=False
            ),
            pystray.MenuItem(
                lambda item: self.service.error_detail_text() or "",
                None,
                enabled=False,
                visible=self._camera_error_visible,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Retry now",
                self.retry_now,
                visible=self._camera_error_visible,
            ),
            pystray.MenuItem(
                lambda item: self._quick_fix_label(),
                self.quick_fix,
                visible=self._camera_error_visible,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Pause for 15 minutes", self.pause),
            pystray.MenuItem("Resume", self.resume),
            pystray.MenuItem("Brightness bias +5%", lambda icon, item: self._bias(5)),
            pystray.MenuItem("Brightness bias -5%", lambda icon, item: self._bias(-5)),
            pystray.MenuItem("Settings…", self.open_settings),
            pystray.MenuItem("Quick calibration", self.quick_calibrate),
            pystray.MenuItem(
                "Automatic adjustment",
                self.toggle_enabled,
                checked=lambda item: self.service.config.enabled,
            ),
            pystray.MenuItem(
                "Start with login",
                self.toggle_autostart,
                checked=lambda item: self.service.config.autostart,
            ),
            pystray.MenuItem("Exit", self.exit),
        )

    def _camera_error_visible(self, item) -> bool:
        return self.service.camera_error_info() is not None

    def _quick_fix_label(self) -> str:
        info = self.service.camera_error_info()
        if info is None:
            return ""
        return quick_fix_for(
            info.category,
            retried=self._quick_fix_attempted == info.category,
        ).label

    def handle_result(self, result: SampleResult) -> None:
        info = self.service.camera_error_info()
        if info is None:
            self._notified_category = None
            self._quick_fix_attempted = None
            self.icon.title = DEFAULT_TITLE
            return
        self.icon.title = f"LumiTray: {info.tooltip}"
        if info.category != self._notified_category:
            self._notified_category = info.category
            self._quick_fix_attempted = None
            if hasattr(self.icon, "notify"):
                self.icon.notify(info.user_message, "LumiTray camera error")

    def retry_now(self, icon, item) -> None:
        self.scheduler.request_sample()

    def quick_fix(self, icon, item) -> None:
        info = self.service.camera_error_info()
        if info is None:
            return
        fix = quick_fix_for(
            info.category,
            retried=self._quick_fix_attempted == info.category,
        )
        if fix.action is RecoveryAction.OPEN_PRIVACY:
            self.actions.open_privacy_settings()
            return
        if fix.action is RecoveryAction.OPEN_DEVICE_MANAGER:
            self.actions.open_device_manager()
            return
        if fix.action is RecoveryAction.OPEN_TROUBLESHOOTING:
            self.actions.open_troubleshooting()
            return
        self._quick_fix_attempted = info.category
        if fix.action is RecoveryAction.RESET_RETRY:
            category = info.category
            self.scheduler.request_sample(
                before_sample=lambda: self._reset_for(category)
            )
        else:
            self.scheduler.request_sample()

    def _reset_for(self, category: CameraErrorCategory) -> None:
        self.service.reset_camera()
        if category is CameraErrorCategory.MISSING:
            self.actions.rescan_devices()

    def run(self) -> None:
        try:
            self.icon.run(setup=self._start_after_ready)
        finally:
            self.scheduler.stop()

    def _start_after_ready(self, icon=None) -> None:
        target = self.icon if icon is None else icon
        target.visible = True
        self.scheduler.start()

    def pause(self, icon, item) -> None:
        self.service.pause()

    def resume(self, icon, item) -> None:
        self.service.resume()

    def _bias(self, delta: int) -> None:
        self.service.adjust_bias(delta)

    def open_settings(self, icon, item) -> None:
        try:
            result = subprocess.run(settings_process_command(), check=False)
        except OSError as error:
            if hasattr(icon, "notify"):
                icon.notify(str(error), "LumiTray settings failed")
            return
        if result.returncode == 0:
            self.service.apply_saved_settings()
        elif result.returncode != 1 and hasattr(icon, "notify"):
            icon.notify(
                f"Settings exited with code {result.returncode}",
                "LumiTray settings failed",
            )

    def quick_calibrate(self, icon, item) -> None:
        try:
            self.service.quick_calibrate()
        except Exception as error:
            logging.getLogger(__name__).warning("Calibration failed: %s", error)
            if hasattr(icon, "notify"):
                icon.notify(str(error), "LumiTray calibration failed")

    def toggle_enabled(self, icon, item) -> None:
        self.service.set_enabled(not self.service.config.enabled)

    def toggle_autostart(self, icon, item) -> None:
        enabled = not self.service.config.autostart
        try:
            set_autostart(enabled)
            self.service.config.autostart = enabled
            self.service._save()
        except (OSError, RuntimeError) as error:
            logging.getLogger(__name__).warning("Autostart change failed: %s", error)

    def exit(self, icon, item) -> None:
        self.scheduler.stop()
        icon.stop()


def run_tray(service, scheduler) -> None:
    from platformdirs import user_config_path

    lock = SingleInstance(user_config_path("LumiTray", "LumiTray") / "lumitray.lock")
    if not lock.acquire():
        logging.getLogger(__name__).warning(
            "Another LumiTray instance is already running"
        )
        return
    try:
        TrayApplication(service, scheduler).run()
    finally:
        lock.release()
