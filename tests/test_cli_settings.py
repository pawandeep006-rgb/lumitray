import json

from lumitray.cli import main
from lumitray.config import ConfigStore


def test_cli_settings_updates_only_requested_limit(tmp_path, monkeypatch, capsys):
    store = ConfigStore(tmp_path / "config.json")
    monkeypatch.setattr("lumitray.cli.default_config_store", lambda: store)

    result = main(["settings", "--min", "25"])

    assert result == 0
    assert store.load().min_brightness_percent == 25
    assert store.load().max_brightness_percent == 100
    assert json.loads(capsys.readouterr().out)["min_brightness_percent"] == 25


def test_cli_settings_rejects_invalid_range(tmp_path, monkeypatch, capsys):
    store = ConfigStore(tmp_path / "config.json")
    monkeypatch.setattr("lumitray.cli.default_config_store", lambda: store)

    result = main(["settings", "--min", "100"])

    assert result == 2
    assert store.load().min_brightness_percent == 70
    assert json.loads(capsys.readouterr().out)["status"] == "settings_error"


def test_cli_settings_updates_capture_and_debug_preferences(
    tmp_path, monkeypatch, capsys
):
    store = ConfigStore(tmp_path / "config.json")
    monkeypatch.setattr("lumitray.cli.default_config_store", lambda: store)

    result = main(
        [
            "settings",
            "--interval-minutes",
            "5",
            "--no-disable-on-battery",
            "--debug",
        ]
    )

    assert result == 0
    loaded = store.load()
    assert loaded.capture_interval_minutes == 5
    assert loaded.disable_on_battery is False
    assert loaded.debug_mode is True
    payload = json.loads(capsys.readouterr().out)
    assert payload["capture_interval_minutes"] == 5
    assert payload["disable_on_battery"] is False
    assert payload["debug_mode"] is True


def test_cli_settings_rejects_invalid_capture_interval(tmp_path, monkeypatch, capsys):
    store = ConfigStore(tmp_path / "config.json")
    monkeypatch.setattr("lumitray.cli.default_config_store", lambda: store)

    result = main(["settings", "--interval-minutes", "11"])

    assert result == 2
    assert store.load().capture_interval_minutes == 2
    assert json.loads(capsys.readouterr().out)["status"] == "settings_error"


def test_cli_settings_rejects_debug_in_release_build(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("lumitray.release.RELEASE_BUILD", True)
    store = ConfigStore(tmp_path / "config.json")
    monkeypatch.setattr("lumitray.cli.default_config_store", lambda: store)

    result = main(["settings", "--debug"])

    assert result == 2
    assert store.load().debug_mode is False
    assert json.loads(capsys.readouterr().out)["status"] == "settings_error"


def test_cli_install_and_uninstall_delegate_to_integration(
    tmp_path, monkeypatch, capsys
):
    store = ConfigStore(tmp_path / "config.json")
    launcher = tmp_path / "LumiTray.cmd"
    calls = []

    def fake_install(autostart=False):
        calls.append(autostart)
        return launcher

    monkeypatch.setattr("lumitray.cli.default_config_store", lambda: store)
    monkeypatch.setattr("lumitray.cli.install_launchers", fake_install)
    monkeypatch.setattr(
        "lumitray.cli.uninstall_launchers", lambda: calls.append("remove")
    )

    assert main(["install", "--autostart"]) == 0
    assert store.load().autostart is True
    assert main(["uninstall"]) == 0
    assert store.load().autostart is False
    assert calls == [True, "remove"]
    capsys.readouterr()
