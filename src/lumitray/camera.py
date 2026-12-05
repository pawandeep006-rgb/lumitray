from __future__ import annotations

import sys
import time

import cv2

from lumitray.estimator import InvalidFrameError, estimate_luminance
from lumitray.models import CameraSample


class CameraUnavailableError(RuntimeError):
    """The selected webcam cannot be opened or read."""


class CameraSampler:
    def __init__(self, camera_index: int = 0):
        self.camera_index = camera_index

    def reset(self) -> None:
        """Release persistent capture state; each sample opens a fresh capture."""
        return None

    def sample(self) -> CameraSample:
        started = time.perf_counter()
        if sys.platform == "win32":
            capture = cv2.VideoCapture(self.camera_index, cv2.CAP_MSMF)
        else:
            capture = cv2.VideoCapture(self.camera_index)
        try:
            if not capture.isOpened():
                raise CameraUnavailableError(
                    f"Unable to open camera {self.camera_index}; check privacy settings"
                )
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)

            for attempt in range(2):
                ok, frame = capture.read()
                if not ok:
                    if attempt == 1:
                        raise CameraUnavailableError(
                            "Unable to capture a frame from the selected camera"
                        )
                    continue
                try:
                    luminance = estimate_luminance(frame)
                except InvalidFrameError:
                    if attempt == 1:
                        raise
                    continue
                return CameraSample(
                    luminance=luminance,
                    acquisition_seconds=time.perf_counter() - started,
                )
            raise CameraUnavailableError("Unable to capture a usable camera frame")
        finally:
            capture.release()
