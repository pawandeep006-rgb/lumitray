# LumiTray Capture and Debug Settings Design

**Date:** 2026-12-05
**Status:** Approved approach; pending written-spec review

## Scope

Update the existing Windows/Python LumiTray tray application. Preserve its package, privacy model, current settings architecture, and existing UI style. Do not save captured photos to disk.

## Capture Settings

Add a single capture interval setting to the existing Settings dialog and configuration. Its range is 1–10 minutes inclusive, with a default of 2 minutes. Replace the separate hard-coded AC and battery schedules with this setting.

Add a **Disable on battery** checkbox, enabled by default. While it is enabled and the device is on battery, LumiTray must not open the camera, measure luminance, or change screen brightness. The scheduler continues monitoring power and normal operation resumes automatically when AC power returns. When the checkbox is disabled, battery operation uses the same interval and capture/brightness behavior as AC operation.

## Capture Resolution and Privacy

Retain the existing 320×240 capture size on both camera backends. Frames remain in memory for luminance measurement and are never written as photo files.

## Debug Logging

Add a **Debug mode** checkbox to Settings, disabled by default. In source and ordinary local builds, enabling it writes photo luminance and current/target screen brightness details to the application's existing rotating log file/folder. Debug mode must not enable photo saving.

Introduce a build-time release flag that is false in source and normal local builds. The GitHub release workflow must bake this flag to true before creating PyInstaller artifacts. When the flag is true, debug mode and detailed luminance/brightness logging are unconditionally disabled, regardless of saved configuration. The release build should not expose an enabled debug setting as functional.

## Implementation Boundaries

Extend the current AppConfig parsing, settings service/dialog, CLI/tray wiring, scheduler, and application power gate rather than introducing a parallel configuration system. Use the current logging and rotating-file facilities. Keep changes limited to the requested behavior and directly affected tests/documentation.

## Verification

Use test-first changes for configuration defaults and bounds, scheduler intervals, battery skip/resume behavior, and release logging gating. Run the full pytest suite and compile the application. Uninstall the existing LumiTray installation without deleting unrelated user data, install the newly built version on this Windows device, launch it, and verify settings and AC/battery behavior as far as the available device tooling permits. Confirm the GitHub workflow sets the release-only flag for published artifacts.
