from lumitray.integration import (
    application_launcher_path,
    install_launchers,
    uninstall_launchers,
)


def test_windows_application_launcher_install_and_remove(tmp_path, monkeypatch):
    monkeypatch.setattr("lumitray.integration.sys.platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(
        "lumitray.integration.sys.executable", str(tmp_path / "python.exe")
    )

    path = install_launchers()

    assert path == application_launcher_path()
    assert "pythonw.exe" in path.read_text(encoding="utf-8")
    assert "-m lumitray tray" in path.read_text(encoding="utf-8")

    uninstall_launchers()
    assert not path.exists()


def test_linux_application_launcher_install_and_remove(tmp_path, monkeypatch):
    monkeypatch.setattr("lumitray.integration.sys.platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr("lumitray.integration.sys.executable", "/opt/lumitray/python")
    autostart_calls = []
    monkeypatch.setattr(
        "lumitray.integration.set_autostart",
        lambda enabled: autostart_calls.append(enabled),
    )

    path = install_launchers(autostart=True)

    content = path.read_text(encoding="utf-8")
    assert "Exec=/opt/lumitray/python -m lumitray tray" in content
    assert path.parent == tmp_path / "applications"

    uninstall_launchers()
    assert not path.exists()
    assert autostart_calls == [True, False]
