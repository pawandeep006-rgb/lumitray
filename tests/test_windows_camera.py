from types import ModuleType, SimpleNamespace

import cv2
import numpy as np
import pytest

from lumitray.backends.windows_camera import WinRtCameraSampler
from lumitray.camera import CameraUnavailableError


def install_fake_winrt(monkeypatch, frame, fail_capture=False):
    _, encoded = cv2.imencode(".jpg", frame)
    encoded_bytes = encoded.tobytes()
    state = {"closed": False, "stream_closed": False, "reader_closed": False}

    class FakeProperties:
        def __init__(self):
            self.width = None
            self.height = None

    class FakeCapture:
        def __init__(self):
            self.settings = None

        async def initialize_async(self, settings):
            self.settings = settings

        async def capture_photo_to_stream_async(self, properties, stream):
            assert properties.width == 320
            assert properties.height == 240
            if fail_capture:
                raise RuntimeError("capture failed")
            stream.data = encoded_bytes

        def close(self):
            state["closed"] = True

    class FakeStream:
        def __init__(self):
            self.data = b""

        @property
        def size(self):
            return len(self.data)

        def get_input_stream_at(self, position):
            assert position == 0
            return self

        def close(self):
            state["stream_closed"] = True

    class FakeReader:
        def __init__(self, stream):
            self.stream = stream

        async def load_async(self, size):
            assert size == len(self.stream.data)

        def read_bytes(self, values):
            values[:] = self.stream.data

        def close(self):
            state["reader_closed"] = True

    class FakeDeviceInformation:
        @staticmethod
        async def find_all_async(device_class):
            return [SimpleNamespace(id="integrated-camera")]

    capture_module = ModuleType("winsdk.windows.media.capture")
    capture_module.MediaCapture = FakeCapture
    capture_module.MediaCaptureInitializationSettings = SimpleNamespace
    capture_module.StreamingCaptureMode = SimpleNamespace(VIDEO="video")
    properties_module = ModuleType("winsdk.windows.media.mediaproperties")
    properties_module.ImageEncodingProperties = SimpleNamespace(
        create_jpeg=lambda: FakeProperties()
    )
    streams_module = ModuleType("winsdk.windows.storage.streams")
    streams_module.DataReader = FakeReader
    streams_module.InMemoryRandomAccessStream = FakeStream
    system_module = ModuleType("winsdk.system")
    system_module.Array = lambda kind, size: bytearray(size)
    devices_module = ModuleType("winsdk.windows.devices.enumeration")
    devices_module.DeviceInformation = FakeDeviceInformation
    devices_module.DeviceClass = SimpleNamespace(VIDEO_CAPTURE="video-capture")

    monkeypatch.setitem(__import__("sys").modules, "winsdk.system", system_module)
    monkeypatch.setitem(__import__("sys").modules, "winsdk.windows.media.capture", capture_module)
    monkeypatch.setitem(__import__("sys").modules, "winsdk.windows.media.mediaproperties", properties_module)
    monkeypatch.setitem(__import__("sys").modules, "winsdk.windows.storage.streams", streams_module)
    monkeypatch.setitem(__import__("sys").modules, "winsdk.windows.devices.enumeration", devices_module)
    return state


def test_native_sampler_returns_only_luminance_and_closes_resources(monkeypatch):
    state = install_fake_winrt(
        monkeypatch, np.full((240, 320, 3), 128, dtype=np.uint8)
    )

    sample = WinRtCameraSampler(0).sample()

    assert 0.49 < sample.luminance < 0.51
    assert sample.acquisition_seconds >= 0
    assert not hasattr(sample, "frame")
    assert all(state.values())


def test_native_sampler_closes_capture_after_failure(monkeypatch):
    state = install_fake_winrt(
        monkeypatch,
        np.full((240, 320, 3), 128, dtype=np.uint8),
        fail_capture=True,
    )

    with pytest.raises(CameraUnavailableError, match="capture failed"):
        WinRtCameraSampler(0).sample()

    assert state["closed"]


def test_native_camera_reset_is_safe():
    assert WinRtCameraSampler(0).reset() is None