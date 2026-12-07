"""Geometry-based static gesture recognition for canonical hand landmarks."""

from dataclasses import dataclass
from math import acos, degrees, hypot

from interaction.config import InteractionConfig
from models.hand import DetectedHand, HandLandmark


@dataclass(frozen=True)
class GestureObservation:
    name: str
    confidence: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("GestureObservation.confidence must be between 0 and 1")


def _distance(first: HandLandmark, second: HandLandmark) -> float:
    return hypot(first.x - second.x, first.y - second.y)


def _joint_angle(
    first: HandLandmark, joint: HandLandmark, last: HandLandmark
) -> float:
    """Return the angle first-joint-last in degrees."""
    first_vector = (first.x - joint.x, first.y - joint.y)
    last_vector = (last.x - joint.x, last.y - joint.y)
    first_length = hypot(*first_vector)
    last_length = hypot(*last_vector)
    if first_length < 1e-8 or last_length < 1e-8:
        return 0.0
    cosine = (
        first_vector[0] * last_vector[0] + first_vector[1] * last_vector[1]
    ) / (first_length * last_length)
    return degrees(acos(max(-1.0, min(1.0, cosine))))


class StaticGestureRecognizer:
    """Recognize open palm, fist, thumbs-up and thumb-index pinches.

    Finger angles and distances are normalized by palm size, so the rules do
    not depend directly on the hand's distance from the camera.
    """

    FINGERS = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))

    def __init__(self, config: InteractionConfig | None = None) -> None:
        self.config = config or InteractionConfig()

    def _hand_scale(self, hand: DetectedHand) -> float:
        palm_length = _distance(hand.landmark(0), hand.landmark(9))
        palm_width = _distance(hand.landmark(5), hand.landmark(17))
        return max(palm_length, palm_width * 0.75, 1e-6)

    def _finger_state(self, hand: DetectedHand, indexes: tuple[int, int, int]) -> str:
        mcp_index, pip_index, tip_index = indexes
        mcp = hand.landmark(mcp_index)
        pip = hand.landmark(pip_index)
        tip = hand.landmark(tip_index)
        wrist = hand.landmark(0)
        angle = _joint_angle(mcp, pip, tip)
        tip_distance = _distance(wrist, tip)
        pip_distance = _distance(wrist, pip)

        if (
            angle >= self.config.finger_extended_angle_degrees
            and tip_distance > pip_distance * 1.04
        ):
            return "extended"
        if (
            angle <= self.config.finger_curled_angle_degrees
            and tip_distance < pip_distance * 1.15
        ):
            return "curled"
        return "unknown"

    def _thumb_is_extended(self, hand: DetectedHand, scale: float) -> bool:
        angle = _joint_angle(hand.landmark(1), hand.landmark(2), hand.landmark(4))
        spread = _distance(hand.landmark(4), hand.landmark(17)) / scale
        return angle >= 120.0 and spread >= self.config.thumb_extended_ratio

    def recognize(self, hand: DetectedHand) -> GestureObservation | None:
        scale = self._hand_scale(hand)
        pinch_ratio = _distance(hand.landmark(4), hand.landmark(8)) / scale
        states = [self._finger_state(hand, indexes) for indexes in self.FINGERS]
        extended_count = states.count("extended")
        curled_count = states.count("curled")

        # Pinch has priority when the other fingers are open. Requiring at
        # least two extended non-pinching fingers avoids fist/pinch confusion.
        other_fingers_extended = states[1:].count("extended") >= 2
        if pinch_ratio <= self.config.pinch_max_ratio and other_fingers_extended:
            quality = 1.0 - pinch_ratio / self.config.pinch_max_ratio
            confidence = hand.confidence * (0.75 + 0.25 * quality)
            return GestureObservation("pinch", confidence)

        if extended_count == 4:
            confidence = hand.confidence * (0.90 if self._thumb_is_extended(hand, scale) else 0.82)
            return GestureObservation("open_palm", confidence)

        thumb_extended = self._thumb_is_extended(hand, scale)
        thumb_is_upright = (
            hand.landmark(4).y < hand.landmark(2).y
            and hand.landmark(4).y < hand.landmark(0).y
        )
        if curled_count == 4 and thumb_extended and thumb_is_upright:
            return GestureObservation("thumbs_up", hand.confidence * 0.94)

        if curled_count == 4:
            return GestureObservation("fist", hand.confidence * 0.92)

        return None
