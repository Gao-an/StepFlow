"""Camera, MediaPipe hand detection, smoothing, and calibration."""

from vision.calibration import (
    CalibrationProfile,
    CalibrationResult,
    WorkArea,
    filter_hands,
    inspect_calibration_frame,
)
from vision.camera import Camera, OpenCVCamera
from vision.hand_detector import (
    HandDetector,
    MediaPipeHandDetector,
    MockHandDetector,
    create_detector,
)
from vision.hand_smoother import HandSmoother, LandmarkSmoother
from vision.tracker import HandTracker, TrackingUpdate

__all__ = [
    "CalibrationProfile",
    "CalibrationResult",
    "Camera",
    "HandDetector",
    "HandSmoother",
    "HandTracker",
    "LandmarkSmoother",
    "MediaPipeHandDetector",
    "MockHandDetector",
    "OpenCVCamera",
    "TrackingUpdate",
    "WorkArea",
    "create_detector",
    "filter_hands",
    "inspect_calibration_frame",
]
