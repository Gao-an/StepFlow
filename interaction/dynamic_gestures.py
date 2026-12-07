"""Dynamic swipe recognition from a short palm-centre trajectory."""

from collections import deque
from dataclasses import dataclass
from math import hypot

from interaction.config import InteractionConfig
from interaction.static_gestures import GestureObservation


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
        # A backwards timestamp belongs to a new/reset stream, not an old swipe.
        if self.points and point.timestamp < self.points[-1].timestamp:
            self.clear()
        self.points.append(point)

    def clear(self) -> None:
        self.points.clear()


class DynamicGestureRecognizer:
    """Recognize horizontal swipes while rejecting slow, short or vertical noise."""

    def __init__(self, config: InteractionConfig | None = None) -> None:
        self.config = config or InteractionConfig()

    def recognize_observation(
        self, trajectory: HandTrajectory
    ) -> GestureObservation | None:
        points = tuple(trajectory.points)
        if len(points) < 2:
            return None

        end = points[-1]
        best: GestureObservation | None = None
        best_score = -1.0
        for start_index in range(len(points) - 1):
            start = points[start_index]
            duration = end.timestamp - start.timestamp
            if duration < self.config.swipe_min_duration:
                continue
            if duration > self.config.swipe_max_duration:
                continue

            delta_x = end.x - start.x
            distance = abs(delta_x)
            if distance < self.config.swipe_min_distance:
                continue
            if distance / duration < self.config.swipe_min_speed:
                continue

            delta_y = end.y - start.y
            if distance / max(abs(delta_y), 1e-6) < self.config.swipe_min_direction_ratio:
                continue

            segment = points[start_index:]
            path_length = sum(
                hypot(second.x - first.x, second.y - first.y)
                for first, second in zip(segment, segment[1:])
            )
            if path_length <= 1e-8:
                continue
            efficiency = distance / path_length
            if efficiency < self.config.swipe_min_efficiency:
                continue

            direction = 1.0 if delta_x > 0 else -1.0
            horizontal_steps = [
                second.x - first.x
                for first, second in zip(segment, segment[1:])
                if abs(second.x - first.x) > 1e-4
            ]
            if not horizontal_steps:
                continue
            consistency = sum(
                step * direction > 0 for step in horizontal_steps
            ) / len(horizontal_steps)
            if consistency < self.config.swipe_min_direction_consistency:
                continue

            distance_score = min(1.0, distance / (self.config.swipe_min_distance * 1.5))
            score = 0.45 * distance_score + 0.25 * efficiency + 0.30 * consistency
            name = "swipe_right" if direction > 0 else "swipe_left"
            if score > best_score:
                best = GestureObservation(name, min(1.0, score))
                best_score = score

        return best

    def recognize(self, trajectory: HandTrajectory) -> str | None:
        """Compatibility helper returning only the gesture name."""
        observation = self.recognize_observation(trajectory)
        return observation.name if observation is not None else None
