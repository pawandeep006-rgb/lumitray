import json

from lumitray import cli
from lumitray.config import AppConfig
from lumitray.models import CameraSample


class FakeStore:
    def load(self):
        return AppConfig(camera_index=2)


class FakeSampler:
    def sample(self):
        return CameraSample(luminance=0.25, acquisition_seconds=0.1)


def test_sample_uses_platform_camera_factory(monkeypatch, capsys):
    monkeypatch.setattr(cli, "default_config_store", lambda: FakeStore())
    monkeypatch.setattr(cli, "create_camera_sampler", lambda index: FakeSampler())

    assert cli._sample() == 0

    result = json.loads(capsys.readouterr().out)
    assert result["luminance"] == 0.25
    assert result["image_saved"] is False
