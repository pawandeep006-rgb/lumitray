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
