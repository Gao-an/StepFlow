"""Exponential moving average for landmark jitter reduction."""

from models.hand import HandLandmark


class LandmarkSmoother:
    def __init__(self, alpha: float = 0.35) -> None:
        if not 0 < alpha <= 1:
            raise ValueError("alpha must be in (0, 1]")
        self.alpha = alpha
        self._previous: dict[str, HandLandmark] = {}

    def update(self, landmarks: dict[str, HandLandmark]) -> dict[str, HandLandmark]:
        smoothed: dict[str, HandLandmark] = {}
        for name, current in landmarks.items():
            previous = self._previous.get(name, current)
            smoothed[name] = HandLandmark(
                x=self.alpha * current.x + (1 - self.alpha) * previous.x,
                y=self.alpha * current.y + (1 - self.alpha) * previous.y,
                z=self.alpha * current.z + (1 - self.alpha) * previous.z,
            )
        self._previous = smoothed
        return smoothed

    def reset(self) -> None:
        self._previous.clear()

