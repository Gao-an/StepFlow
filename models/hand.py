"""V1 shared hand-tracking data contracts.

Landmarks always use MediaPipe's canonical index order (0 through 20).
"""

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class HandLandmark:
    x: float
    y: float
    z: float = 0.0


@dataclass(frozen=True)
class DetectedHand:
    handedness: Literal["left", "right", "unknown"]
    landmarks: tuple[HandLandmark, ...]
    confidence: float

    def __post_init__(self) -> None:
        if len(self.landmarks) != 21:
            raise ValueError("DetectedHand.landmarks must contain indexes 0 through 20")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("DetectedHand.confidence must be between 0 and 1")

    def landmark(self, index: int) -> HandLandmark:
        """Return a landmark by its MediaPipe index."""
        if not 0 <= index < 21:
            raise IndexError("hand landmark index must be between 0 and 20")
        return self.landmarks[index]


@dataclass(frozen=True)
class HandFrame:
    timestamp: float
    hands: tuple[DetectedHand, ...] = field(default_factory=tuple)
    frame_width: int = 0
    frame_height: int = 0
    annotated_frame: Any | None = field(default=None, repr=False, compare=False)

