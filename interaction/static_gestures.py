"""Rule-based static gestures derived from MediaPipe hand landmarks."""

from dataclasses import dataclass
from math import acos, degrees, hypot

from models.hand import DetectedHand, HandLandmark


@dataclass(frozen=True)
class GestureObservation:
    name: str
    confidence: float


@dataclass(frozen=True)
class StaticGestureConfig:
    extended_angle_degrees: float = 150.0
    curled_angle_degrees: float = 125.0
    pinch_ratio_threshold: float = 0.38


FINGER_JOINTS = (
    (5, 6, 7, 8),
    (9, 10, 11, 12),
    (13, 14, 15, 16),
    (17, 18, 19, 20),
)


def _distance(first: HandLandmark, second: HandLandmark) -> float:
    return hypot(first.x - second.x, first.y - second.y)


def _angle(first: HandLandmark, vertex: HandLandmark, third: HandLandmark) -> float:
    """Return the 2D angle at ``vertex`` in degrees."""
    left = (first.x - vertex.x, first.y - vertex.y)
    right = (third.x - vertex.x, third.y - vertex.y)
    left_length = hypot(*left)
    right_length = hypot(*right)
    if left_length <= 1e-9 or right_length <= 1e-9:
        return 0.0
    cosine = (left[0] * right[0] + left[1] * right[1]) / (
        left_length * right_length
    )
    return degrees(acos(max(-1.0, min(1.0, cosine))))


def _clamp_confidence(value: float) -> float:
    return max(0.0, min(1.0, value))


class StaticGestureRecognizer:
    """Recognize open palm, fist, thumbs-up and pinch gestures.

    Distances are divided by palm width, so the rules are mostly independent of
    the distance between the user and the camera.
    """

    def __init__(self, config: StaticGestureConfig | None = None) -> None:
        self.config = config or StaticGestureConfig()

    def recognize(self, hand: DetectedHand) -> GestureObservation | None:
        points = hand.landmarks
        palm_width = _distance(points[5], points[17])
        if palm_width <= 1e-6:
            return None

        pinch_ratio = _distance(points[4], points[8]) / palm_width
        index_has_reach = _distance(points[0], points[8]) > _distance(
            points[0], points[6]
        ) * 0.95
        if pinch_ratio <= self.config.pinch_ratio_threshold and index_has_reach:
            confidence = 1.0 - pinch_ratio / self.config.pinch_ratio_threshold
            return GestureObservation("pinch", _clamp_confidence(0.70 + 0.30 * confidence))

        extended = [self._finger_extended(points, joints) for joints in FINGER_JOINTS]
        curled = [self._finger_curled(points, joints) for joints in FINGER_JOINTS]
        thumb_extended = self._thumb_extended(points, palm_width)

        if all(extended) and thumb_extended:
            straightness = sum(self._finger_straightness(points, j) for j in FINGER_JOINTS) / 4
            return GestureObservation("open_palm", _clamp_confidence(straightness))

        if all(curled) and not thumb_extended:
            curl_score = sum(self._finger_curl_score(points, j) for j in FINGER_JOINTS) / 4
            return GestureObservation("fist", _clamp_confidence(curl_score))

        if all(curled) and thumb_extended and self._thumb_points_up(points):
            verticality = abs(points[4].y - points[2].y) / (
                abs(points[4].x - points[2].x) + abs(points[4].y - points[2].y) + 1e-9
            )
            return GestureObservation("thumbs_up", _clamp_confidence(0.70 + 0.30 * verticality))

        return None

    def _finger_extended(
        self, points: tuple[HandLandmark, ...], joints: tuple[int, int, int, int]
    ) -> bool:
        mcp, pip, dip, tip = (points[index] for index in joints)
        return (
            _angle(mcp, pip, dip) >= self.config.extended_angle_degrees
            and _angle(pip, dip, tip) >= self.config.extended_angle_degrees
            and _distance(points[0], tip) > _distance(points[0], pip) * 1.05
        )

    def _finger_curled(
        self, points: tuple[HandLandmark, ...], joints: tuple[int, int, int, int]
    ) -> bool:
        mcp, pip, dip, tip = (points[index] for index in joints)
        joint_is_bent = (
            _angle(mcp, pip, dip) <= self.config.curled_angle_degrees
            or _angle(pip, dip, tip) <= self.config.curled_angle_degrees
        )
        tip_is_close = _distance(points[0], tip) <= _distance(points[0], pip) * 1.12
        return joint_is_bent and tip_is_close

    def _finger_straightness(
        self, points: tuple[HandLandmark, ...], joints: tuple[int, int, int, int]
    ) -> float:
        mcp, pip, dip, tip = (points[index] for index in joints)
        average_angle = (_angle(mcp, pip, dip) + _angle(pip, dip, tip)) / 2
        return _clamp_confidence((average_angle - 130.0) / 45.0)

    def _finger_curl_score(
        self, points: tuple[HandLandmark, ...], joints: tuple[int, int, int, int]
    ) -> float:
        mcp, pip, dip, tip = (points[index] for index in joints)
        average_angle = (_angle(mcp, pip, dip) + _angle(pip, dip, tip)) / 2
        return _clamp_confidence((145.0 - average_angle) / 80.0)

    @staticmethod
    def _thumb_extended(
        points: tuple[HandLandmark, ...], palm_width: float
    ) -> bool:
        thumb_angle = _angle(points[2], points[3], points[4])
        thumb_reach = _distance(points[4], points[5]) / palm_width
        return thumb_angle >= 145.0 and thumb_reach >= 0.72

    @staticmethod
    def _thumb_points_up(points: tuple[HandLandmark, ...]) -> bool:
        dx = abs(points[4].x - points[2].x)
        dy = points[2].y - points[4].y
        return dy > 0.0 and dy >= dx * 1.25
