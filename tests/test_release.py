from lumitray import release
from lumitray.config import AppConfig


def test_source_build_allows_debug_mode_when_configured():
    assert release.RELEASE_BUILD is False
    assert release.debug_mode_available() is True
    assert release.debug_logging_enabled(AppConfig(debug_mode=True)) is True


def test_debug_mode_is_off_when_not_configured():
    assert release.debug_logging_enabled(AppConfig(debug_mode=False)) is False


def test_release_build_disables_debug_even_when_configured(monkeypatch):
    monkeypatch.setattr(release, "RELEASE_BUILD", True)

    assert release.debug_mode_available() is False
    assert release.debug_logging_enabled(AppConfig(debug_mode=True)) is False
