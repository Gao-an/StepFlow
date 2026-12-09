"""Two-hand distance gesture for continuously zooming tutorial images."""

from dataclasses import dataclass
from math import hypot

from models.hand import DetectedHand


PALM_INDEXES = (0, 5, 9, 13, 17)


@dataclass(frozen=True)
class TwoHandZoomConfig:
    min_relative_change: float = 0.035
    smoothing: float = 0.45
    min_scale_factor: float = 0.75
    max_scale_factor: float = 1.25


@dataclass(frozen=True)
class TwoHandZoomObservation:
    scale_factor: float
    confidence: float
    center: tuple[float, float]


def palm_center(hand: DetectedHand) -> tuple[float, float]:
    x = sum(hand.landmark(index).x for index in PALM_INDEXES) / len(PALM_INDEXES)
    y = sum(hand.landmark(index).y for index in PALM_INDEXES) / len(PALM_INDEXES)
    return x, y


class TwoHandZoomRecognizer:
    """Emit incremental scale factors when two palms move apart or together."""

    def __init__(self, config: TwoHandZoomConfig | None = None) -> None:
        self.config = config or TwoHandZoomConfig()
        if not 0.0 < self.config.smoothing <= 1.0:
            raise ValueError("smoothing must be in (0, 1]")
        if self.config.min_relative_change <= 0.0:
            raise ValueError("min_relative_change must be positive")
        self._smoothed_distance: float | None = None
        self._reference_distance: float | None = None

    def update(
        self, first: DetectedHand, second: DetectedHand
    ) -> TwoHandZoomObservation | None:
        first_center = palm_center(first)
        second_center = palm_center(second)
        raw_distance = hypot(
            second_center[0] - first_center[0],
            second_center[1] - first_center[1],
        )
        if raw_distance <= 1e-6:
            self.reset()
            return None

        if self._smoothed_distance is None:
            self._smoothed_distance = raw_distance
            self._reference_distance = raw_distance
            return None

        self._smoothed_distance = (
            self.config.smoothing * raw_distance
            + (1.0 - self.config.smoothing) * self._smoothed_distance
        )
        assert self._reference_distance is not None
        relative_change = (
            self._smoothed_distance - self._reference_distance
        ) / self._reference_distance
        if abs(relative_change) < self.config.min_relative_change:
            return None

        scale_factor = self._smoothed_distance / self._reference_distance
        scale_factor = max(
            self.config.min_scale_factor,
            min(self.config.max_scale_factor, scale_factor),
        )
        confidence = min(
            1.0,
            0.65 + 0.35 * abs(relative_change) / (self.config.min_relative_change * 3),
        )
        self._reference_distance = self._smoothed_distance
        center = (
            max(0.0, min(1.0, (first_center[0] + second_center[0]) / 2)),
            max(0.0, min(1.0, (first_center[1] + second_center[1]) / 2)),
        )
        return TwoHandZoomObservation(scale_factor, confidence, center)

    def reset(self) -> None:
        self._smoothed_distance = None
        self._reference_distance = None
