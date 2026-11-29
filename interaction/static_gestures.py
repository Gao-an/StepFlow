"""Static gesture recognition contracts."""

from dataclasses import dataclass

from models.hand import DetectedHand


@dataclass(frozen=True)
class GestureObservation:
    name: str
    confidence: float


class StaticGestureRecognizer:
    """Recognize palm, fist, thumbs-up and OK gestures."""

    def recognize(self, hand: DetectedHand) -> GestureObservation | None:
        raise NotImplementedError("Implement landmark-angle static gesture rules")

