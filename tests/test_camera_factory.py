from lumitray.backends import camera_factory
from lumitray.camera import CameraSampler


class FakeWinRtSampler:
    def __init__(self, camera_index):
        self.camera_index = camera_index


def test_windows_uses_native_winrt_sampler(monkeypatch):
    monkeypatch.setattr(camera_factory.sys, "platform", "win32")
    monkeypatch.setattr(camera_factory.sys, "version_info", (3, 13))
    monkeypatch.setattr(camera_factory, "WinRtCameraSampler", FakeWinRtSampler)

    sampler = camera_factory.create_camera_sampler(2)

    assert isinstance(sampler, FakeWinRtSampler)
    assert sampler.camera_index == 2


def test_windows_python_314_uses_opencv_sampler(monkeypatch):
    monkeypatch.setattr(camera_factory.sys, "platform", "win32")
    monkeypatch.setattr(camera_factory.sys, "version_info", (3, 14))

    sampler = camera_factory.create_camera_sampler(2)

    assert isinstance(sampler, CameraSampler)
    assert sampler.camera_index == 2


def test_linux_uses_opencv_sampler(monkeypatch):
    monkeypatch.setattr(camera_factory.sys, "platform", "linux")

    sampler = camera_factory.create_camera_sampler(1)

    assert isinstance(sampler, CameraSampler)
    assert sampler.camera_index == 1
