from __future__ import annotations

import sys

from lumitray.backends.windows_camera import WinRtCameraSampler
from lumitray.camera import CameraSampler


def create_camera_sampler(camera_index: int = 0):
    if sys.platform == "win32" and sys.version_info < (3, 14):
        return WinRtCameraSampler(camera_index)
    return CameraSampler(camera_index)
