# Adaptive Camera Error Recovery Design

**Date:** 2026-12-05
**Status:** Approved

## Problem

Camera failures reach LumiTrayService and logs, but the scheduler drops the detailed result before the tray receives it. Users currently see only a generic Camera Error status and have no guided recovery action.

## Error Presentation

Propagate camera SampleResult details from the scheduler to the existing tray application. Show a concise current error in the Windows tray tooltip and fuller details in the disabled status/menu area. Use the existing tray notification facility once when entering a new error episode, not on every retry. Successful capture clears the error state and restores normal status.

## Classification

Classify existing camera/backend/invalid-frame errors into missing/disconnected, busy/in use, privacy/permission, dark/covered lens, invalid/empty frame, driver/native failure, and unknown categories. Preserve the original technical error for logs and detailed menu/display text. Use stable error categories rather than displaying raw HRESULTs as the primary user message.

## Adaptive Quick Fix

Expose Retry now and a context-sensitive Quick fix in the tray menu while a camera error is active.

- Missing/disconnected: reset the camera backend, perform a supported non-administrative device rescan when available, and retry. If still unavailable, offer Open Device Manager.
- Busy: release/reset only LumiTray's camera handle and retry. Never terminate other applications; persistent busy errors provide instructions to close applications using the camera.
- Privacy/permission: open ms-settings:privacy-webcam. Do not modify permissions automatically.
- Dark/covered lens: explain how to uncover/check the lens and offer Retry now.
- Invalid/empty frame or native/driver failure: recreate the capture session and retry. Persistent native failures offer the relevant Windows camera/device troubleshooting entry point.
- Unknown: run the safe reset/retry sequence and preserve the original error for diagnosis.

Automatic recovery remains bounded by the existing failure backoff. Manual Quick fix and Retry now request an immediate scheduler sample without creating rapid retry loops or concurrent captures.

## Safety and Architecture

Keep classification and recovery decisions independently testable outside the UI. Integrate with existing backend, service, scheduler, and tray abstractions rather than adding dependencies. Do not kill other processes, install drivers, silently alter privacy settings, require administrator rights, save photos, or weaken the battery gate. Device rescanning is optional and must fail gracefully when unsupported or access is denied.

## Verification

Add failing tests first for each error category, correct quick-fix selection, Windows settings/Device Manager URI launch, backend reset/retry, error deduplication, success recovery, menu/tooltip content, and bounded scheduler behavior. Run the full suite, compile/build both executables, reinstall and restart the tray, and verify the currently reproducible missing-camera path on this device. Hardware-only paths that cannot be induced safely must be identified as covered only by automated tests.
