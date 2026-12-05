from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class CameraErrorCategory(str, Enum):
    MISSING = "missing"
    BUSY = "busy"
    PRIVACY = "privacy"
    DARK = "dark"
    INVALID_FRAME = "invalid_frame"
    DRIVER = "driver"
    UNKNOWN = "unknown"


class RecoveryAction(str, Enum):
    RETRY = "retry"
    RESET_RETRY = "reset_retry"
    OPEN_PRIVACY = "open_privacy"
    OPEN_DEVICE_MANAGER = "open_device_manager"
    OPEN_TROUBLESHOOTING = "open_troubleshooting"


@dataclass(frozen=True)
class CameraErrorInfo:
    category: CameraErrorCategory
    technical_message: str
    user_message: str
    tooltip: str


@dataclass(frozen=True)
class QuickFix:
    label: str
    action: RecoveryAction


_CATEGORY_COPY = {
    CameraErrorCategory.MISSING: (
        "Camera not found or disconnected. Reconnect it, then retry.",
        "Camera not found",
    ),
    CameraErrorCategory.BUSY: (
        "Camera is in use by another application. Close apps using it, then retry.",
        "Camera in use",
    ),
    CameraErrorCategory.PRIVACY: (
        "Camera access is blocked. Allow camera access in Windows settings, then retry.",
        "Camera access blocked",
    ),
    CameraErrorCategory.DARK: (
        "The camera view is dark or covered. Check the lens and lighting, then retry.",
        "Camera view is dark",
    ),
    CameraErrorCategory.INVALID_FRAME: (
        "The camera returned an unusable frame. Retry to recreate the session.",
        "Camera frame invalid",
    ),
    CameraErrorCategory.DRIVER: (
        "The camera driver failed. Retry, or open Windows camera troubleshooting if it persists.",
        "Camera driver failed",
    ),
    CameraErrorCategory.UNKNOWN: (
        "The camera failed unexpectedly. Retry to reset the capture session.",
        "Camera error",
    ),
}

_HINTS = (
    (
        CameraErrorCategory.PRIVACY,
        (
            "privacy",
            "access is denied",
            "0x80070005",
            "permission",
            "unauthorized",
            "disabled by policy",
            "not permitted",
        ),
    ),
    (
        CameraErrorCategory.BUSY,
        (
            "in use",
            "busy",
            "being used",
            "0x800700aa",
            "0x80070102",
            "0xa00f4243",
            "0xc00d3704",
        ),
    ),
    (
        CameraErrorCategory.MISSING,
        (
            "not available",
            "not found",
            "no camera",
            "unable to open camera",
            "disconnected",
            "0x80070490",
            "0xa00f4244",
            "device not found",
            "cannot find",
        ),
    ),
    (CameraErrorCategory.DARK, ("too dark", "covered", "lens")),
    (
        CameraErrorCategory.INVALID_FRAME,
        (
            "empty frame",
            "decode",
            "invalid",
            "no usable pixels",
            "too bright",
            "unsupported frame",
            "non-numeric",
        ),
    ),
    (
        CameraErrorCategory.DRIVER,
        (
            "driver",
            "native",
            "hresult",
            "media foundation",
            "capture failed",
            "capture session",
            "0x8007",
        ),
    ),
)


def classify_camera_error(error: BaseException) -> CameraErrorInfo:
    technical_message = str(error)
    lowered = technical_message.lower()
    category = CameraErrorCategory.UNKNOWN
    for candidate, hints in _HINTS:
        if any(hint in lowered for hint in hints):
            category = candidate
            break
    user_message, tooltip = _CATEGORY_COPY[category]
    return CameraErrorInfo(
        category=category,
        technical_message=technical_message,
        user_message=user_message,
        tooltip=tooltip,
    )


def quick_fix_for(category: CameraErrorCategory, *, retried: bool = False) -> QuickFix:
    if retried and category is CameraErrorCategory.MISSING:
        return QuickFix("Open Device Manager", RecoveryAction.OPEN_DEVICE_MANAGER)
    if retried and category is CameraErrorCategory.DRIVER:
        return QuickFix(
            "Open camera troubleshooting", RecoveryAction.OPEN_TROUBLESHOOTING
        )
    fixes = {
        CameraErrorCategory.MISSING: QuickFix(
            "Reset camera and retry", RecoveryAction.RESET_RETRY
        ),
        CameraErrorCategory.BUSY: QuickFix(
            "Release camera and retry", RecoveryAction.RESET_RETRY
        ),
        CameraErrorCategory.PRIVACY: QuickFix(
            "Open camera privacy settings", RecoveryAction.OPEN_PRIVACY
        ),
        CameraErrorCategory.DARK: QuickFix(
            "Check lens and retry", RecoveryAction.RETRY
        ),
        CameraErrorCategory.INVALID_FRAME: QuickFix(
            "Recreate camera session and retry", RecoveryAction.RESET_RETRY
        ),
        CameraErrorCategory.DRIVER: QuickFix(
            "Restart camera session and retry", RecoveryAction.RESET_RETRY
        ),
        CameraErrorCategory.UNKNOWN: QuickFix(
            "Reset camera and retry", RecoveryAction.RESET_RETRY
        ),
    }
    return fixes[category]
