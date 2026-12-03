import tomllib
from pathlib import Path


def test_release_version_and_entry_points():
    root = Path(__file__).parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))

    assert project["project"]["version"] == "0.2.0"
    assert project["project"]["scripts"]["lumitray"] == "lumitray.cli:main"
    assert project["project"]["gui-scripts"]["lumitray-tray"] == "lumitray.cli:tray_main"
    assert (root / ".github/workflows/release.yml").exists()


def test_linux_release_build_uses_virtual_display_for_tray():
    root = Path(__file__).parents[1]
    workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert "xvfb-run -a python -m pytest -q" in workflow
    assert "xvfb-run -a python -m PyInstaller" in workflow


def test_release_publication_is_repeatable():
    root = Path(__file__).parents[1]
    workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert 'gh release create "${GITHUB_REF_NAME}" --repo "${GITHUB_REPOSITORY}"' in workflow
    assert "skip-existing: true" in workflow
