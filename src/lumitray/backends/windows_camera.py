from __future__ import annotations

import asyncio
import time

import cv2
import numpy as np

from lumitray.camera import CameraUnavailableError
from lumitray.estimator import estimate_luminance
from lumitray.models import CameraSample


class WinRtCameraSampler:
    """Capture one native Windows camera frame without persisting image data."""

    def __init__(self, camera_index: int = 0):
        self.camera_index = camera_index

    def reset(self) -> None:
        """Release persistent capture state; each sample creates a new MediaCapture."""
        return None

    @staticmethod
    def _close(resource) -> None:
        if resource is not None:
            try:
                resource.close()
            except Exception:
                pass

    async def _capture_frame(self) -> np.ndarray:
        from winsdk.system import Array
        from winsdk.windows.devices.enumeration import DeviceClass, DeviceInformation
        from winsdk.windows.media.capture import (
            MediaCapture,
            MediaCaptureInitializationSettings,
            StreamingCaptureMode,
        )
        from winsdk.windows.media.mediaproperties import ImageEncodingProperties
        from winsdk.windows.storage.streams import (
            DataReader,
            InMemoryRandomAccessStream,
        )

        capture = MediaCapture()
        stream = None
        reader = None
        try:
            devices = await DeviceInformation.find_all_async(DeviceClass.VIDEO_CAPTURE)
            if self.camera_index >= len(devices):
                raise CameraUnavailableError(
                    f"Camera {self.camera_index} is not available"
                )
            settings = MediaCaptureInitializationSettings()
            settings.streaming_capture_mode = StreamingCaptureMode.VIDEO
            settings.video_device_id = devices[self.camera_index].id
            await capture.initialize_async(settings)

            properties = ImageEncodingProperties.create_jpeg()
            properties.width = 320
            properties.height = 240
            stream = InMemoryRandomAccessStream()
            await capture.capture_photo_to_stream_async(properties, stream)
            size = stream.size
            if size <= 0:
                raise CameraUnavailableError("Windows camera returned an empty frame")

            reader = DataReader(stream.get_input_stream_at(0))
            await reader.load_async(size)
            values = Array("B", size)
            reader.read_bytes(values)
            encoded = bytes(bytearray(values))
            frame = cv2.imdecode(
                np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR
            )
            if frame is None:
                raise CameraUnavailableError("Unable to decode native camera frame")
            return frame
        finally:
            self._close(reader)
            self._close(stream)
            self._close(capture)

    def sample(self) -> CameraSample:
        started = time.perf_counter()
        try:
            frame = asyncio.run(self._capture_frame())
        except CameraUnavailableError:
            raise
        except Exception as error:
            raise CameraUnavailableError(
                f"Native Windows camera capture failed: {error}"
            ) from error
        return CameraSample(
            luminance=estimate_luminance(frame),
            acquisition_seconds=time.perf_counter() - started,
        )
