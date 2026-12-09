"""Short trajectory analysis for horizontal swipe gestures."""

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class TrajectoryPoint:
    timestamp: float
    x: float
    y: float


class HandTrajectory:
    def __init__(self, max_points: int = 30) -> None:
        if max_points < 2:
            raise ValueError("max_points must be at least 2")
        self.points: deque[TrajectoryPoint] = deque(maxlen=max_points)

    def append(self, point: TrajectoryPoint) -> None:
        self.points.append(point)

    def clear(self) -> None:
        self.points.clear()

    def discard_before(self, timestamp: float) -> None:
        while self.points and self.points[0].timestamp < timestamp:
            self.points.popleft()


@dataclass(frozen=True)
class DynamicGestureConfig:
    min_distance: float = 0.14
    max_duration_seconds: float = 1.20
    max_vertical_ratio: float = 0.70
    min_direction_ratio: float = 0.60
    min_average_speed: float = 0.12
    min_points: int = 4


@dataclass(frozen=True)
class DynamicGestureObservation:
    name: str
    confidence: float


class DynamicGestureRecognizer:
    """Recognize deliberate left/right swipes while rejecting jitter."""

    def __init__(self, config: DynamicGestureConfig | None = None) -> None:
        self.config = config or DynamicGestureConfig()

    def recognize(self, trajectory: HandTrajectory) -> DynamicGestureObservation | None:
        if len(trajectory.points) < self.config.min_points:
            return None

        points = list(trajectory.points)
        last = points[-1]
        window_start = last.timestamp - self.config.max_duration_seconds
        points = [point for point in points if point.timestamp >= window_start]
        if len(points) < self.config.min_points:
            return None

        # Use the start point that produces the largest displacement to the
        # current frame. This ignores a few stationary/jittery frames before
        # the user actually starts moving.
        first_index, first = max(
            enumerate(points[:-self.config.min_points + 1]),
            key=lambda item: abs(last.x - item[1].x),
        )
        points = points[first_index:]
        duration = last.timestamp - first.timestamp
        if duration <= 0.0 or duration > self.config.max_duration_seconds:
            return None

        dx = last.x - first.x
        dy = last.y - first.y
        horizontal_distance = abs(dx)
        if horizontal_distance < self.config.min_distance:
            return None
        if horizontal_distance / duration < self.config.min_average_speed:
            return None
        if abs(dy) > horizontal_distance * self.config.max_vertical_ratio:
            return None

        deltas = [right.x - left.x for left, right in zip(points, points[1:])]
        meaningful = [delta for delta in deltas if abs(delta) >= 0.003]
        if not meaningful:
            return None
        expected_sign = 1 if dx > 0 else -1
        direction_ratio = sum(
            1 for delta in meaningful if delta * expected_sign > 0
        ) / len(meaningful)
        if direction_ratio < self.config.min_direction_ratio:
            return None

        distance_score = min(1.0, horizontal_distance / (self.config.min_distance * 1.8))
        vertical_score = 1.0 - min(
            1.0, abs(dy) / (horizontal_distance * self.config.max_vertical_ratio + 1e-9)
        )
        confidence = max(
            0.0,
            min(1.0, 0.45 * distance_score + 0.35 * direction_ratio + 0.20 * vertical_score),
        )
        name = "swipe_right" if dx > 0 else "swipe_left"
        return DynamicGestureObservation(name, confidence)
