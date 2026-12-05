from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
from dataclasses import asdict
from logging.handlers import RotatingFileHandler

from lumitray import __version__
from lumitray.app import LumiTrayService
from lumitray.backends.camera_factory import create_camera_sampler
from lumitray.backends.factory import create_brightness_backend
from lumitray.backends.power import PsutilPowerMonitor
from lumitray.config import ConfigStore
from lumitray.integration import install_launchers, uninstall_launchers
from lumitray.scheduler import Scheduler
from lumitray.settings import update_settings


def default_config_store() -> ConfigStore:
    from platformdirs import user_config_path

    return ConfigStore(user_config_path("LumiTray", "LumiTray") / "config.json")


def configure_file_logging() -> None:
    from platformdirs import user_log_path

    log_path = user_log_path("LumiTray", "LumiTray") / "lumitray.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_path, maxBytes=256_000, backupCount=1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def build_service() -> tuple[LumiTrayService, PsutilPowerMonitor]:
    store = default_config_store()
    config = store.load()
    power = PsutilPowerMonitor()
    service = LumiTrayService(
        config=config,
        sampler=create_camera_sampler(config.camera_index),
        power_monitor=power,
        brightness=create_brightness_backend(),
        config_store=store,
    )
    return service, power


def verify_brightness_change(backend, delta: int = 5) -> dict[str, int | bool]:
    if not 1 <= delta <= 20:
        raise ValueError("Brightness test delta must be between 1 and 20")
    original = backend.get_brightness()
    target = original + delta
    if target > 100:
        target = original - delta
    if not 0 <= target <= 100 or target == original:
        raise RuntimeError("No safe temporary brightness target is available")

    result: dict[str, int | bool] = {"original": original, "target": target}
    try:
        backend.set_brightness(target)
        result["observed"] = backend.get_brightness()
    finally:
        backend.set_brightness(original)
        result["restored"] = backend.get_brightness()

    result["change_detected"] = result["observed"] != original
    if not result["change_detected"]:
        raise RuntimeError(
            "Brightness value did not change; the original value was restored"
        )
    if result["restored"] != original:
        raise RuntimeError(
            f"Brightness changed but restoration failed: {result['restored']} != {original}"
        )
    return result


def _print(data) -> None:
    print(json.dumps(data, indent=2, sort_keys=True))


def _diagnose() -> int:
    power = PsutilPowerMonitor()
    data = {
        "application": "LumiTray",
        "version": __version__,
        "platform": platform.system(),
        "platform_release": platform.release(),
        "power": power.power_state().value,
    }
    try:
        data["brightness"] = create_brightness_backend().get_brightness()
        data["brightness_backend"] = "ok"
    except Exception as error:
        data["brightness_backend"] = "error"
        data["brightness_error"] = str(error)
    _print(data)
    return 0 if data["brightness_backend"] == "ok" else 2


def _sample() -> int:
    store = default_config_store()
    config = store.load()
    try:
        sample = create_camera_sampler(config.camera_index).sample()
    except Exception as error:
        _print({"status": "camera_error", "message": str(error)})
        return 2
    _print(
        {
            "status": "ok",
            "luminance": sample.luminance,
            "acquisition_seconds": sample.acquisition_seconds,
            "image_saved": False,
        }
    )
    return 0


def _brightness_test(delta: int) -> int:
    try:
        result = verify_brightness_change(create_brightness_backend(), delta)
    except Exception as error:
        _print({"status": "brightness_error", "message": str(error)})
        return 2
    _print({"status": "ok", **result})
    return 0


def _once() -> int:
    configure_file_logging()
    service, _ = build_service()
    result = service.run_once()
    _print(asdict(result))
    return 2 if result.status.endswith("_error") else 0


def _settings(
    minimum: int | None,
    maximum: int | None,
    interval_minutes: int | None = None,
    disable_on_battery: bool | None = None,
    debug_mode: bool | None = None,
) -> int:
    store = default_config_store()
    if all(
        value is None
        for value in (
            minimum,
            maximum,
            interval_minutes,
            disable_on_battery,
            debug_mode,
        )
    ):
        try:
            from lumitray.settings_dialog import run_settings_dialog

            return 0 if run_settings_dialog(store) else 1
        except Exception as error:
            _print({"status": "settings_error", "message": str(error)})
            return 2
    try:
        config = update_settings(
            store,
            minimum=minimum,
            maximum=maximum,
            capture_interval_minutes=interval_minutes,
            disable_on_battery=disable_on_battery,
            debug_mode=debug_mode,
        )
    except (OSError, ValueError) as error:
        _print({"status": "settings_error", "message": str(error)})
        return 2
    _print(
        {
            "status": "ok",
            "min_brightness_percent": config.min_brightness_percent,
            "max_brightness_percent": config.max_brightness_percent,
            "capture_interval_minutes": config.capture_interval_minutes,
            "disable_on_battery": config.disable_on_battery,
            "debug_mode": config.debug_mode,
        }
    )
    return 0


def _install(autostart: bool) -> int:
    try:
        path = install_launchers(autostart=autostart)
        store = default_config_store()
        if autostart:
            config = store.load()
            config.autostart = True
            store.save(config)
    except (OSError, RuntimeError) as error:
        _print({"status": "install_error", "message": str(error)})
        return 2
    _print({"status": "ok", "launcher": str(path)})
    return 0


def _uninstall() -> int:
    try:
        uninstall_launchers()
        store = default_config_store()
        config = store.load()
        config.autostart = False
        store.save(config)
    except (OSError, RuntimeError) as error:
        _print({"status": "uninstall_error", "message": str(error)})
        return 2
    _print({"status": "ok", "configuration_preserved": True})
    return 0


def _tray() -> int:
    configure_file_logging()
    from lumitray.tray import run_tray

    service, power = build_service()
    scheduler = Scheduler(service, power)
    run_tray(service, scheduler)
    return 0


def tray_main() -> int:
    return main()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lumitray")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("diagnose", help="Check power and brightness support")
    commands.add_parser("sample", help="Capture one frame without saving it")
    commands.add_parser("once", help="Run one automatic adjustment cycle")
    test = commands.add_parser(
        "brightness-test", help="Temporarily change brightness and restore it"
    )
    test.add_argument("--delta", type=int, default=5)
    settings = commands.add_parser(
        "settings", help="Open or update brightness settings"
    )
    settings.add_argument("--min", type=int, dest="minimum")
    settings.add_argument("--max", type=int, dest="maximum")
    settings.add_argument("--interval-minutes", type=int, dest="interval_minutes")
    settings.add_argument(
        "--disable-on-battery",
        action=argparse.BooleanOptionalAction,
        default=None,
    )
    settings.add_argument(
        "--debug",
        action=argparse.BooleanOptionalAction,
        default=None,
    )
    install = commands.add_parser(
        "install", help="Create per-user application launchers"
    )
    install.add_argument("--autostart", action="store_true")
    commands.add_parser("uninstall", help="Remove launchers but preserve configuration")
    commands.add_parser("tray", help="Run in the system tray")
    args = parser.parse_args(argv)

    if args.command == "diagnose":
        return _diagnose()
    if args.command == "sample":
        return _sample()
    if args.command == "once":
        return _once()
    if args.command == "brightness-test":
        return _brightness_test(args.delta)
    if args.command == "settings":
        return _settings(
            args.minimum,
            args.maximum,
            args.interval_minutes,
            args.disable_on_battery,
            args.debug,
        )
    if args.command == "install":
        return _install(args.autostart)
    if args.command == "uninstall":
        return _uninstall()
    if args.command in (None, "tray"):
        return _tray()
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
