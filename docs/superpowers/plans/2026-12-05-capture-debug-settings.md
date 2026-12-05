# LumiTray Capture and Debug Settings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a configurable 1–10 minute capture interval, a default-on "Disable on battery" gate, and release-gated debug logging to the existing Windows/Python LumiTray tray application.

**Architecture:** Extend the existing `AppConfig`/atomic `ConfigStore` rather than adding a parallel settings system. The scheduler reads the single capture interval from the running service's config, the service applies the battery gate before touching brightness or the camera, and a new `lumitray.release` module centralizes the build-time debug gate. The settings dialog and CLI both write through one `update_settings` function, and the GitHub release workflow bakes `RELEASE_BUILD = True` into published artifacts.

**Tech Stack:** Python 3.11+, dataclasses, Tkinter, pystray, pytest, PyInstaller, GitHub Actions.

## Global Constraints

- There is exactly one capture interval setting: an integer from `1` to `10` minutes inclusive, default `2` minutes.
- `Disable on battery` defaults to enabled. While it is enabled and power is `BATTERY`, LumiTray must not open the camera, measure luminance, read or change screen brightness, or save settings as part of sampling.
- When `Disable on battery` is disabled, battery operation uses the same interval and capture/brightness behavior as AC operation.
- The scheduler continues polling power while the battery gate is active. Power transitions schedule an immediate sample check so normal operation resumes when AC returns.
- Camera capture remains 320×240 on both backends. Frames remain in memory for luminance measurement and are never written as photo files.
- `Debug mode` defaults to disabled. In source and ordinary local builds it writes numeric luminance and current/target brightness details to the existing rotating log file; it must never enable photo saving.
- `RELEASE_BUILD` is `False` in source and ordinary local builds. The release workflow bakes it to `True` before creating published artifacts. When true, debug mode and detailed luminance/brightness logging are disabled regardless of saved configuration.
- Preserve the existing package name, privacy model, configuration location/format, logging location/rotation, Tk style, and tray architecture.
- Do not add dependencies, administrator requirements, a parallel configuration file, or photo persistence.
- Every behavior change follows test-first development. Run the full suite and compile the application before claiming completion.

## File Structure

- Modify `src/lumitray/config.py`: replace the AC/battery interval fields with `capture_interval_minutes`, add `disable_on_battery` and `debug_mode`, and add interval validation.
- Create `src/lumitray/release.py`: source-local `RELEASE_BUILD` flag plus `debug_mode_available()` and `debug_logging_enabled()`.
- Modify `src/lumitray/app.py`: battery power gate and conditional detailed debug log line.
- Modify `src/lumitray/scheduler.py`: replace the hard-coded power-dependent interval with the configured capture interval.
- Modify `src/lumitray/settings.py`: add `update_settings` for capture/debug/brightness fields while keeping `update_brightness_limits` as a wrapper.
- Modify `src/lumitray/cli.py`: add settings flags, route them through `update_settings`, and preserve the no-flag dialog behavior.
- Modify `src/lumitray/settings_dialog.py`: add the interval slider and two checkboxes, with debug disabled in release builds.
- Modify `.github/workflows/release.yml`: bake `RELEASE_BUILD = True` before building Python and PyInstaller artifacts.
- Modify `README.md`: document the interval, battery behavior, debug mode, and release gating.
- Add or update focused tests in `tests/test_config.py`, `tests/test_release.py`, `tests/test_app.py`, `tests/test_scheduler.py`, `tests/test_settings.py`, `tests/test_cli_settings.py`, `tests/test_settings_dialog.py`, and `tests/test_packaging.py`.
- Do not modify `src/lumitray/camera.py`, `src/lumitray/backends/windows_camera.py`, or the 320×240 capture paths; existing privacy behavior is retained.

---

### Task 1: Capture and Debug Configuration

**Files:**
- Modify: `src/lumitray/config.py`
- Modify: `tests/test_config.py`

**Interfaces:**
- Consumes: existing `_clamp`, `validate_brightness_limits`, `ConfigStore`.
- Produces: `validate_capture_interval_minutes(minutes: int) -> None`.
- Produces: `AppConfig.capture_interval_minutes: int = 2`, `AppConfig.disable_on_battery: bool = True`, `AppConfig.debug_mode: bool = False`.
- Produces: `AppConfig.from_dict` parsing that clamps interval integers to `1..10`, defaults non-integers to `2`, treats `disable_on_battery` as true unless explicitly `False`, and treats `debug_mode` as true only when explicitly `True`.

- [ ] **Step 1: Write the failing configuration tests**

Replace the entire `test_defaults_use_required_intervals` function in `tests/test_config.py` with:

```python
def test_defaults_use_capture_interval_and_privacy_settings(tmp_path):
    store = ConfigStore(tmp_path / "config.json")

    config = store.load()

    assert config.capture_interval_minutes == 2
    assert config.disable_on_battery is True
    assert config.debug_mode is False
    assert config.deadband_percent == 3
    assert config.max_step_percent == 8
```

Replace the entire `test_validation_clamps_unsafe_values` function in `tests/test_config.py` with:

```python
def test_validation_clamps_unsafe_values(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"capture_interval_minutes": 99, '
        '"bias_percent": 500, "smoothing_factor": 4, "camera_index": -2}',
        encoding="utf-8",
    )

    config = ConfigStore(path).load()

    assert config.capture_interval_minutes == 10
    assert config.bias_percent == 100
    assert config.smoothing_factor == 1.0
    assert config.camera_index == 0
```

Append these tests to `tests/test_config.py`:

```python
def test_capture_and_debug_settings_round_trip(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    config = store.load()
    config.capture_interval_minutes = 7
    config.disable_on_battery = False
    config.debug_mode = True
    store.save(config)

    loaded = store.load()

    assert loaded.capture_interval_minutes == 7
    assert loaded.disable_on_battery is False
    assert loaded.debug_mode is True


@pytest.mark.parametrize(
    "raw_value,expected",
    [
        (0, 1),
        (11, 10),
        ("fast", 2),
        (True, 2),
    ],
)
def test_capture_interval_parsing_clamps_or_defaults(tmp_path, raw_value, expected):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"capture_interval_minutes": raw_value}),
        encoding="utf-8",
    )

    assert ConfigStore(path).load().capture_interval_minutes == expected


def test_direct_invalid_capture_interval_is_rejected():
    with pytest.raises(ValueError, match="1 to 10"):
        AppConfig(capture_interval_minutes=0)


def test_legacy_interval_keys_are_ignored(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"ac_interval_seconds": 10, "battery_interval_seconds": 20}',
        encoding="utf-8",
    )

    assert ConfigStore(path).load().capture_interval_minutes == 2
```

- [ ] **Step 2: Run the configuration tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_config.py -q`

Expected: FAIL with `AttributeError: 'AppConfig' object has no attribute 'capture_interval_minutes'` and unknown keyword argument errors for `capture_interval_minutes`.

- [ ] **Step 3: Implement the configuration fields and parsing**

In `src/lumitray/config.py`, replace the `_positive_int` helper with:

```python
def _bounded_int(value: Any, default: int, low: int, high: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        return default
    return max(low, min(high, value))
```

Add this function after `validate_brightness_limits`:

```python
def validate_capture_interval_minutes(minutes: int) -> None:
    if type(minutes) is not int or not 1 <= minutes <= 10:
        raise ValueError("Capture interval must be an integer from 1 to 10 minutes")
```

Replace the first fields inside `AppConfig` with:

```python
    capture_interval_minutes: int = 2
    disable_on_battery: bool = True
    debug_mode: bool = False
    camera_index: int = 0
    enabled: bool = True
    bias_percent: int = 0
    smoothing_factor: float = 0.35
    deadband_percent: int = 3
    max_step_percent: int = 8
    manual_pause_seconds: int = 900
    autostart: bool = False
    min_brightness_percent: int = 70
    max_brightness_percent: int = 100
    calibration_points: list[tuple[float, int]] = field(default_factory=list)
```

Replace `AppConfig.__post_init__` with:

```python
    def __post_init__(self) -> None:
        validate_brightness_limits(
            self.min_brightness_percent, self.max_brightness_percent
        )
        validate_capture_interval_minutes(self.capture_interval_minutes)
```

At the start of `AppConfig.from_dict`, immediately after `defaults = cls()`, add:

```python
        capture_interval = _bounded_int(
            raw.get("capture_interval_minutes"),
            defaults.capture_interval_minutes,
            1,
            10,
        )
```

Replace the `return cls(...)` call in `AppConfig.from_dict` with:

```python
        return cls(
            capture_interval_minutes=capture_interval,
            disable_on_battery=raw.get("disable_on_battery", True) is not False,
            debug_mode=raw.get("debug_mode", False) is True,
            camera_index=max(0, camera_index) if isinstance(camera_index, int) else 0,
            enabled=raw.get("enabled", True) is not False,
            bias_percent=round(_clamp(float(bias), -100.0, 100.0)),
            smoothing_factor=_clamp(float(smoothing), 0.01, 1.0),
            deadband_percent=round(_clamp(float(deadband), 0.0, 50.0)),
            max_step_percent=round(_clamp(float(max_step), 1.0, 100.0)),
            manual_pause_seconds=max(0, pause) if isinstance(pause, int) else 900,
            autostart=raw.get("autostart", False) is True,
            min_brightness_percent=minimum,
            max_brightness_percent=maximum,
            calibration_points=sorted(set(points)),
        )
```

The old `ac_interval_seconds=` and `battery_interval_seconds=` keyword arguments must not remain.

- [ ] **Step 4: Run configuration and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_config.py -q`

Expected: PASS.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lumitray/config.py tests/test_config.py
git commit -m "feat: add capture and debug configuration"
```

---

### Task 2: Release-Only Debug Gate

**Files:**
- Create: `src/lumitray/release.py`
- Test: `tests/test_release.py`

**Interfaces:**
- Produces: `release.RELEASE_BUILD: bool = False`.
- Produces: `debug_mode_available() -> bool`, which returns `not RELEASE_BUILD`.
- Produces: `debug_logging_enabled(config) -> bool`, which returns true only when `config.debug_mode` is true and the build is not a release build.
- Consumed by: `app.py`, `settings.py`, `settings_dialog.py`, and `cli.py` through those functions.

- [ ] **Step 1: Write the failing release-gate tests**

Create `tests/test_release.py` with:

```python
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
```

- [ ] **Step 2: Run the release tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_release.py -q`

Expected: FAIL with `ModuleNotFoundError: No module named 'lumitray.release'`.

- [ ] **Step 3: Implement the release gate**

Create `src/lumitray/release.py` with:

```python
from __future__ import annotations

from typing import Protocol


RELEASE_BUILD = False


class DebugConfig(Protocol):
    debug_mode: bool


def debug_mode_available() -> bool:
    return not RELEASE_BUILD


def debug_logging_enabled(config: DebugConfig) -> bool:
    return not RELEASE_BUILD and config.debug_mode is True
```

- [ ] **Step 4: Run the release tests and full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_release.py -q`

Expected: PASS.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lumitray/release.py tests/test_release.py
git commit -m "feat: add release-only debug gating"
```

---

### Task 3: Battery Gate and Detailed Debug Logging in the Service

**Files:**
- Modify: `src/lumitray/app.py`
- Modify: `tests/test_app.py`

**Interfaces:**
- Consumes: `debug_logging_enabled(config) -> bool` from `lumitray.release`.
- Consumes: `AppConfig.disable_on_battery` and `AppConfig.debug_mode`.
- Produces: `LumiTrayService.run_once()` returns `SampleResult(status="battery_skipped")` when the battery gate is active.
- Produces: a `debug luminance=... current_brightness=... target_brightness=... changed=... acquisition_seconds=...` INFO record only when debug logging is enabled.

- [ ] **Step 1: Write the failing service tests**

At the top of `tests/test_app.py`, change the imports to include `logging`:

```python
import logging

import pytest
```

Replace `FakePower` and `FakeBrightness` in `tests/test_app.py` with:

```python
class FakePower:
    def __init__(self, state=PowerState.AC):
        self.state = state

    def power_state(self):
        return self.state


class FakeBrightness:
    def __init__(self, value=50):
        self.value = value
        self.set_values = []
        self.read_calls = 0

    def get_brightness(self):
        self.read_calls += 1
        return self.value

    def set_brightness(self, value):
        self.value = value
        self.set_values.append(value)
```

Replace `make_service` with:

```python
def make_service(
    last_applied=None,
    reported_brightness=50,
    camera_error=None,
    power_state=PowerState.AC,
    debug_mode=False,
):
    service = LumiTrayService(
        config=AppConfig(debug_mode=debug_mode),
        sampler=FakeSampler(camera_error),
        power_monitor=FakePower(power_state),
        brightness=FakeBrightness(reported_brightness),
        config_store=FakeStore(),
        clock=lambda: 1000.0,
    )
    service.last_applied = last_applied
    return service
```

Append these tests to `tests/test_app.py`:

```python
def test_battery_skip_does_not_open_camera_or_change_brightness():
    service = make_service(power_state=PowerState.BATTERY, reported_brightness=50)

    result = service.run_once()

    assert result.status == "battery_skipped"
    assert service.sampler.calls == 0
    assert service.brightness.read_calls == 0
    assert service.brightness.set_values == []


def test_battery_behavior_can_use_normal_capture_and_adjustment():
    service = make_service(power_state=PowerState.BATTERY, reported_brightness=20)
    service.config.disable_on_battery = False

    result = service.run_once()

    assert result.status == "adjusted"
    assert result.target_brightness == 28
    assert service.sampler.calls == 1


def test_normal_operation_resumes_when_ac_power_returns():
    power = FakePower(PowerState.BATTERY)
    service = LumiTrayService(
        config=AppConfig(),
        sampler=FakeSampler(),
        power_monitor=power,
        brightness=FakeBrightness(20),
        config_store=FakeStore(),
        clock=lambda: 1000.0,
    )

    assert service.run_once().status == "battery_skipped"

    power.state = PowerState.AC

    result = service.run_once()

    assert result.status == "adjusted"
    assert service.sampler.calls == 1
    assert service.brightness.set_values == [28]


def test_debug_mode_logs_luminance_and_brightness_details(caplog):
    service = make_service(reported_brightness=20, debug_mode=True)

    with caplog.at_level(logging.INFO):
        service.run_once()

    assert "debug luminance=0.400000" in caplog.text
    assert "current_brightness=20" in caplog.text
    assert "target_brightness=28" in caplog.text
    assert "acquisition_seconds=0.100" in caplog.text


def test_release_build_suppresses_debug_details(caplog, monkeypatch):
    monkeypatch.setattr("lumitray.release.RELEASE_BUILD", True)
    service = make_service(reported_brightness=20, debug_mode=True)

    with caplog.at_level(logging.INFO):
        service.run_once()

    assert "debug luminance=" not in caplog.text
```

- [ ] **Step 2: Run the service tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_app.py -q`

Expected: FAIL because `battery_skipped` is never returned, `read_calls` is zero when it should be greater, and no debug log record exists.

- [ ] **Step 3: Implement the battery gate and debug log**

In `src/lumitray/app.py`, add this import after the existing imports:

```python
from lumitray.release import debug_logging_enabled
```

In `LumiTrayService._finish`, after the existing `self.logger.info(...)` call and before `return result`, add:

```python
        if debug_logging_enabled(self.config) and result.luminance is not None:
            self.logger.info(
                "debug luminance=%.6f current_brightness=%s target_brightness=%s "
                "changed=%s acquisition_seconds=%.3f",
                result.luminance,
                result.current_brightness,
                result.target_brightness,
                result.changed,
                result.acquisition_seconds or 0.0,
            )
```

In `LumiTrayService.run_once`, after the disabled check and before `now = self.now()`, add:

```python
        if self.config.disable_on_battery and power == PowerState.BATTERY:
            return self._finish(SampleResult("battery_skipped", power.value))
```

- [ ] **Step 4: Run service tests and full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_app.py -q`

Expected: PASS.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lumitray/app.py tests/test_app.py
git commit -m "feat: skip capture on battery and add debug logs"
```

---

### Task 4: Configured Scheduler Interval

**Files:**
- Modify: `src/lumitray/scheduler.py`
- Modify: `tests/test_scheduler.py`

**Interfaces:**
- Consumes: `AppConfig.capture_interval_minutes`.
- Produces: `capture_interval_seconds(config: AppConfig) -> float`, returning `config.capture_interval_minutes * 60.0`.
- Produces: `Scheduler` uses `capture_interval_seconds(self.service.config)` for successful samples; failure backoff remains unchanged.
- Removes: `interval_for_power(state: PowerState) -> float`.

- [ ] **Step 1: Write the failing scheduler tests**

Replace the import and `test_required_intervals` function at the top of `tests/test_scheduler.py` with:

```python
from lumitray.config import AppConfig
from lumitray.scheduler import Scheduler, capture_interval_seconds, failure_backoff


@pytest.mark.parametrize(
    "minutes,seconds",
    [
        (1, 60.0),
        (2, 120.0),
        (10, 600.0),
    ],
)
def test_capture_interval_seconds_comes_from_config(minutes, seconds):
    config = AppConfig(capture_interval_minutes=minutes)

    assert capture_interval_seconds(config) == seconds
```

Replace the body of `FakeService.__init__` in `tests/test_scheduler.py` with:

```python
    def __init__(self):
        self.config = AppConfig(capture_interval_minutes=1)
        self.calls = 0
        self.called = threading.Event()
```

- [ ] **Step 2: Run the scheduler tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_scheduler.py -q`

Expected: FAIL with `ImportError: cannot import name 'capture_interval_seconds' from 'lumitray.scheduler'`.

- [ ] **Step 3: Implement the configured interval**

In `src/lumitray/scheduler.py`, add this import after the existing imports:

```python
from lumitray.config import AppConfig
```

Replace `interval_for_power` with:

```python
def capture_interval_seconds(config: AppConfig) -> float:
    return float(config.capture_interval_minutes * 60)
```

In `Scheduler.run`, replace the successful-sample interval expression:

```python
                    else interval_for_power(last_power or PowerState.UNKNOWN)
```

with:

```python
                    else capture_interval_seconds(self.service.config)
```

Do not change `failure_backoff` or the power-transition behavior that sets `next_sample = now`.

- [ ] **Step 4: Run scheduler tests and full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_scheduler.py -q`

Expected: PASS.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lumitray/scheduler.py tests/test_scheduler.py
git commit -m "feat: use configurable capture interval"
```

---

### Task 5: Shared Settings Update for Capture and Debug Fields

**Files:**
- Modify: `src/lumitray/settings.py`
- Modify: `tests/test_settings.py`

**Interfaces:**
- Consumes: `debug_mode_available() -> bool` from `lumitray.release`.
- Consumes: `AppConfig.capture_interval_minutes`, `disable_on_battery`, and `debug_mode`.
- Produces: `update_settings(store: ConfigStore, minimum: int | None = None, maximum: int | None = None, capture_interval_minutes: int | None = None, disable_on_battery: bool | None = None, debug_mode: bool | None = None) -> AppConfig`.
- Keeps: `update_brightness_limits(store, minimum=None, maximum=None) -> AppConfig` as a wrapper that delegates to `update_settings`.
- Behavior: `update_settings` raises `ValueError("Debug mode is not available in release builds")` when asked to enable debug in a release build, and forces `debug_mode=False` in release builds otherwise.

- [ ] **Step 1: Write the failing settings-service tests**

Change the settings import in `tests/test_settings.py` to:

```python
from lumitray.settings import (
    settings_process_command,
    update_brightness_limits,
    update_settings,
)
```

Append these tests to `tests/test_settings.py`:

```python
def test_update_capture_preferences_preserves_unrelated_settings(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig(bias_percent=7))

    updated = update_settings(
        store,
        capture_interval_minutes=5,
        disable_on_battery=False,
        debug_mode=True,
    )

    assert updated.capture_interval_minutes == 5
    assert updated.disable_on_battery is False
    assert updated.debug_mode is True
    assert updated.bias_percent == 7
    loaded = store.load()
    assert loaded.capture_interval_minutes == 5
    assert loaded.disable_on_battery is False
    assert loaded.debug_mode is True


def test_invalid_capture_interval_leaves_file_unchanged(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig(capture_interval_minutes=2))

    with pytest.raises(ValueError, match="1 to 10"):
        update_settings(store, capture_interval_minutes=11)

    assert store.load().capture_interval_minutes == 2


def test_release_build_rejects_enabling_debug(tmp_path, monkeypatch):
    monkeypatch.setattr("lumitray.release.RELEASE_BUILD", True)
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig(debug_mode=False))

    with pytest.raises(ValueError, match="not available in release builds"):
        update_settings(store, debug_mode=True)

    assert store.load().debug_mode is False
```

- [ ] **Step 2: Run the settings tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_settings.py -q`

Expected: FAIL with `ImportError: cannot import name 'update_settings' from 'lumitray.settings'`.

- [ ] **Step 3: Implement the shared settings update**

Replace the contents of `src/lumitray/settings.py` with:

```python
from __future__ import annotations

import sys
from dataclasses import replace

from lumitray.config import AppConfig, ConfigStore
from lumitray.release import debug_mode_available


def update_settings(
    store: ConfigStore,
    minimum: int | None = None,
    maximum: int | None = None,
    capture_interval_minutes: int | None = None,
    disable_on_battery: bool | None = None,
    debug_mode: bool | None = None,
) -> AppConfig:
    config = store.load()
    available = debug_mode_available()
    if debug_mode is True and not available:
        raise ValueError("Debug mode is not available in release builds")
    if not available:
        debug_value = False
    elif debug_mode is None:
        debug_value = config.debug_mode
    else:
        debug_value = debug_mode

    updated = replace(
        config,
        min_brightness_percent=(
            config.min_brightness_percent if minimum is None else minimum
        ),
        max_brightness_percent=(
            config.max_brightness_percent if maximum is None else maximum
        ),
        capture_interval_minutes=(
            config.capture_interval_minutes
            if capture_interval_minutes is None
            else capture_interval_minutes
        ),
        disable_on_battery=(
            config.disable_on_battery
            if disable_on_battery is None
            else disable_on_battery
        ),
        debug_mode=debug_value,
    )
    store.save(updated)
    return updated


def update_brightness_limits(
    store: ConfigStore,
    minimum: int | None = None,
    maximum: int | None = None,
) -> AppConfig:
    return update_settings(store, minimum=minimum, maximum=maximum)


def settings_process_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "settings"]
    return [sys.executable, "-m", "lumitray", "settings"]
```

- [ ] **Step 4: Run settings tests and full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_settings.py -q`

Expected: PASS.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lumitray/settings.py tests/test_settings.py
git commit -m "feat: persist capture and debug preferences"
```

---

### Task 6: CLI Settings Flags

**Files:**
- Modify: `src/lumitray/cli.py`
- Modify: `tests/test_cli_settings.py`

**Interfaces:**
- Consumes: `update_settings(...) -> AppConfig` from `lumitray.settings`.
- Produces: `lumitray settings --interval-minutes N`, `--disable-on-battery/--no-disable-on-battery`, and `--debug/--no-debug`.
- Behavior: `lumitray settings` with no flags still opens the Tk dialog. Any flag uses the CLI update path and prints the full saved settings as JSON.
- Behavior: invalid intervals and release-build debug enablement return exit code `2` with `{"status": "settings_error", ...}`.

- [ ] **Step 1: Write the failing CLI tests**

Append these tests to `tests/test_cli_settings.py`:

```python
def test_cli_settings_updates_capture_and_debug_preferences(tmp_path, monkeypatch, capsys):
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
```

- [ ] **Step 2: Run CLI settings tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_cli_settings.py -q`

Expected: FAIL because `--interval-minutes` is not a recognized argument.

- [ ] **Step 3: Implement the CLI flags and update path**

In `src/lumitray/cli.py`, change the settings import from `update_brightness_limits` to:

```python
from lumitray.settings import update_settings
```

Replace `_settings` with:

```python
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
```

In `main`, after the existing `settings.add_argument("--max", ...)` line, add:

```python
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
```

Replace the settings dispatch in `main` with:

```python
    if args.command == "settings":
        return _settings(
            args.minimum,
            args.maximum,
            args.interval_minutes,
            args.disable_on_battery,
            args.debug,
        )
```

- [ ] **Step 4: Run CLI settings tests and full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_cli_settings.py -q`

Expected: PASS.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lumitray/cli.py tests/test_cli_settings.py
git commit -m "feat: extend settings CLI"
```

---

### Task 7: Settings Dialog Controls

**Files:**
- Modify: `src/lumitray/settings_dialog.py`
- Modify: `tests/test_settings_dialog.py`

**Interfaces:**
- Consumes: `validate_capture_interval_minutes(minutes: int) -> None` from `lumitray.config`.
- Consumes: `debug_mode_available() -> bool` from `lumitray.release`.
- Consumes: `update_settings(...) -> AppConfig` from `lumitray.settings`.
- Produces: `validate_interval_value(value: float) -> int`, which rounds then validates the integer-minute interval.
- Produces: a dialog with minimum/maximum brightness sliders, a 1–10 minute interval slider showing minutes, a `Disable on battery` checkbox, and a `Debug mode` checkbox disabled in release builds.

- [ ] **Step 1: Write the failing dialog validation tests**

Change the import in `tests/test_settings_dialog.py` to:

```python
from lumitray.settings_dialog import validate_dialog_values, validate_interval_value
```

Append these tests to `tests/test_settings_dialog.py`:

```python
def test_interval_validation_accepts_bounds_and_rounds_fractional_values():
    assert validate_interval_value(1) == 1
    assert validate_interval_value(10) == 10
    assert validate_interval_value(1.6) == 2


def test_interval_validation_rejects_out_of_range_values():
    with pytest.raises(ValueError, match="1 to 10"):
        validate_interval_value(0.4)
```

- [ ] **Step 2: Run the dialog tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_settings_dialog.py -q`

Expected: FAIL with `ImportError: cannot import name 'validate_interval_value' from 'lumitray.settings_dialog'`.

- [ ] **Step 3: Implement the dialog controls**

Replace the contents of `src/lumitray/settings_dialog.py` with:

```python
from __future__ import annotations

from lumitray.config import (
    ConfigStore,
    validate_brightness_limits,
    validate_capture_interval_minutes,
)
from lumitray.release import debug_mode_available
from lumitray.settings import update_settings


def validate_dialog_values(minimum: float, maximum: float) -> tuple[int, int]:
    low, high = round(minimum), round(maximum)
    validate_brightness_limits(low, high)
    return low, high


def validate_interval_value(value: float) -> int:
    minutes = round(value)
    validate_capture_interval_minutes(minutes)
    return minutes


def run_settings_dialog(store: ConfigStore) -> bool:
    import tkinter as tk
    from tkinter import ttk

    config = store.load()
    root = tk.Tk()
    root.title("LumiTray Settings")
    root.resizable(False, False)
    saved = False

    minimum = tk.DoubleVar(value=config.min_brightness_percent)
    maximum = tk.DoubleVar(value=config.max_brightness_percent)
    interval = tk.DoubleVar(value=config.capture_interval_minutes)
    minimum_label = tk.StringVar(value=str(config.min_brightness_percent))
    maximum_label = tk.StringVar(value=str(config.max_brightness_percent))
    interval_label = tk.StringVar(value=f"{config.capture_interval_minutes} min")
    disable_on_battery = tk.BooleanVar(value=config.disable_on_battery)
    debug_mode = tk.BooleanVar(value=debug_mode_available() and config.debug_mode)
    error = tk.StringVar(value="")

    frame = ttk.Frame(root, padding=16)
    frame.grid()
    ttk.Label(frame, text="Minimum brightness").grid(row=0, column=0, sticky="w")
    ttk.Label(frame, textvariable=minimum_label, width=6).grid(
        row=0, column=1, sticky="e"
    )
    ttk.Scale(
        frame,
        from_=5,
        to=99,
        variable=minimum,
        orient="horizontal",
        length=260,
        command=lambda _value: minimum_label.set(f"{minimum.get():.0f}"),
    ).grid(row=1, column=0, columnspan=2, sticky="ew")
    ttk.Label(frame, text="Maximum brightness").grid(row=2, column=0, sticky="w")
    ttk.Label(frame, textvariable=maximum_label, width=6).grid(
        row=2, column=1, sticky="e"
    )
    ttk.Scale(
        frame,
        from_=6,
        to=100,
        variable=maximum,
        orient="horizontal",
        length=260,
        command=lambda _value: maximum_label.set(f"{maximum.get():.0f}"),
    ).grid(row=3, column=0, columnspan=2, sticky="ew")
    ttk.Label(frame, text="Capture interval").grid(row=4, column=0, sticky="w")
    ttk.Label(frame, textvariable=interval_label, width=6).grid(
        row=4, column=1, sticky="e"
    )
    ttk.Scale(
        frame,
        from_=1,
        to=10,
        variable=interval,
        orient="horizontal",
        length=260,
        command=lambda _value: interval_label.set(f"{interval.get():.0f} min"),
    ).grid(row=5, column=0, columnspan=2, sticky="ew")
    ttk.Checkbutton(
        frame,
        text="Disable on battery",
        variable=disable_on_battery,
    ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 0))
    debug_check = ttk.Checkbutton(
        frame,
        text="Debug mode (write luminance details to log)",
        variable=debug_mode,
    )
    debug_check.grid(row=7, column=0, columnspan=2, sticky="w")
    if not debug_mode_available():
        debug_check.state(["disabled"])
    ttk.Label(frame, textvariable=error, foreground="red").grid(
        row=8, column=0, columnspan=2, sticky="w"
    )

    def save() -> None:
        nonlocal saved
        try:
            low, high = validate_dialog_values(minimum.get(), maximum.get())
            interval_minutes = validate_interval_value(interval.get())
            update_settings(
                store,
                minimum=low,
                maximum=high,
                capture_interval_minutes=interval_minutes,
                disable_on_battery=disable_on_battery.get(),
                debug_mode=debug_mode.get() if debug_mode_available() else False,
            )
        except (OSError, ValueError) as exc:
            error.set(str(exc))
            return
        saved = True
        root.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=9, column=0, columnspan=2, sticky="e", pady=(12, 0))
    ttk.Button(buttons, text="Cancel", command=root.destroy).pack(
        side="right", padx=(8, 0)
    )
    ttk.Button(buttons, text="Save", command=save).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
    return saved
```

- [ ] **Step 4: Run dialog tests and full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_settings_dialog.py -q`

Expected: PASS.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lumitray/settings_dialog.py tests/test_settings_dialog.py
git commit -m "feat: add capture and debug settings controls"
```

---

### Task 8: Bake the Release Flag in the Workflow

**Files:**
- Modify: `.github/workflows/release.yml`
- Modify: `tests/test_packaging.py`

**Interfaces:**
- Consumes: `src/lumitray/release.py` with the literal source line `RELEASE_BUILD = False`.
- Produces: the workflow rewrites that line to `RELEASE_BUILD = True` in both artifact-producing jobs before building artifacts.
- Produces: `standalone` PyInstaller executables that contain the release gate.

- [ ] **Step 1: Write the failing workflow test**

Append this test to `tests/test_packaging.py`:

```python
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
```

- [ ] **Step 2: Run the packaging tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py -q`

Expected: FAIL because the workflow contains no bake step.

- [ ] **Step 3: Add the bake steps to the workflow**

In the `python-package` job, immediately after the `python -m pip install --upgrade pip build` step and before `python -m build`, add:

```yaml
      - name: Enable release-only restrictions
        shell: bash
        run: sed -i 's/^RELEASE_BUILD = False$/RELEASE_BUILD = True/' src/lumitray/release.py
```

In the `standalone` job, immediately after the Windows pytest step and before the first `python -m PyInstaller` step, add:

```yaml
      - name: Enable release-only restrictions
        shell: bash
        run: sed -i 's/^RELEASE_BUILD = False$/RELEASE_BUILD = True/' src/lumitray/release.py
```

Do not move the bake step before the pytest steps; tests must still exercise the source configuration with `RELEASE_BUILD = False`.

- [ ] **Step 4: Run packaging tests and verify the YAML**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py -q`

Expected: PASS.

Run: `.venv\Scripts\python.exe -c "import pathlib; pathlib.Path('.github/workflows/release.yml').read_text(encoding='utf-8')"`

Expected: exit code `0` with no output.

- [ ] **Step 5: Commit**

```bash
git add .github/workflows/release.yml tests/test_packaging.py
git commit -m "ci: bake release flag into release artifacts"
```

---

### Task 9: Documentation

**Files:**
- Modify: `README.md`

**Interfaces:**
- Documents: the 2-minute default and 1–10 minute interval, default-on battery gate, debug mode, and release-only debug disabling.

- [ ] **Step 1: Update the README introduction and privacy bullets**

Replace the first paragraph's sampling sentence:

```markdown
It samples every **30 seconds on AC power** and every **5 minutes on battery or unknown power**.
```

with:

```markdown
It samples every **2 minutes by default**, with a configurable **1–10 minute** interval. On battery it pauses capture by default and resumes automatically when AC power returns.
```

Add these bullets to the **Privacy and accuracy** section after the first bullet:

```markdown
- On battery, capture and brightness changes are skipped by default; the camera stays closed.
- Debug mode writes only numeric luminance, acquisition time, and brightness values to the rotating log; it never saves frames.
```

- [ ] **Step 2: Replace the Settings section**

Replace the entire `## Settings` section with:

````markdown
## Settings

Right-click the tray icon and choose **Settings…**, or run:

```bash
lumitray settings
lumitray settings --min 70 --max 100
lumitray settings --interval-minutes 2
lumitray settings --no-disable-on-battery
lumitray settings --debug
```

Defaults are **70–100%** brightness, a **2-minute** capture interval, **Disable on battery** enabled, and **Debug mode** disabled. Brightness limits must be integers satisfying `5 <= minimum < maximum <= 100`. Capture intervals must be integers from `1` to `10` minutes. Invalid updates leave the existing configuration untouched. Saving from the tray applies the settings immediately when automatic adjustment is active; paused and disabled states are preserved. Camera frames are never saved.

Debug mode writes numeric luminance, acquisition time, and current/target brightness details to the rotating log file. It does not enable photo saving. Release builds disable debug logging unconditionally, even if a configuration file contains `"debug_mode": true`.
````

- [ ] **Step 3: Update the configuration and logs note**

Replace the sentence in `## Configuration and logs`:

```markdown
Configuration is JSON. Logs contain numeric status and error information, never images.
```

with:

```markdown
Configuration is JSON. Logs contain numeric status and error information plus detailed debug lines only when debug mode is enabled, never images.
```

- [ ] **Step 4: Review the rendered README**

Run: `Select-String -Path README.md -Pattern "2 minutes by default|interval-minutes|Disable on battery|Release builds disable"`

Expected: four matching lines covering the new behavior.

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs: document capture and debug settings"
```

---

### Task 10: Full Verification, Local Build, and Device Check

**Files:**
- No source edits expected.
- Uses: `.venv\Scripts\python.exe`, `dist\lumitray.exe`, `dist\lumitray-tray.exe`.

**Interfaces:**
- Consumes: all previous tasks.
- Produces: evidence that the full suite passes, the application compiles, the new launcher installs, and the settings/log behavior works on this Windows device.

- [ ] **Step 1: Run the full test suite**

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS, for example `86 passed` plus the new tests.

- [ ] **Step 2: Compile the application sources**

Run: `.venv\Scripts\python.exe -m compileall -q src`

Expected: exit code `0` and no output.

- [ ] **Step 3: Build local standalone artifacts**

Run: `.venv\Scripts\python.exe -m pip install pyinstaller`

Then:

```powershell
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --console --name lumitray --paths src packaging/console_entry.py
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name lumitray-tray --paths src packaging/tray_entry.py
```

Expected: `dist\lumitray.exe` and `dist\lumitray-tray.exe` exist. Local builds intentionally keep `RELEASE_BUILD = False`.

- [ ] **Step 4: Remove the existing launcher without deleting configuration**

Run: `.venv\Scripts\python.exe -m lumitray uninstall`

Expected JSON includes:

```json
{
  "configuration_preserved": true,
  "status": "ok"
}
```

- [ ] **Step 5: Install and launch the newly built version**

Run: `.\dist\lumitray.exe install`

Expected JSON includes `"status": "ok"` and a launcher path under the user's Start Menu.

Run: `Start-Process .\dist\lumitray-tray.exe`

Then run: `Get-Process lumitray-tray`

Expected: one running process with the newly built executable.

- [ ] **Step 6: Verify settings persistence and CLI validation**

Run:

```powershell
.\dist\lumitray.exe settings --interval-minutes 1 --disable-on-battery --no-debug
.\dist\lumitray.exe settings --interval-minutes 11
```

Expected: the first command returns status `ok` with `"capture_interval_minutes": 1`, `"disable_on_battery": true`, and `"debug_mode": false`. The second command returns exit code `2` and `"status": "settings_error"`.

Print the config path and confirm the saved JSON:

```powershell
$config = .venv\Scripts\python.exe -c "from lumitray.cli import default_config_store; print(default_config_store().path)"
Get-Content $config
```

Expected: the printed `config.json` contains `"capture_interval_minutes": 1`, `"disable_on_battery": true`, and `"debug_mode": false`.

- [ ] **Step 7: Verify source-build debug logging**

Run:

```powershell
.venv\Scripts\python.exe -m lumitray settings --debug
.venv\Scripts\python.exe -m lumitray once
```

Print the log path:

```powershell
.venv\Scripts\python.exe -c "from platformdirs import user_log_path; print(user_log_path('LumiTray', 'LumiTray') / 'lumitray.log')"
```

Open that file and confirm a line beginning with `debug luminance=` contains `current_brightness=` and `target_brightness=`. This verifies debug details use the existing rotating log file and that no image file is created.

- [ ] **Step 8: Verify battery skip and AC resume**

With the tray process running and `Disable on battery` enabled, unplug the charger and wait up to 45 seconds for the 30-second power poll plus the immediate transition sample. Confirm the log contains:

```text
status=battery_skipped power=battery
```

Confirm the webcam indicator does not turn on during this period. Reconnect AC power and wait up to 45 seconds. Confirm the log then contains a normal sample such as:

```text
status=adjusted power=ac
```

or

```text
status=unchanged power=ac
```

If the device has no battery or the tooling cannot toggle power, record the limitation and rely on the automated battery gate test instead.

- [ ] **Step 9: Confirm the workflow bakes the flag**

Run: `Select-String -Path .github/workflows/release.yml -Pattern "RELEASE_BUILD = True"`

Expected: two matching lines, one in each artifact-producing job. Confirm `tests/test_packaging.py::test_release_workflow_bakes_release_flag_for_artifacts` passed in Step 1.

- [ ] **Step 10: Commit any verification-only fixes**

No commit is expected if all steps pass. If verification reveals a defect, add or update the failing test first, implement the fix, rerun the full suite and this task, then commit with a message describing the fix. Do not commit `dist`, logs, or verification output.

---

## Self-Review Checklist

- Spec coverage: Task 1 adds the single interval/default/battery/debug fields; Task 2 adds the source/build gate; Task 3 adds the battery gate and debug output; Task 4 replaces the hard-coded scheduler intervals; Task 5 centralizes persistence; Tasks 6–7 expose the controls in CLI and dialog; Task 8 bakes the release flag; Tasks 9–10 document and verify.
- Privacy coverage: no task changes camera resolution or adds file writes; the battery gate returns before camera/brightness access; debug mode emits numeric log records only.
- Type consistency: the interval helper is named `capture_interval_seconds`; the validator is `validate_capture_interval_minutes`; the dialog helper is `validate_interval_value`; the settings entry point is `update_settings`; the release predicates are `debug_mode_available` and `debug_logging_enabled`.
- Command consistency: every test step uses `.venv\Scripts\python.exe -m pytest`; production commands use `python -m lumitray` or the built executables exactly as documented.