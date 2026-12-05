import numpy as np
import pytest

from lumitray import camera as camera_module
from lumitray.camera import CameraSampler, CameraUnavailableError


class FakeCapture:
    def __init__(self, opened=True, results=()):
        self.opened = opened
        self.results = list(results)
        self.released = False
        self.settings = []

    def isOpened(self):
        return self.opened

    def set(self, prop, value):
        self.settings.append((prop, value))
        return True

    def read(self):
        return self.results.pop(0)

    def release(self):
        self.released = True


def test_windows_camera_uses_explicit_media_foundation_backend(monkeypatch):
    capture = FakeCapture(
        results=[(True, np.full((240, 320, 3), 128, dtype=np.uint8))]
    )
    calls = []
    monkeypatch.setattr(camera_module.sys, "platform", "win32")
    monkeypatch.setattr(
        camera_module.cv2,
        "VideoCapture",
        lambda *args: calls.append(args) or capture,
    )

    CameraSampler(0).sample()

    assert calls == [(0, camera_module.cv2.CAP_MSMF)]


def test_camera_returns_only_numeric_sample_and_releases(monkeypatch):
    capture = FakeCapture(
        results=[(True, np.full((240, 320, 3), 128, dtype=np.uint8))]
    )
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", lambda *args: capture)

    sample = CameraSampler(0).sample()

    assert 0.49 < sample.luminance < 0.51
    assert sample.acquisition_seconds >= 0
    assert capture.released
    assert not hasattr(sample, "frame")


def test_camera_is_released_after_read_failure(monkeypatch):
    capture = FakeCapture(results=[(False, None), (False, None)])
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", lambda *args: capture)

    with pytest.raises(CameraUnavailableError, match="capture"):
        CameraSampler(0).sample()

    assert capture.released
    assert len(capture.results) == 0


def test_unopened_camera_is_released_without_read(monkeypatch):
    capture = FakeCapture(opened=False)
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", lambda *args: capture)

    with pytest.raises(CameraUnavailableError, match="open"):
        CameraSampler(0).sample()

    assert capture.released


def test_invalid_frame_is_retried_once_and_always_released(monkeypatch):
    capture = FakeCapture(
        results=[
            (True, np.zeros((240, 320), dtype=np.uint8)),
            (True, np.full((240, 320), 100, dtype=np.uint8)),
        ]
    )
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", lambda *args: capture)

    sample = CameraSampler(0).sample()

    assert 0.38 < sample.luminance < 0.40
    assert capture.released
    assert not capture.results


def test_camera_reset_is_safe():
    assert CameraSampler(0).reset() is None