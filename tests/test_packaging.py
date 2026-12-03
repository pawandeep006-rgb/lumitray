import tomllib
from pathlib import Path


def test_release_version_and_entry_points():
    root = Path(__file__).parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))

    assert project["project"]["version"] == "0.2.0"
    assert project["project"]["scripts"]["lumitray"] == "lumitray.cli:main"
    assert project["project"]["gui-scripts"]["lumitray-tray"] == "lumitray.cli:tray_main"
    assert (root / ".github/workflows/release.yml").exists()
