# Adaptive Camera Error Recovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Classify camera failures, surface them in the tray with a context-sensitive recovery action, and let users request bounded immediate retries without introducing concurrent captures.

**Architecture:** Add a pure `camera_recovery` module for classification and quick-fix selection, and a thin `camera_actions` module for Windows settings/Device Manager launches plus optional device rescan. The service classifies and stores the last camera error, the scheduler forwards each `SampleResult` to the tray and accepts coalesced immediate-sample requests, and the tray renders the tooltip, detail row, notification, Retry now, and Quick fix controls.

**Tech Stack:** Python 3.11+, existing dependencies (`pystray`, `Pillow`, `psutil`, `opencv-python-headless`, `winsdk` on supported Windows Python), `pytest`, PyInstaller.

## Global Constraints

- Classification and recovery decisions must be independently testable outside the UI.
- Integrate with the existing backend, service, scheduler, and tray abstractions; add no new runtime dependencies.
- Never kill other processes, install drivers, silently alter privacy settings, require administrator rights, save photos, or weaken the battery gate.
- Device rescanning is optional and must fail gracefully when unsupported or access is denied.
- Preserve the original technical error for logs and detailed display; use stable categories as the primary user message.
- Use the existing tray notification facility once when entering a new error episode, not on every retry.
- A successful capture clears the error state and restores normal status.
- Manual Quick fix and Retry now must request an immediate scheduler sample without rapid retry loops or concurrent captures.
- Automatic recovery remains bounded by the existing failure backoff.
- Run every command from `E:\Opencode\lumitray`.

---

### Task 1: Camera Error Classification and Quick-Fix Selection

**Files:**
- Create: `src/lumitray/camera_recovery.py`
- Test: `tests/test_camera_recovery.py`

**Interfaces:**
- Consumes: `lumitray.camera.CameraUnavailableError`, `lumitray.estimator.InvalidFrameError`, and any other `BaseException`.
- Produces:
  - `CameraErrorCategory` string enum with `MISSING`, `BUSY`, `PRIVACY`, `DARK`, `INVALID_FRAME`, `DRIVER`, `UNKNOWN`.
  - `RecoveryAction` string enum with `RETRY`, `RESET_RETRY`, `OPEN_PRIVACY`, `OPEN_DEVICE_MANAGER`, `OPEN_TROUBLESHOOTING`.
  - `CameraErrorInfo(category, technical_message, user_message, tooltip)` frozen dataclass.
  - `QuickFix(label, action)` frozen dataclass.
  - `classify_camera_error(error: BaseException) -> CameraErrorInfo`.
  - `quick_fix_for(category: CameraErrorCategory, *, retried: bool = False) -> QuickFix`.

- [ ] **Step 1: Write the failing classification and quick-fix tests**

Create `tests/test_camera_recovery.py` with exactly:

```python
import pytest

from lumitray.camera import CameraUnavailableError
from lumitray.camera_recovery import (
    CameraErrorCategory,
    RecoveryAction,
    classify_camera_error,
    quick_fix_for,
)
from lumitray.estimator import InvalidFrameError


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (
            CameraUnavailableError("Camera 0 is not available"),
            CameraErrorCategory.MISSING,
        ),
        (
            CameraUnavailableError(
                "Unable to open camera 0; check privacy settings"
            ),
            CameraErrorCategory.MISSING,
        ),
        (
            CameraUnavailableError("The camera is in use by another application"),
            CameraErrorCategory.BUSY,
        ),
        (
            CameraUnavailableError("Access is denied by privacy settings"),
            CameraErrorCategory.PRIVACY,
        ),
        (
            InvalidFrameError("Camera frame is too dark; the lens may be covered"),
            CameraErrorCategory.DARK,
        ),
        (
            InvalidFrameError("Camera returned an empty frame"),
            CameraErrorCategory.INVALID_FRAME,
        ),
        (
            CameraUnavailableError("Native Windows camera capture failed: driver error"),
            CameraErrorCategory.DRIVER,
        ),
        (
            CameraUnavailableError("Something unexpected happened"),
            CameraErrorCategory.UNKNOWN,
        ),
    ],
)
def test_classifies_camera_errors(error, category):
    info = classify_camera_error(error)

    assert info.category is category
    assert info.technical_message == str(error)
    assert info.user_message
    assert info.tooltip


@pytest.mark.parametrize(
    ("category", "retried", "label", "action"),
    [
        (
            CameraErrorCategory.MISSING,
            False,
            "Reset camera and retry",
            RecoveryAction.RESET_RETRY,
        ),
        (
            CameraErrorCategory.MISSING,
            True,
            "Open Device Manager",
            RecoveryAction.OPEN_DEVICE_MANAGER,
        ),
        (
            CameraErrorCategory.BUSY,
            False,
            "Release camera and retry",
            RecoveryAction.RESET_RETRY,
        ),
        (
            CameraErrorCategory.PRIVACY,
            False,
            "Open camera privacy settings",
            RecoveryAction.OPEN_PRIVACY,
        ),
        (
            CameraErrorCategory.DARK,
            False,
            "Check lens and retry",
            RecoveryAction.RETRY,
        ),
        (
            CameraErrorCategory.INVALID_FRAME,
            False,
            "Recreate camera session and retry",
            RecoveryAction.RESET_RETRY,
        ),
        (
            CameraErrorCategory.DRIVER,
            False,
            "Restart camera session and retry",
            RecoveryAction.RESET_RETRY,
        ),
        (
            CameraErrorCategory.DRIVER,
            True,
            "Open camera troubleshooting",
            RecoveryAction.OPEN_TROUBLESHOOTING,
        ),
        (
            CameraErrorCategory.UNKNOWN,
            False,
            "Reset camera and retry",
            RecoveryAction.RESET_RETRY,
        ),
    ],
)
def test_quick_fix_selection(category, retried, label, action):
    fix = quick_fix_for(category, retried=retried)

    assert fix.label == label
    assert fix.action is action
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_camera_recovery.py -q
```

Expected: collection fails with `ModuleNotFoundError: No module named 'lumitray.camera_recovery'` and exit code 2.

- [ ] **Step 3: Implement the pure classification module**

Create `src/lumitray/camera_recovery.py` with exactly:

```python
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class CameraErrorCategory(str, Enum):
    MISSING = "missing"
    BUSY = "busy"
    PRIVACY = "privacy"
    DARK = "dark"
    INVALID_FRAME = "invalid_frame"
    DRIVER = "driver"
    UNKNOWN = "unknown"


class RecoveryAction(str, Enum):
    RETRY = "retry"
    RESET_RETRY = "reset_retry"
    OPEN_PRIVACY = "open_privacy"
    OPEN_DEVICE_MANAGER = "open_device_manager"
    OPEN_TROUBLESHOOTING = "open_troubleshooting"


@dataclass(frozen=True)
class CameraErrorInfo:
    category: CameraErrorCategory
    technical_message: str
    user_message: str
    tooltip: str


@dataclass(frozen=True)
class QuickFix:
    label: str
    action: RecoveryAction


_CATEGORY_COPY = {
    CameraErrorCategory.MISSING: (
        "Camera not found or disconnected. Reconnect it, then retry.",
        "Camera not found",
    ),
    CameraErrorCategory.BUSY: (
        "Camera is in use by another application. Close apps using it, then retry.",
        "Camera in use",
    ),
    CameraErrorCategory.PRIVACY: (
        "Camera access is blocked. Allow camera access in Windows settings, then retry.",
        "Camera access blocked",
    ),
    CameraErrorCategory.DARK: (
        "The camera view is dark or covered. Check the lens and lighting, then retry.",
        "Camera view is dark",
    ),
    CameraErrorCategory.INVALID_FRAME: (
        "The camera returned an unusable frame. Retry to recreate the session.",
        "Camera frame invalid",
    ),
    CameraErrorCategory.DRIVER: (
        "The camera driver failed. Retry, or open Windows camera troubleshooting if it persists.",
        "Camera driver failed",
    ),
    CameraErrorCategory.UNKNOWN: (
        "The camera failed unexpectedly. Retry to reset the capture session.",
        "Camera error",
    ),
}

_HINTS = (
    (
        CameraErrorCategory.PRIVACY,
        (
            "access is denied",
            "0x80070005",
            "permission",
            "unauthorized",
            "disabled by policy",
            "not permitted",
        ),
    ),
    (
        CameraErrorCategory.BUSY,
        ("in use", "busy", "0x800700aa", "0x80070102", "being used"),
    ),
    (
        CameraErrorCategory.MISSING,
        (
            "not available",
            "not found",
            "no camera",
            "unable to open camera",
            "disconnected",
            "0x80070490",
            "device not found",
            "cannot find",
        ),
    ),
    (CameraErrorCategory.DARK, ("too dark", "covered", "lens")),
    (
        CameraErrorCategory.INVALID_FRAME,
        (
            "empty frame",
            "decode",
            "invalid",
            "no usable pixels",
            "too bright",
            "unsupported frame",
            "non-numeric",
        ),
    ),
    (
        CameraErrorCategory.DRIVER,
        (
            "driver",
            "native",
            "hresult",
            "media foundation",
            "capture failed",
            "capture session",
            "0x8007",
        ),
    ),
)


def classify_camera_error(error: BaseException) -> CameraErrorInfo:
    technical_message = str(error)
    lowered = technical_message.lower()
    category = CameraErrorCategory.UNKNOWN
    for candidate, hints in _HINTS:
        if any(hint in lowered for hint in hints):
            category = candidate
            break
    user_message, tooltip = _CATEGORY_COPY[category]
    return CameraErrorInfo(
        category=category,
        technical_message=technical_message,
        user_message=user_message,
        tooltip=tooltip,
    )


def quick_fix_for(
    category: CameraErrorCategory, *, retried: bool = False
) -> QuickFix:
    if retried and category is CameraErrorCategory.MISSING:
        return QuickFix("Open Device Manager", RecoveryAction.OPEN_DEVICE_MANAGER)
    if retried and category is CameraErrorCategory.DRIVER:
        return QuickFix(
            "Open camera troubleshooting", RecoveryAction.OPEN_TROUBLESHOOTING
        )
    fixes = {
        CameraErrorCategory.MISSING: QuickFix(
            "Reset camera and retry", RecoveryAction.RESET_RETRY
        ),
        CameraErrorCategory.BUSY: QuickFix(
            "Release camera and retry", RecoveryAction.RESET_RETRY
        ),
        CameraErrorCategory.PRIVACY: QuickFix(
            "Open camera privacy settings", RecoveryAction.OPEN_PRIVACY
        ),
        CameraErrorCategory.DARK: QuickFix(
            "Check lens and retry", RecoveryAction.RETRY
        ),
        CameraErrorCategory.INVALID_FRAME: QuickFix(
            "Recreate camera session and retry", RecoveryAction.RESET_RETRY
        ),
        CameraErrorCategory.DRIVER: QuickFix(
            "Restart camera session and retry", RecoveryAction.RESET_RETRY
        ),
        CameraErrorCategory.UNKNOWN: QuickFix(
            "Reset camera and retry", RecoveryAction.RESET_RETRY
        ),
    }
    return fixes[category]
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_camera_recovery.py -q
```

Expected: `17 passed` and exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add src/lumitray/camera_recovery.py tests/test_camera_recovery.py
git commit -m "feat: classify camera errors"
```

---

### Task 2: Windows Recovery Actions and Optional Device Rescan

**Files:**
- Create: `src/lumitray/camera_actions.py`
- Test: `tests/test_camera_actions.py`

**Interfaces:**
- Consumes: Windows `os.startfile` and `pnputil /scan-devices`.
- Produces:
  - `PRIVACY_SETTINGS_URI = "ms-settings:privacy-webcam"`.
  - `DEVICE_MANAGER_URI = "devmgmt.msc"`.
  - `TROUBLESHOOTING_URI = "ms-settings:troubleshoot"`.
  - `open_windows_uri(uri, *, platform=None, startfile=None) -> bool`.
  - `rescan_camera_devices(*, platform=None, runner=None, timeout=5.0) -> bool`.
  - `CameraActions` with `open_privacy_settings()`, `open_device_manager()`, `open_troubleshooting()`, and `rescan_devices()`, each returning `bool`.

- [ ] **Step 1: Write the failing action tests**

Create `tests/test_camera_actions.py` with exactly:

```python
from types import SimpleNamespace

import pytest

from lumitray import camera_actions
from lumitray.camera_actions import (
    DEVICE_MANAGER_URI,
    PRIVACY_SETTINGS_URI,
    TROUBLESHOOTING_URI,
    open_windows_uri,
    rescan_camera_devices,
)


def test_recovery_uris_are_stable():
    assert PRIVACY_SETTINGS_URI == "ms-settings:privacy-webcam"
    assert DEVICE_MANAGER_URI == "devmgmt.msc"
    assert TROUBLESHOOTING_URI == "ms-settings:troubleshoot"


def test_open_windows_uri_uses_startfile_on_windows():
    opened = []

    assert open_windows_uri(
        PRIVACY_SETTINGS_URI, platform="win32", startfile=opened.append
    )
    assert opened == [PRIVACY_SETTINGS_URI]


def test_open_windows_uri_is_noop_outside_windows():
    def fail(_uri):
        raise AssertionError("must not open a Windows URI on another platform")

    assert (
        open_windows_uri(
            PRIVACY_SETTINGS_URI, platform="linux", startfile=fail
        )
        is False
    )


def test_open_windows_uri_reports_startfile_failure():
    def fail(_uri):
        raise OSError("no handler")

    assert (
        open_windows_uri(
            PRIVACY_SETTINGS_URI, platform="win32", startfile=fail
        )
        is False
    )


def test_camera_actions_open_stable_windows_uris(monkeypatch):
    opened = []
    monkeypatch.setattr(
        camera_actions, "open_windows_uri", lambda uri: opened.append(uri) or True
    )
    actions = camera_actions.CameraActions()

    assert actions.open_privacy_settings() is True
    assert actions.open_device_manager() is True
    assert actions.open_troubleshooting() is True
    assert opened == [
        PRIVACY_SETTINGS_URI,
        DEVICE_MANAGER_URI,
        TROUBLESHOOTING_URI,
    ]


def test_camera_actions_rescan_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(
        camera_actions,
        "rescan_camera_devices",
        lambda: calls.append("rescan") or True,
    )

    assert camera_actions.CameraActions().rescan_devices() is True
    assert calls == ["rescan"]


def test_rescan_camera_devices_runs_pnputil():
    calls = []

    def runner(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    assert rescan_camera_devices(platform="win32", runner=runner) is True
    assert calls[0][0] == ["pnputil", "/scan-devices"]
    assert calls[0][1]["timeout"] == 5.0
    assert calls[0][1]["check"] is False


def test_rescan_camera_devices_is_windows_only():
    def fail(*_args, **_kwargs):
        raise AssertionError("must not run pnputil outside Windows")

    assert rescan_camera_devices(platform="linux", runner=fail) is False


@pytest.mark.parametrize(
    "error",
    [
        OSError("access is denied"),
        __import__("subprocess").TimeoutExpired("pnputil", 5.0),
    ],
)
def test_rescan_camera_devices_handles_errors(error):
    def runner(*_args, **_kwargs):
        raise error

    assert rescan_camera_devices(platform="win32", runner=runner) is False


def test_rescan_camera_devices_handles_nonzero_exit():
    def runner(*_args, **_kwargs):
        return SimpleNamespace(returncode=5)

    assert rescan_camera_devices(platform="win32", runner=runner) is False
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_camera_actions.py -q
```

Expected: collection fails with `ModuleNotFoundError: No module named 'lumitray.camera_actions'` and exit code 2.

- [ ] **Step 3: Implement the Windows action helpers**

Create `src/lumitray/camera_actions.py` with exactly:

```python
from __future__ import annotations

import os
import subprocess
import sys

PRIVACY_SETTINGS_URI = "ms-settings:privacy-webcam"
DEVICE_MANAGER_URI = "devmgmt.msc"
TROUBLESHOOTING_URI = "ms-settings:troubleshoot"


def open_windows_uri(uri: str, *, platform=None, startfile=None) -> bool:
    if (platform or sys.platform) != "win32":
        return False
    opener = startfile or getattr(os, "startfile", None)
    if opener is None:
        return False
    try:
        opener(uri)
    except OSError:
        return False
    return True


def rescan_camera_devices(
    *, platform=None, runner=None, timeout: float = 5.0
) -> bool:
    if (platform or sys.platform) != "win32":
        return False
    run = runner or subprocess.run
    kwargs = {
        "capture_output": True,
        "text": True,
        "timeout": timeout,
        "check": False,
    }
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        result = run(["pnputil", "/scan-devices"], **kwargs)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


class CameraActions:
    def open_privacy_settings(self) -> bool:
        return open_windows_uri(PRIVACY_SETTINGS_URI)

    def open_device_manager(self) -> bool:
        return open_windows_uri(DEVICE_MANAGER_URI)

    def open_troubleshooting(self) -> bool:
        return open_windows_uri(TROUBLESHOOTING_URI)

    def rescan_devices(self) -> bool:
        return rescan_camera_devices()
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_camera_actions.py -q
```

Expected: `11 passed` and exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add src/lumitray/camera_actions.py tests/test_camera_actions.py
git commit -m "feat: add camera recovery actions"
```

---

### Task 3: Propagate Classified Camera Errors Through the Service

**Files:**
- Modify: `src/lumitray/models.py:23-33`
- Modify: `src/lumitray/app.py:6-12`, `src/lumitray/app.py:33-34`, `src/lumitray/app.py:48-70`, `src/lumitray/app.py:107-116`, `src/lumitray/app.py:201-208`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `classify_camera_error` and `CameraErrorInfo` from Task 1.
- Produces:
  - `SampleResult.error_category: str | None`, defaulting to `None`.
  - `LumiTrayService.camera_error_info() -> CameraErrorInfo | None`.
  - `LumiTrayService.error_detail_text() -> str | None`.
  - `LumiTrayService.status_text()` returns `Camera Error: <tooltip> · <power>` while a camera error is active.
  - The service clears `last_camera_error` after `adjusted` or `unchanged` results.

- [ ] **Step 1: Write the failing service tests**

In `tests/test_app.py`, add this import after the existing `from lumitray.camera import CameraUnavailableError` line:

```python
from lumitray.camera_recovery import CameraErrorCategory
```

Append these tests at the end of `tests/test_app.py`:

```python
def test_camera_error_exposes_category_and_technical_message():
    service = make_service(
        camera_error=CameraUnavailableError("0x800700AA: camera is busy")
    )

    result = service.run_once()
    info = service.camera_error_info()

    assert result.status == "camera_error"
    assert result.error_category == "busy"
    assert info is not None
    assert info.category is CameraErrorCategory.BUSY
    assert info.technical_message == "0x800700AA: camera is busy"
    assert service.status_text() == "Camera Error: Camera in use · ac"
    assert info.technical_message in service.error_detail_text()


def test_successful_capture_clears_camera_error_state():
    service = make_service(
        camera_error=CameraUnavailableError("Camera 0 is not available")
    )
    assert service.run_once().status == "camera_error"
    assert service.camera_error_info() is not None

    service.sampler.error = None
    result = service.run_once()

    assert result.status == "adjusted"
    assert result.error_category is None
    assert service.camera_error_info() is None
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_app.py -q
```

Expected: fail with `TypeError: SampleResult.__init__() got an unexpected keyword argument 'error_category'` because `SampleResult` does not have the new field yet.

- [ ] **Step 3: Add the error category field and service state**

Replace the `SampleResult` class in `src/lumitray/models.py` with exactly:

```python
@dataclass(frozen=True)
class SampleResult:
    status: str
    power: str
    luminance: float | None = None
    current_brightness: int | None = None
    target_brightness: int | None = None
    changed: bool = False
    acquisition_seconds: float | None = None
    message: str | None = None
    error_category: str | None = None
```

In `src/lumitray/app.py`, add this import after `from lumitray.camera import CameraUnavailableError`:

```python
from lumitray.camera_recovery import CameraErrorInfo, classify_camera_error
```

In `LumiTrayService.__init__`, add this line immediately after `self.failures = 0`:

```python
        self.last_camera_error: CameraErrorInfo | None = None
```

Replace the complete `_finish` method with exactly:

```python
    def _finish(
        self,
        result: SampleResult,
        failed: bool = False,
        camera_error: CameraErrorInfo | None = None,
    ) -> SampleResult:
        self.failures = self.failures + 1 if failed else 0
        self.last_result = result
        if camera_error is not None:
            self.last_camera_error = camera_error
        elif result.status in {"adjusted", "unchanged"}:
            self.last_camera_error = None
        self.logger.info(
            "status=%s power=%s luminance=%s current=%s target=%s changed=%s message=%s",
            result.status,
            result.power,
            result.luminance,
            result.current_brightness,
            result.target_brightness,
            result.changed,
            result.message,
        )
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
        return result
```

Replace the camera exception block in `run_once` with exactly:

```python
        except (CameraUnavailableError, InvalidFrameError, OSError) as error:
            info = classify_camera_error(error)
            return self._finish(
                SampleResult(
                    "camera_error",
                    power.value,
                    current_brightness=current,
                    message=info.technical_message,
                    error_category=info.category.value,
                ),
                failed=True,
                camera_error=info,
            )
```

Replace `status_text` with exactly these methods, keeping them immediately before `status_text`:

```python
    def camera_error_info(self) -> CameraErrorInfo | None:
        return self.last_camera_error

    def error_detail_text(self) -> str | None:
        if self.last_camera_error is None:
            return None
        return (
            f"{self.last_camera_error.user_message} "
            f"{self.last_camera_error.technical_message}"
        )

    def status_text(self) -> str:
        result = self.last_result
        if self.last_camera_error is not None:
            text = f"Camera Error: {self.last_camera_error.tooltip} · {result.power}"
        else:
            text = f"{result.status.replace('_', ' ').title()} · {result.power}"
        if self.pause_until > self.now():
            remaining = max(0, round((self.pause_until - self.now()) / 60))
            text += f" · resumes in {remaining} min"
        return text
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_app.py -q
```

Expected: all tests pass and exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add src/lumitray/models.py src/lumitray/app.py tests/test_app.py
git commit -m "feat: expose camera error details"
```

---

### Task 4: Add Camera Reset Hooks

**Files:**
- Modify: `src/lumitray/camera.py:16-18`
- Modify: `src/lumitray/backends/windows_camera.py:14-18`
- Modify: `src/lumitray/app.py` (insert `reset_camera` before `pause`)
- Test: `tests/test_camera.py`, `tests/test_windows_camera.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: existing sampler classes and `LumiTrayService`.
- Produces:
  - `CameraSampler.reset() -> None`.
  - `WinRtCameraSampler.reset() -> None`.
  - `LumiTrayService.reset_camera() -> None`, which calls `sampler.reset()` when available and swallows backend reset failures after logging them.

- [ ] **Step 1: Write the failing reset tests**

Append to `tests/test_camera.py`:

```python
def test_camera_reset_is_safe():
    assert CameraSampler(0).reset() is None
```

Append to `tests/test_windows_camera.py`:

```python
def test_native_camera_reset_is_safe():
    assert WinRtCameraSampler(0).reset() is None
```

Append to `tests/test_app.py`:

```python
def test_reset_camera_invokes_sampler_reset():
    service = make_service()
    calls = []
    service.sampler.reset = lambda: calls.append("reset")

    service.reset_camera()

    assert calls == ["reset"]


def test_reset_camera_swallows_backend_failure():
    service = make_service()

    def fail():
        raise RuntimeError("reset failed")

    service.sampler.reset = fail

    service.reset_camera()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_camera.py tests/test_windows_camera.py tests/test_app.py -q
```

Expected: fail with `AttributeError: 'CameraSampler' object has no attribute 'reset'` and `AttributeError: 'LumiTrayService' object has no attribute 'reset_camera'`.

- [ ] **Step 3: Implement the reset hooks**

In `src/lumitray/camera.py`, add this method immediately after `__init__`:

```python
    def reset(self) -> None:
        """Release persistent capture state; each sample opens a fresh capture."""
        return None
```

In `src/lumitray/backends/windows_camera.py`, add this method immediately after `__init__`:

```python
    def reset(self) -> None:
        """Release persistent capture state; each sample creates a new MediaCapture."""
        return None
```

In `src/lumitray/app.py`, insert this method immediately before `def pause`:

```python
    def reset_camera(self) -> None:
        reset = getattr(self.sampler, "reset", None)
        if not callable(reset):
            return
        try:
            reset()
        except Exception:
            self.logger.warning("Camera reset failed", exc_info=True)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_camera.py tests/test_windows_camera.py tests/test_app.py -q
```

Expected: all tests pass and exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add src/lumitray/camera.py src/lumitray/backends/windows_camera.py src/lumitray/app.py tests/test_camera.py tests/test_windows_camera.py tests/test_app.py
git commit -m "feat: reset camera backend"
```

---

### Task 5: Forward Results and Accept Immediate Scheduler Samples

**Files:**
- Modify: `src/lumitray/scheduler.py:20-80`
- Test: `tests/test_scheduler.py`

**Interfaces:**
- Consumes: `Scheduler.service.run_once() -> SampleResult`.
- Produces:
  - `Scheduler(service, power_monitor, power_poll_seconds=30.0, clock=time.monotonic, on_result=None)` where `on_result: Callable[[SampleResult], None] | None` is invoked after every `run_once`.
  - `Scheduler.request_sample(before_sample: Callable[[], None] | None = None) -> None`.
  - `request_sample` wakes the scheduler thread, runs `before_sample` immediately before the next capture on that same thread, and coalesces repeated requests while a capture is running.

- [ ] **Step 1: Write the failing scheduler tests**

Add `import time` after `import threading` at the top of `tests/test_scheduler.py`, then append exactly:

```python
class RecordingService(FakeService):
    def __init__(self):
        super().__init__()
        self.order = []

    def run_once(self):
        self.order.append((threading.current_thread().name, "sample"))
        return super().run_once()


class BlockingService(FakeService):
    def __init__(self):
        super().__init__()
        self.started = threading.Event()
        self.release = threading.Event()

    def run_once(self):
        self.calls += 1
        self.started.set()
        self.release.wait(2.0)
        self.called.set()
        return SampleResult(status="unchanged", power="ac")


def test_scheduler_forwards_results_to_callback():
    service = FakeService()
    results = []
    scheduler = Scheduler(
        service,
        FakePower(),
        power_poll_seconds=0.01,
        on_result=results.append,
    )

    scheduler.start()
    assert wait_for_calls(service, 1)
    scheduler.stop()

    assert [result.status for result in results] == ["unchanged"]


def test_request_sample_runs_hook_before_capture_in_scheduler_thread():
    service = RecordingService()
    scheduler = Scheduler(service, FakePower(), power_poll_seconds=0.01)

    scheduler.start()
    assert wait_for_calls(service, 1)
    scheduler.request_sample(
        lambda: service.order.append((threading.current_thread().name, "reset"))
    )
    assert wait_for_calls(service, 2)
    scheduler.stop()

    assert [action for _, action in service.order] == ["sample", "reset", "sample"]
    assert len({thread for thread, _ in service.order}) == 1


def test_repeated_requests_during_capture_coalesce():
    service = BlockingService()
    scheduler = Scheduler(service, FakePower(), power_poll_seconds=0.01)

    scheduler.start()
    assert service.started.wait(1.0)
    assert service.calls == 1

    scheduler.request_sample()
    scheduler.request_sample()
    scheduler.request_sample()
    service.release.set()

    assert wait_for_calls(service, 2)
    time.sleep(0.1)
    scheduler.stop()

    assert service.calls == 2
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_scheduler.py -q
```

Expected: fail with `TypeError: Scheduler.__init__() got an unexpected keyword argument 'on_result'`.

- [ ] **Step 3: Implement result forwarding and immediate requests**

Replace the complete contents of `src/lumitray/scheduler.py` with exactly:

```python
from __future__ import annotations

import logging
import threading
import time

from lumitray.config import AppConfig
from lumitray.models import PowerState


def capture_interval_seconds(config: AppConfig) -> float:
    return float(config.capture_interval_minutes * 60)


def failure_backoff(failures: int) -> float:
    exponent = min(5, max(0, int(failures)))
    return min(900.0, 30.0 * (2**exponent))


class Scheduler:
    def __init__(
        self,
        service,
        power_monitor,
        power_poll_seconds: float = 30.0,
        clock=time.monotonic,
        on_result=None,
    ):
        self.service = service
        self.power_monitor = power_monitor
        self.power_poll_seconds = power_poll_seconds
        self._clock = clock
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._request_lock = threading.Lock()
        self._requested = False
        self._pending_hook = None
        self._thread: threading.Thread | None = None
        self.on_result = on_result

    def start(self) -> None:
        if self.is_running():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self.run, name="LumiTrayScheduler", daemon=True
        )
        self._thread.start()

    def request_sample(self, before_sample=None) -> None:
        with self._request_lock:
            self._requested = True
            if before_sample is not None:
                self._pending_hook = before_sample
        self._wake_event.set()

    def _take_request(self):
        with self._request_lock:
            requested = self._requested
            hook = self._pending_hook
            self._requested = False
            self._pending_hook = None
        return requested, hook

    def run(self) -> None:
        next_sample = 0.0
        next_power_check = 0.0
        last_power: PowerState | None = None
        failures = 0
        logger = logging.getLogger(__name__)

        while not self._stop_event.is_set():
            now = self._clock()
            requested, requested_hook = self._take_request()
            if requested:
                next_sample = now
            if now >= next_power_check:
                try:
                    power = self.power_monitor.power_state()
                except Exception:
                    power = PowerState.UNKNOWN
                if last_power is not None and power != last_power:
                    next_sample = now
                last_power = power
                next_power_check = now + self.power_poll_seconds

            if now >= next_sample:
                if requested_hook is not None:
                    try:
                        requested_hook()
                    except Exception:
                        logger.warning("Camera recovery step failed", exc_info=True)
                result = self.service.run_once()
                if self.on_result is not None:
                    try:
                        self.on_result(result)
                    except Exception:
                        logger.warning("Result callback failed", exc_info=True)
                failures = failures + 1 if result.status.endswith("_error") else 0
                delay = (
                    failure_backoff(failures)
                    if result.status.endswith("_error")
                    else capture_interval_seconds(self.service.config)
                )
                next_sample = self._clock() + delay

            wake_at = min(next_sample, next_power_check)
            wait_seconds = max(0.01, wake_at - self._clock())
            self._wake_event.wait(wait_seconds)
            self._wake_event.clear()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3.0)
        self._thread = None

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_scheduler.py -q
```

Expected: all tests pass and exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add src/lumitray/scheduler.py tests/test_scheduler.py
git commit -m "feat: allow immediate scheduler samples"
```

---

### Task 6: Tray Error Display, Notification, Retry, and Quick Fix

**Files:**
- Modify: `src/lumitray/tray.py`
- Test: `tests/test_tray.py`

**Interfaces:**
- Consumes: `CameraErrorInfo`, `CameraErrorCategory`, `RecoveryAction`, `quick_fix_for` from Task 1; `CameraActions` from Task 2; `LumiTrayService.camera_error_info()`, `error_detail_text()`, `reset_camera()`, `status_text()` from Tasks 3 and 4; `Scheduler.request_sample()` and `on_result` from Task 5.
- Produces:
  - `TrayApplication(service, scheduler, icon=None, actions=None)`.
  - `TrayApplication.handle_result(result: SampleResult) -> None`, wired to `scheduler.on_result` in the constructor.
  - `TrayApplication.retry_now(icon, item) -> None`.
  - `TrayApplication.quick_fix(icon, item) -> None`.
  - `DEFAULT_TITLE = "LumiTray automatic brightness"`.
  - The tooltip becomes `LumiTray: <tooltip>` during an error; the disabled detail row contains `user_message` plus the original technical message; one notification per new error category episode; success restores `DEFAULT_TITLE`.

- [ ] **Step 1: Write the failing tray tests**

Replace the first line of `tests/test_tray.py` with these imports:

```python
from lumitray.camera import CameraUnavailableError
from lumitray.camera_recovery import classify_camera_error
from lumitray.estimator import InvalidFrameError
from lumitray.models import SampleResult
from lumitray.tray import DEFAULT_TITLE, TrayApplication
```

Append exactly this block to `tests/test_tray.py`:

```python
class NotifyingIcon(FakeIcon):
    def __init__(self):
        super().__init__()
        self.title = ""
        self.notifications = []

    def notify(self, message, title):
        self.notifications.append((message, title))


class FakeCameraService(FakeService):
    def __init__(self):
        super().__init__()
        self.info = None
        self.reset_calls = 0

    def camera_error_info(self):
        return self.info

    def error_detail_text(self):
        if self.info is None:
            return None
        return f"{self.info.user_message} {self.info.technical_message}"

    def reset_camera(self):
        self.reset_calls += 1


class RecordingScheduler(FakeScheduler):
    def __init__(self):
        super().__init__()
        self.requests = []
        self.on_result = None

    def request_sample(self, before_sample=None):
        self.requests.append(before_sample)


class FakeActions:
    def __init__(self):
        self.privacy_calls = 0
        self.device_manager_calls = 0
        self.troubleshooting_calls = 0
        self.rescan_calls = 0

    def open_privacy_settings(self):
        self.privacy_calls += 1
        return True

    def open_device_manager(self):
        self.device_manager_calls += 1
        return True

    def open_troubleshooting(self):
        self.troubleshooting_calls += 1
        return True

    def rescan_devices(self):
        self.rescan_calls += 1
        return True


def make_error(message):
    return classify_camera_error(CameraUnavailableError(message))


def test_camera_error_notifies_once_and_restores_title_after_success():
    icon = NotifyingIcon()
    service = FakeCameraService()
    service.info = make_error("camera is in use")
    tray = TrayApplication(service, RecordingScheduler(), icon)

    tray.handle_result(SampleResult(status="camera_error", power="ac"))
    tray.handle_result(SampleResult(status="camera_error", power="ac"))

    assert icon.title == "LumiTray: Camera in use"
    assert len(icon.notifications) == 1

    service.info = None
    tray.handle_result(SampleResult(status="adjusted", power="ac"))

    assert icon.title == DEFAULT_TITLE

    service.info = make_error("camera is in use")
    tray.handle_result(SampleResult(status="camera_error", power="ac"))

    assert len(icon.notifications) == 2


def test_error_detail_menu_row_contains_user_and_technical_message():
    service = FakeCameraService()
    service.info = make_error("camera is in use")
    tray = TrayApplication(service, RecordingScheduler(), FakeIcon())

    items = list(tray._create_menu())
    detail = next(
        item for item in items if "Close apps using it" in str(item)
    )

    assert detail.visible
    assert service.info.technical_message in str(detail)

    service.info = None
    assert all(
        "Close apps using it" not in str(item) for item in tray._create_menu()
    )


def test_retry_now_requests_an_immediate_sample():
    scheduler = RecordingScheduler()
    tray = TrayApplication(FakeCameraService(), scheduler, FakeIcon())

    tray.retry_now(None, None)

    assert scheduler.requests == [None]


def test_missing_camera_quick_fix_resets_rescans_then_retries():
    service = FakeCameraService()
    service.info = make_error("Camera 0 is not available")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.quick_fix(None, None)

    assert len(scheduler.requests) == 1
    scheduler.requests[0]()
    assert service.reset_calls == 1
    assert actions.rescan_calls == 1


def test_busy_quick_fix_resets_without_rescanning():
    service = FakeCameraService()
    service.info = make_error("camera is in use")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.quick_fix(None, None)
    scheduler.requests[0]()

    assert service.reset_calls == 1
    assert actions.rescan_calls == 0


def test_dark_quick_fix_retries_without_resetting_backend():
    service = FakeCameraService()
    service.info = classify_camera_error(
        InvalidFrameError("Camera frame is too dark; the lens may be covered")
    )
    scheduler = RecordingScheduler()
    tray = TrayApplication(service, scheduler, FakeIcon())

    tray.quick_fix(None, None)

    assert scheduler.requests == [None]
    assert service.reset_calls == 0


def test_privacy_quick_fix_opens_settings_without_retrying():
    service = FakeCameraService()
    service.info = make_error("Access is denied by privacy settings")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.quick_fix(None, None)

    assert actions.privacy_calls == 1
    assert scheduler.requests == []


def test_persistent_missing_error_offers_device_manager():
    service = FakeCameraService()
    service.info = make_error("Camera 0 is not available")
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.handle_result(SampleResult(status="camera_error", power="ac"))
    tray.quick_fix(None, None)
    scheduler.requests[0]()
    tray.handle_result(SampleResult(status="camera_error", power="ac"))

    assert tray._quick_fix_label() == "Open Device Manager"

    tray.quick_fix(None, None)

    assert actions.device_manager_calls == 1
    assert len(scheduler.requests) == 1


def test_persistent_driver_error_offers_troubleshooting():
    service = FakeCameraService()
    service.info = make_error(
        "Native Windows camera capture failed: driver error"
    )
    scheduler = RecordingScheduler()
    actions = FakeActions()
    tray = TrayApplication(service, scheduler, FakeIcon(), actions=actions)

    tray.handle_result(SampleResult(status="camera_error", power="ac"))
    tray.quick_fix(None, None)
    scheduler.requests[0]()
    tray.handle_result(SampleResult(status="camera_error", power="ac"))

    assert tray._quick_fix_label() == "Open camera troubleshooting"

    tray.quick_fix(None, None)

    assert actions.troubleshooting_calls == 1
    assert len(scheduler.requests) == 1
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_tray.py -q
```

Expected: fail with `AttributeError: 'TrayApplication' object has no attribute 'handle_result'`.

- [ ] **Step 3: Implement the tray display and recovery controls**

Replace the complete contents of `src/lumitray/tray.py` with exactly:

```python
from __future__ import annotations

import logging
import subprocess

import pystray
from PIL import Image, ImageDraw

from lumitray.autostart import set_autostart
from lumitray.camera_actions import CameraActions
from lumitray.camera_recovery import (
    CameraErrorCategory,
    RecoveryAction,
    quick_fix_for,
)
from lumitray.instance_lock import SingleInstance
from lumitray.models import SampleResult
from lumitray.settings import settings_process_command

DEFAULT_TITLE = "LumiTray automatic brightness"


def create_icon_image() -> Image.Image:
    image = Image.new("RGBA", (64, 64), (24, 28, 36, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((14, 14, 50, 50), fill=(255, 196, 66, 255))
    draw.ellipse((23, 23, 41, 41), fill=(255, 239, 170, 255))
    return image


class TrayApplication:
    def __init__(self, service, scheduler, icon=None, actions=None):
        self.service = service
        self.scheduler = scheduler
        self.actions = actions or CameraActions()
        self._notified_category: CameraErrorCategory | None = None
        self._quick_fix_attempted: CameraErrorCategory | None = None
        self.icon = icon or pystray.Icon(
            "LumiTray",
            create_icon_image(),
            DEFAULT_TITLE,
            menu=self._create_menu(),
        )
        self.scheduler.on_result = self.handle_result

    def _create_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(
                lambda item: self.service.status_text(), None, enabled=False
            ),
            pystray.MenuItem(
                lambda item: self.service.error_detail_text() or "",
                None,
                enabled=False,
                visible=self._camera_error_visible,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Retry now",
                self.retry_now,
                visible=self._camera_error_visible,
            ),
            pystray.MenuItem(
                lambda item: self._quick_fix_label(),
                self.quick_fix,
                visible=self._camera_error_visible,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Pause for 15 minutes", self.pause),
            pystray.MenuItem("Resume", self.resume),
            pystray.MenuItem("Brightness bias +5%", lambda icon, item: self._bias(5)),
            pystray.MenuItem("Brightness bias -5%", lambda icon, item: self._bias(-5)),
            pystray.MenuItem("Settings…", self.open_settings),
            pystray.MenuItem("Quick calibration", self.quick_calibrate),
            pystray.MenuItem(
                "Automatic adjustment",
                self.toggle_enabled,
                checked=lambda item: self.service.config.enabled,
            ),
            pystray.MenuItem(
                "Start with login",
                self.toggle_autostart,
                checked=lambda item: self.service.config.autostart,
            ),
            pystray.MenuItem("Exit", self.exit),
        )

    def _camera_error_visible(self, item) -> bool:
        return self.service.camera_error_info() is not None

    def _quick_fix_label(self) -> str:
        info = self.service.camera_error_info()
        if info is None:
            return ""
        return quick_fix_for(
            info.category,
            retried=self._quick_fix_attempted == info.category,
        ).label

    def handle_result(self, result: SampleResult) -> None:
        info = self.service.camera_error_info()
        if info is None:
            self._notified_category = None
            self._quick_fix_attempted = None
            self.icon.title = DEFAULT_TITLE
            return
        self.icon.title = f"LumiTray: {info.tooltip}"
        if info.category != self._notified_category:
            self._notified_category = info.category
            self._quick_fix_attempted = None
            if hasattr(self.icon, "notify"):
                self.icon.notify(info.user_message, "LumiTray camera error")

    def retry_now(self, icon, item) -> None:
        self.scheduler.request_sample()

    def quick_fix(self, icon, item) -> None:
        info = self.service.camera_error_info()
        if info is None:
            return
        fix = quick_fix_for(
            info.category,
            retried=self._quick_fix_attempted == info.category,
        )
        if fix.action is RecoveryAction.OPEN_PRIVACY:
            self.actions.open_privacy_settings()
            return
        if fix.action is RecoveryAction.OPEN_DEVICE_MANAGER:
            self.actions.open_device_manager()
            return
        if fix.action is RecoveryAction.OPEN_TROUBLESHOOTING:
            self.actions.open_troubleshooting()
            return
        self._quick_fix_attempted = info.category
        if fix.action is RecoveryAction.RESET_RETRY:
            category = info.category
            self.scheduler.request_sample(
                before_sample=lambda: self._reset_for(category)
            )
        else:
            self.scheduler.request_sample()

    def _reset_for(self, category: CameraErrorCategory) -> None:
        self.service.reset_camera()
        if category is CameraErrorCategory.MISSING:
            self.actions.rescan_devices()

    def run(self) -> None:
        self.scheduler.start()
        try:
            self.icon.run()
        finally:
            self.scheduler.stop()

    def pause(self, icon, item) -> None:
        self.service.pause()

    def resume(self, icon, item) -> None:
        self.service.resume()

    def _bias(self, delta: int) -> None:
        self.service.adjust_bias(delta)

    def open_settings(self, icon, item) -> None:
        try:
            result = subprocess.run(settings_process_command(), check=False)
        except OSError as error:
            if hasattr(icon, "notify"):
                icon.notify(str(error), "LumiTray settings failed")
            return
        if result.returncode == 0:
            self.service.apply_saved_settings()
        elif result.returncode != 1 and hasattr(icon, "notify"):
            icon.notify(
                f"Settings exited with code {result.returncode}",
                "LumiTray settings failed",
            )

    def quick_calibrate(self, icon, item) -> None:
        try:
            self.service.quick_calibrate()
        except Exception as error:
            logging.getLogger(__name__).warning("Calibration failed: %s", error)
            if hasattr(icon, "notify"):
                icon.notify(str(error), "LumiTray calibration failed")

    def toggle_enabled(self, icon, item) -> None:
        self.service.set_enabled(not self.service.config.enabled)

    def toggle_autostart(self, icon, item) -> None:
        enabled = not self.service.config.autostart
        try:
            set_autostart(enabled)
            self.service.config.autostart = enabled
            self.service._save()
        except (OSError, RuntimeError) as error:
            logging.getLogger(__name__).warning("Autostart change failed: %s", error)

    def exit(self, icon, item) -> None:
        self.scheduler.stop()
        icon.stop()


def run_tray(service, scheduler) -> None:
    from platformdirs import user_config_path

    lock = SingleInstance(user_config_path("LumiTray", "LumiTray") / "lumitray.lock")
    if not lock.acquire():
        logging.getLogger(__name__).warning("Another LumiTray instance is already running")
        return
    try:
        TrayApplication(service, scheduler).run()
    finally:
        lock.release()
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_tray.py -q
```

Expected: all tests pass and exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add src/lumitray/tray.py tests/test_tray.py
git commit -m "feat: add tray camera recovery controls"
```

---

### Task 7: Document Camera Recovery Controls

**Files:**
- Modify: `README.md` (`## Tray controls` section)

**Interfaces:**
- Consumes: the user-visible labels and behavior from Task 6.
- Produces: user documentation for the new error states, quick fixes, notifications, and safety boundaries.

- [ ] **Step 1: Replace the Tray controls section**

Replace the complete `## Tray controls` section in `README.md` with exactly:

```markdown
## Tray controls

The tray menu provides status, pause/resume, brightness bias, settings, quick calibration, automatic-adjustment enable/disable, login autostart, and Exit. Only one tray instance can run at a time.

When the camera cannot provide a frame, the tray tooltip and the disabled status area show a short category such as **Camera not found**, **Camera in use**, or **Camera access blocked**. The disabled detail row keeps the original technical error for diagnosis. LumiTray sends one tray notification when a new camera-error episode starts; a successful frame clears the error and restores the normal tooltip.

While a camera error is active, **Retry now** requests an immediate sample without waiting for the next interval. **Quick fix** is context-sensitive:

- **Camera not found:** resets LumiTray's camera backend, attempts a non-administrative device rescan, and retries. If the camera is still unavailable, the item changes to **Open Device Manager**.
- **Camera in use:** releases only LumiTray's camera handle and retries. LumiTray never closes other applications; persistent errors keep the instruction to close apps using the camera.
- **Camera access blocked:** opens Windows camera privacy settings. LumiTray never changes permissions automatically.
- **Dark or covered lens:** shows instructions to check the lens and lighting, then retries.
- **Invalid frame or driver failure:** recreates the capture session and retries. Persistent driver failures offer Windows camera troubleshooting.
- **Unknown failure:** runs the safe reset/retry sequence and preserves the original error in the detail row and log.

Quick fixes and Retry now never start concurrent captures. Repeated clicks coalesce into one pending request, and automatic retries remain bounded by the existing failure backoff. No recovery action kills other processes, installs drivers, changes privacy permissions, requires administrator rights, or saves a photo.
```

- [ ] **Step 2: Verify the documentation contains the required safety statement**

Run:

```powershell
Select-String -Path README.md -Pattern "never start concurrent captures","never changes permissions automatically","existing failure backoff"
```

Expected: three matching lines and exit code 0.

- [ ] **Step 3: Commit**

```powershell
git add README.md
git commit -m "docs: document camera recovery controls"
```

---

### Task 8: Full Verification and Hardware Check

**Files:**
- No source changes.

**Interfaces:**
- Consumes: all changes from Tasks 1-7.
- Produces: verified test suite, both executables, and the reproducible missing-camera tray path on this device.

- [ ] **Step 1: Run the full automated suite**

Run:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Expected: the original 110 tests plus all new tests pass, with exit code 0 and no failures.

- [ ] **Step 2: Build both executables**

Run:

```powershell
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean lumitray.spec
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean lumitray-tray.spec
```

Expected: both commands exit with code 0, and `dist\lumitray.exe` plus `dist\lumitray-tray.exe` exist.

- [ ] **Step 3: Reinstall and restart the tray**

Run:

```powershell
Get-CimInstance Win32_Process |
  Where-Object {
    $_.ProcessId -ne $PID -and
    $_.CommandLine -match '(-m lumitray tray|lumitray-tray)'
  } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
.\install_windows.ps1
Start-Process -FilePath ".venv\Scripts\pythonw.exe" -ArgumentList "-m","lumitray","tray"
```

Expected: installation prints `LumiTray installed successfully.` and one tray process starts.

- [ ] **Step 4: Reproduce the missing-camera path**

Stop the tray, back up the configuration, and set an invalid camera index:

```powershell
Get-CimInstance Win32_Process |
  Where-Object {
    $_.ProcessId -ne $PID -and
    $_.CommandLine -match '(-m lumitray tray|lumitray-tray)'
  } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$ConfigPath = & .venv\Scripts\python.exe -c "from platformdirs import user_config_path; print(user_config_path('LumiTray', 'LumiTray') / 'config.json')"
if (Test-Path -LiteralPath $ConfigPath) {
  Copy-Item -LiteralPath $ConfigPath "$ConfigPath.recovery-bak" -Force
}
& .venv\Scripts\python.exe -c "import json,sys; from pathlib import Path; p=Path(sys.argv[1]); p.parent.mkdir(parents=True, exist_ok=True); data=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}; data['camera_index']=99; p.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf-8')" $ConfigPath
Start-Process -FilePath ".venv\Scripts\pythonw.exe" -ArgumentList "-m","lumitray","tray"
```

Wait for the first scheduler sample, then hover the tray icon and open its menu.

Expected:

- Tooltip: `LumiTray: Camera not found`.
- Disabled status row: `Camera Error: Camera not found · ac`.
- Disabled detail row contains the original technical message, for example `Camera 99 is not available`.
- `Retry now` is visible.
- Quick fix label is `Reset camera and retry`.
- Click Quick fix once. After the retry fails, the quick-fix label changes to `Open Device Manager`.
- Click `Open Device Manager`; Windows Device Manager opens.

- [ ] **Step 5: Restore the real camera configuration**

Run:

```powershell
Get-CimInstance Win32_Process |
  Where-Object {
    $_.ProcessId -ne $PID -and
    $_.CommandLine -match '(-m lumitray tray|lumitray-tray)'
  } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$ConfigPath = & .venv\Scripts\python.exe -c "from platformdirs import user_config_path; print(user_config_path('LumiTray', 'LumiTray') / 'config.json')"
if (Test-Path -LiteralPath "$ConfigPath.recovery-bak") {
  Move-Item -LiteralPath "$ConfigPath.recovery-bak" $ConfigPath -Force
} else {
  Remove-Item -LiteralPath $ConfigPath -Force
}
Start-Process -FilePath ".venv\Scripts\pythonw.exe" -ArgumentList "-m","lumitray","tray"
```

Expected: the tray starts with the normal tooltip `LumiTray automatic brightness` after a successful sample, or with the real device's error if the camera is genuinely unavailable.

- [ ] **Step 6: Record hardware-only coverage**

Do not attempt to induce busy, privacy, dark-lens, invalid-frame, driver, or unknown failures by changing system state. In the final verification note, state that these categories and their quick-fix selection are covered by the automated suite, while the missing-camera path was verified on this device. Optionally click **Open camera privacy settings** once to confirm it opens `ms-settings:privacy-webcam`; do not change any privacy permission.

No commit is required for this verification task.