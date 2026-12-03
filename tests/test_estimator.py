import numpy as np
import pytest

from lumitray.estimator import InvalidFrameError, estimate_luminance


def test_mid_gray_is_half_luminance():
    frame = np.full((24, 32, 3), 128, dtype=np.uint8)

    assert estimate_luminance(frame) == pytest.approx(128 / 255, abs=0.01)


def test_black_frame_is_rejected():
    with pytest.raises(InvalidFrameError, match="dark"):
        estimate_luminance(np.zeros((24, 32), dtype=np.uint8))


def test_white_frame_is_rejected():
    with pytest.raises(InvalidFrameError, match="bright"):
        estimate_luminance(np.full((24, 32), 255, dtype=np.uint8))


def test_trimmed_mean_limits_extreme_regions():
    frame = np.full((10, 100), 100, dtype=np.uint8)
    frame[:, :5] = 0
    frame[:, -5:] = 255

    assert estimate_luminance(frame) == pytest.approx(100 / 255, abs=0.005)


def test_empty_frame_is_rejected():
    with pytest.raises(InvalidFrameError):
        estimate_luminance(np.array([], dtype=np.uint8))
