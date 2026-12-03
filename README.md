# LumiTray

LumiTray is a background Windows/Linux application that approximates ambient light with one low-resolution webcam frame and adjusts the built-in laptop display. It samples every **30 seconds on AC power** and every **5 minutes on battery**.

## Privacy and accuracy

- Frames are processed in memory and are never saved.
- There is no recording, face detection, telemetry, or cloud service.
- The webcam is closed between measurements; its indicator may turn on briefly.
- A webcam is not a true ambient-light sensor. Use quick calibration and brightness bias to adapt the approximation to your laptop and room.
- Manual brightness changes pause automatic adjustment for 15 minutes.

## Install on Windows

From this directory:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
```

The installer creates an isolated `.venv`, installs LumiTray, and adds a Start Menu shortcut. To also start LumiTray at login:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -EnableAutostart
```

No administrator privileges are required. Windows uses native WinRT `MediaCapture` through `winsdk` for broad webcam compatibility, captures a 320 × 240 JPEG directly into memory, and closes the capture session after every sample. OpenCV remains the camera backend on Linux.

## Install on Linux

```bash
bash install_linux.sh
```

For login autostart:

```bash
bash install_linux.sh --enable-autostart
```

Linux requires a V4L2-compatible webcam, a supported tray/AppIndicator environment, and `brightnessctl` with user-writable backlight permissions. The installer does not change system permissions.

## Commands

```bash
# Check platform, power source, and brightness support
lumitray diagnose

# Capture one frame and print only numeric luminance
lumitray sample

# Run one automatic adjustment cycle
lumitray once

# Change brightness slightly, verify it, then restore the original value
lumitray brightness-test --delta 5

# Run in the background tray
lumitray tray
```

When running from the project without adding the console script to `PATH`, use `.venv\Scripts\python.exe -m lumitray ...` on Windows or `.venv/bin/python -m lumitray ...` on Linux.

## Tray controls

The tray menu provides status, pause/resume, brightness bias, quick calibration, automatic-adjustment enable/disable, login autostart, and Exit. Only one tray instance can run at a time.

## Configuration and logs

Settings and logs are stored in the platform-specific user configuration/log directories reported by `platformdirs`. Configuration is JSON. Logs contain numeric status and error information, never images.

## Development verification

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e . pytest  # Windows
.venv/Scripts/python -m pytest -q               # Windows
```

The automated suite uses fake hardware. Real display verification is performed only by the explicit `brightness-test` command, which restores the original value in a `finally` path.

## Limitations

External monitors, macOS, and every OEM-specific display driver are not guaranteed in this release. Long-duration battery-drain measurements require separate testing on each supported laptop model.
