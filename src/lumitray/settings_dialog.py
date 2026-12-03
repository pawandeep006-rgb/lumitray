from __future__ import annotations

from lumitray.config import ConfigStore, validate_brightness_limits
from lumitray.settings import update_brightness_limits


def validate_dialog_values(minimum: float, maximum: float) -> tuple[int, int]:
    low, high = round(minimum), round(maximum)
    validate_brightness_limits(low, high)
    return low, high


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
    minimum_label = tk.StringVar(value=str(config.min_brightness_percent))
    maximum_label = tk.StringVar(value=str(config.max_brightness_percent))
    error = tk.StringVar(value="")

    frame = ttk.Frame(root, padding=16)
    frame.grid()
    ttk.Label(frame, text="Minimum brightness").grid(row=0, column=0, sticky="w")
    ttk.Label(frame, textvariable=minimum_label, width=4).grid(row=0, column=1)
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
    ttk.Label(frame, textvariable=maximum_label, width=4).grid(row=2, column=1)
    ttk.Scale(
        frame,
        from_=6,
        to=100,
        variable=maximum,
        orient="horizontal",
        length=260,
        command=lambda _value: maximum_label.set(f"{maximum.get():.0f}"),
    ).grid(row=3, column=0, columnspan=2, sticky="ew")
    ttk.Label(frame, textvariable=error, foreground="red").grid(
        row=4, column=0, columnspan=2, sticky="w"
    )

    def save() -> None:
        nonlocal saved
        try:
            low, high = validate_dialog_values(minimum.get(), maximum.get())
            update_brightness_limits(store, low, high)
        except (OSError, ValueError) as exc:
            error.set(str(exc))
            return
        saved = True
        root.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
    ttk.Button(buttons, text="Cancel", command=root.destroy).pack(
        side="right", padx=(8, 0)
    )
    ttk.Button(buttons, text="Save", command=save).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
    return saved
