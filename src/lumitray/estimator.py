from __future__ import annotations

import numpy as np


class InvalidFrameError(ValueError):
    """The camera frame cannot provide a trustworthy luminance estimate."""


def estimate_luminance(frame: np.ndarray) -> float:
    if not isinstance(frame, np.ndarray) or frame.size == 0:
        raise InvalidFrameError("Camera returned an empty frame")
    if not np.issubdtype(frame.dtype, np.number):
        raise InvalidFrameError("Camera returned a non-numeric frame")

    pixels = frame.astype(np.float32, copy=False)
    if pixels.ndim == 3 and pixels.shape[-1] == 3:
        gray = (
            pixels[..., 0] * 0.114
            + pixels[..., 1] * 0.587
            + pixels[..., 2] * 0.299
        )
    elif pixels.ndim == 2:
        gray = pixels
    else:
        raise InvalidFrameError("Camera returned an unsupported frame shape")

    normalized = np.clip(gray.reshape(-1) / 255.0, 0.0, 1.0)
    mean = float(np.mean(normalized))
    if mean < 0.005:
        raise InvalidFrameError("Camera frame is too dark; the lens may be covered")
    if mean > 0.995:
        raise InvalidFrameError("Camera frame is too bright; exposure may be invalid")

    low, high = np.percentile(normalized, [10, 90])
    trimmed = normalized[(normalized >= low) & (normalized <= high)]
    if trimmed.size == 0:
        raise InvalidFrameError("Camera frame has no usable pixels")
    return float(np.clip(np.mean(trimmed), 0.0, 1.0))
