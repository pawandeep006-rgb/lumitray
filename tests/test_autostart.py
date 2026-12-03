from lumitray.autostart import autostart_path, set_autostart


def test_windows_autostart_creates_and_removes_launcher(tmp_path, monkeypatch):
    monkeypatch.setattr("lumitray.autostart.sys.platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr("lumitray.autostart.sys.executable", str(tmp_path / "python.exe"))

    path = autostart_path()
    set_autostart(True)

    assert path.exists()
    assert "pythonw.exe" in path.read_text(encoding="utf-8")
    assert "-m lumitray tray" in path.read_text(encoding="utf-8")

    set_autostart(False)
    assert not path.exists()


def test_linux_autostart_creates_desktop_entry(tmp_path, monkeypatch):
    monkeypatch.setattr("lumitray.autostart.sys.platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr("lumitray.autostart.sys.executable", "/opt/lumitray/python")

    path = autostart_path()
    set_autostart(True)

    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert "Exec=/opt/lumitray/python -m lumitray tray" in content

    set_autostart(False)
    assert not path.exists()
