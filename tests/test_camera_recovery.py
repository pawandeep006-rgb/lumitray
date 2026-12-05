import pytest

from lumitray.camera import CameraUnavailableError
from lumitray.camera_recovery import (
    CameraErrorCategory,
    RecoveryAction,
    classify_camera_error,
    quick_fix_for,
)
from lumitray.estimator import InvalidFrameError


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (
            CameraUnavailableError("Camera 0 is not available"),
            CameraErrorCategory.MISSING,
        ),
        (
            CameraUnavailableError("Unable to open camera 0; check privacy settings"),
            CameraErrorCategory.PRIVACY,
        ),
        (
            CameraUnavailableError("The camera is in use by another application"),
            CameraErrorCategory.BUSY,
        ),
        (
            CameraUnavailableError("Access is denied by privacy settings"),
            CameraErrorCategory.PRIVACY,
        ),
        (
            InvalidFrameError("Camera frame is too dark; the lens may be covered"),
            CameraErrorCategory.DARK,
        ),
        (
            InvalidFrameError("Camera returned an empty frame"),
            CameraErrorCategory.INVALID_FRAME,
        ),
        (
            CameraUnavailableError(
                "Native Windows camera capture failed: driver error"
            ),
            CameraErrorCategory.DRIVER,
        ),
        (
            CameraUnavailableError("Something unexpected happened"),
            CameraErrorCategory.UNKNOWN,
        ),
    ],
)
def test_classifies_camera_errors(error, category):
    info = classify_camera_error(error)

    assert info.category is category
    assert info.technical_message == str(error)
    assert info.user_message
    assert info.tooltip


@pytest.mark.parametrize(
    ("technical_message", "category"),
    [
        (
            "Native Windows camera capture failed: "
            "(0xA00F4243, 'CameraReservedByAnotherApp')",
            CameraErrorCategory.BUSY,
        ),
        (
            "Native Windows camera capture failed: HRESULT (0xC00D3704)",
            CameraErrorCategory.BUSY,
        ),
        (
            "Native Windows camera capture failed: "
            "(0xA00F4244, 'NoCamerasAreAttached')",
            CameraErrorCategory.MISSING,
        ),
    ],
)
def test_wrapped_windows_hresult_messages_classify_by_code(technical_message, category):
    info = classify_camera_error(CameraUnavailableError(technical_message))

    assert info.category is category
    assert info.technical_message == technical_message


@pytest.mark.parametrize(
    ("category", "retried", "label", "action"),
    [
        (
            CameraErrorCategory.MISSING,
            False,
            "Reset camera and retry",
            RecoveryAction.RESET_RETRY,
        ),
        (
            CameraErrorCategory.MISSING,
            True,
            "Open Device Manager",
            RecoveryAction.OPEN_DEVICE_MANAGER,
        ),
        (
            CameraErrorCategory.BUSY,
            False,
            "Release camera and retry",
            RecoveryAction.RESET_RETRY,
        ),
        (
            CameraErrorCategory.PRIVACY,
            False,
            "Open camera privacy settings",
            RecoveryAction.OPEN_PRIVACY,
        ),
        (
            CameraErrorCategory.DARK,
            False,
            "Check lens and retry",
            RecoveryAction.RETRY,
        ),
        (
            CameraErrorCategory.INVALID_FRAME,
            False,
            "Recreate camera session and retry",
            RecoveryAction.RESET_RETRY,
        ),
        (
            CameraErrorCategory.DRIVER,
            False,
            "Restart camera session and retry",
            RecoveryAction.RESET_RETRY,
        ),
        (
            CameraErrorCategory.DRIVER,
            True,
            "Open camera troubleshooting",
            RecoveryAction.OPEN_TROUBLESHOOTING,
        ),
        (
            CameraErrorCategory.UNKNOWN,
            False,
            "Reset camera and retry",
            RecoveryAction.RESET_RETRY,
        ),
    ],
)
def test_quick_fix_selection(category, retried, label, action):
    fix = quick_fix_for(category, retried=retried)

    assert fix.label == label
    assert fix.action is action
