"""Shared hand-tracking data contracts."""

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
    landmarks: dict[str, HandLandmark]
    confidence: float


@dataclass(frozen=True)
class HandFrame:
    timestamp: float
    hands: list[DetectedHand] = field(default_factory=list)
    frame_width: int = 0
    frame_height: int = 0
    annotated_frame: Any | None = field(default=None, repr=False, compare=False)

