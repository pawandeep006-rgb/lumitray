from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path


def autostart_path() -> Path:
    if sys.platform == "win32":
        roaming = Path(
            os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
        )
        return (
            roaming
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "Startup"
            / "LumiTray.cmd"
        )
    if sys.platform.startswith("linux"):
        config = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
        return config / "autostart" / "lumitray.desktop"
    raise RuntimeError(f"Autostart is not supported on {sys.platform}")


def set_autostart(enabled: bool) -> None:
    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        executable = Path(sys.executable).with_name("pythonw.exe")
        path.write_text(
            f'@"{executable}" -m lumitray tray\r\n', encoding="utf-8"
        )
    else:
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=LumiTray\n"
            f"Exec={shlex.quote(sys.executable)} -m lumitray tray\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
        path.write_text(content, encoding="utf-8")
