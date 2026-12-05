import tomllib
from pathlib import Path


def test_release_version_and_entry_points():
    root = Path(__file__).parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))

    assert project["project"]["version"] == "0.4.0"
    assert project["project"]["scripts"]["lumitray"] == "lumitray.cli:main"
    assert (
        project["project"]["gui-scripts"]["lumitray-tray"] == "lumitray.cli:tray_main"
    )
    assert (root / ".github/workflows/release.yml").exists()


def test_linux_release_build_uses_virtual_display_for_tray():
    root = Path(__file__).parents[1]
    workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert "xvfb-run -a python -m pytest -q" in workflow
    assert "xvfb-run -a python -m PyInstaller" in workflow


def test_release_publication_is_repeatable():
    root = Path(__file__).parents[1]
    workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert (
        'gh release create "${GITHUB_REF_NAME}" --repo "${GITHUB_REPOSITORY}"'
        in workflow
    )
    assert "skip-existing: true" in workflow


def test_release_workflow_bakes_release_flag_for_artifacts():
    root = Path(__file__).parents[1]
    workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
    release_source = (root / "src/lumitray/release.py").read_text(encoding="utf-8")
    bake = (
        "sed -i 's/^RELEASE_BUILD = False$/RELEASE_BUILD = True/' "
        "src/lumitray/release.py"
    )

    assert "RELEASE_BUILD = False" in release_source
    assert workflow.count(bake) == 2
    assert workflow.index(bake) < workflow.index("python -m build")
    assert workflow.rindex(bake) < workflow.index("python -m PyInstaller")


def test_python_314_build_does_not_require_unsupported_winsdk():
    root = Path(__file__).parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert (
        "winsdk>=1.0.0b10; platform_system == 'Windows' and python_version < '3.14'"
        in project["project"]["dependencies"]
    )
    assert workflow.count('python-version: "3.14"') == 2
