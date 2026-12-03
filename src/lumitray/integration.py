from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

from lumitray.autostart import set_autostart


def application_launcher_path() -> Path:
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
            / "LumiTray.cmd"
        )
    if sys.platform.startswith("linux"):
        data = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))
        return data / "applications" / "lumitray.desktop"
    raise RuntimeError(f"Application launchers are not supported on {sys.platform}")


def tray_launch_command() -> list[str]:
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable)
        name = "lumitray-tray.exe" if sys.platform == "win32" else "lumitray-tray"
        tray_executable = executable.with_name(name)
        if tray_executable.exists():
            return [str(tray_executable)]
        return [str(executable), "tray"]
    executable = sys.executable
    if sys.platform == "win32":
        executable = str(Path(executable).with_name("pythonw.exe"))
    return [executable, "-m", "lumitray", "tray"]


def install_launchers(autostart: bool = False) -> Path:
    path = application_launcher_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    command = tray_launch_command()
    if sys.platform == "win32":
        path.write_text(
            "@" + subprocess.list2cmdline(command) + "\r\n", encoding="utf-8"
        )
    else:
        path.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=LumiTray\n"
            "Comment=Privacy-preserving automatic laptop brightness\n"
            f"Exec={shlex.join(command)}\n"
            "Terminal=false\n"
            "Categories=Utility;\n",
            encoding="utf-8",
        )
    if autostart:
        set_autostart(True)
    return path


def uninstall_launchers() -> None:
    application_launcher_path().unlink(missing_ok=True)
    set_autostart(False)
