from __future__ import annotations

import logging
import subprocess

import pystray
from PIL import Image, ImageDraw

from lumitray.autostart import set_autostart
from lumitray.instance_lock import SingleInstance
from lumitray.settings import settings_process_command


def create_icon_image() -> Image.Image:
    image = Image.new("RGBA", (64, 64), (24, 28, 36, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((14, 14, 50, 50), fill=(255, 196, 66, 255))
    draw.ellipse((23, 23, 41, 41), fill=(255, 239, 170, 255))
    return image


class TrayApplication:
    def __init__(self, service, scheduler, icon=None):
        self.service = service
        self.scheduler = scheduler
        self.icon = icon or pystray.Icon(
            "LumiTray",
            create_icon_image(),
            "LumiTray automatic brightness",
            menu=self._create_menu(),
        )

    def _create_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(lambda item: self.service.status_text(), None, enabled=False),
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

    def run(self) -> None:
        self.scheduler.start()
        try:
            self.icon.run()
        finally:
            self.scheduler.stop()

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
        logging.getLogger(__name__).warning("Another LumiTray instance is already running")
        return
    try:
        TrayApplication(service, scheduler).run()
    finally:
        lock.release()
