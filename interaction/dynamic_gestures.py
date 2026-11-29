"""Dynamic gesture trajectory contracts."""

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class TrajectoryPoint:
    timestamp: float
    x: float
    y: float


class HandTrajectory:
    def __init__(self, max_points: int = 30) -> None:
        self.points: deque[TrajectoryPoint] = deque(maxlen=max_points)

    def append(self, point: TrajectoryPoint) -> None:
        self.points.append(point)

    def clear(self) -> None:
        self.points.clear()


class DynamicGestureRecognizer:
    """Recognize left and right swipes from a short landmark trajectory."""

    def recognize(self, trajectory: HandTrajectory) -> str | None:
        raise NotImplementedError("Implement swipe distance, direction and timing rules")

