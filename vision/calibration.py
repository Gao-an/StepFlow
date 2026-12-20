"""Camera and hand-position calibration contracts."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable

from models.hand import DetectedHand, HandFrame


@dataclass(frozen=True)
class CalibrationResult:
    ready: bool
    message: str
    preferred_hand: str = "unknown"


@dataclass(frozen=True)
class WorkArea:
    """Normalized region of the camera image that counts as "in range"."""

    x_min: float = 0.05
    x_max: float = 0.95
    y_min: float = 0.05
    y_max: float = 0.95

    def __post_init__(self) -> None:
        for name, value in (
            ("x_min", self.x_min),
            ("x_max", self.x_max),
            ("y_min", self.y_min),
            ("y_max", self.y_max),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.x_min >= self.x_max or self.y_min >= self.y_max:
            raise ValueError("work area bounds must increase")

    def contains(self, point: tuple[float, float]) -> bool:
        x, y = point
        return self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max


@dataclass(frozen=True)
class CalibrationProfile:
    """Runtime tuning knobs for the vision pipeline."""

    max_num_hands: int = 2
    min_detection_confidence: float = 0.60
    min_tracking_confidence: float = 0.50
    smoothing_alpha: float = 0.35
    work_area: WorkArea | None = None
    mirror_preview: bool = True
    preferred_hand: str = "any"

    def __post_init__(self) -> None:
        if not 1 <= self.max_num_hands <= 4:
            raise ValueError("max_num_hands must be between 1 and 4")
        for name, value in (
            ("min_detection_confidence", self.min_detection_confidence),
            ("min_tracking_confidence", self.min_tracking_confidence),
            ("smoothing_alpha", self.smoothing_alpha),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.preferred_hand not in ("any", "left", "right"):
            raise ValueError('preferred_hand must be "any", "left" or "right"')

    def with_updates(self, **changes: object) -> "CalibrationProfile":
        """Return a copy with the given fields replaced."""
        return replace(self, **changes)


def _hand_center(hand: DetectedHand) -> tuple[float, float]:
    # Landmark 9 is the middle-finger MCP joint: stable and close to the palm.
    landmark = hand.landmark(9)
    return landmark.x, landmark.y


def _usable_hands(
    hands: Iterable[DetectedHand],
    profile: CalibrationProfile,
) -> list[DetectedHand]:
    usable = [hand for hand in hands if hand.confidence >= profile.min_detection_confidence]
    if profile.work_area is not None:
        usable = [hand for hand in usable if profile.work_area.contains(_hand_center(hand))]
    return usable


def filter_hands(
    hands: Iterable[DetectedHand],
    profile: CalibrationProfile,
) -> tuple[DetectedHand, ...]:
    """Apply confidence filter, work-area filter and preferred-hand ordering."""
    usable = _usable_hands(hands, profile)
    if profile.preferred_hand == "any":
        return tuple(usable[: profile.max_num_hands])

    preferred = [hand for hand in usable if hand.handedness == profile.preferred_hand]
    others = [hand for hand in usable if hand.handedness != profile.preferred_hand]
    return tuple((preferred + others)[: profile.max_num_hands])


def inspect_calibration_frame(
    frame: HandFrame,
    profile: CalibrationProfile | None = None,
) -> CalibrationResult:
    """Check whether the current frame is good enough to start a workflow."""
    profile = profile or CalibrationProfile()
    if not frame.hands:
        return CalibrationResult(False, "请将一只手完整放入摄像头画面")
    usable = _usable_hands(frame.hands, profile)
    if not usable:
        return CalibrationResult(False, "手部关键点不稳定，请调整光线或距离")
    best_hand = max(usable, key=lambda hand: hand.confidence)
    if best_hand.confidence < 0.60:
        return CalibrationResult(False, "手部关键点不稳定，请调整光线或距离")
    return CalibrationResult(True, "摄像头与手部识别状态正常", best_hand.handedness)
