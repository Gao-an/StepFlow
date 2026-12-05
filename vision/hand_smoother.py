"""Exponential moving average for landmark jitter reduction."""

from models.hand import HandLandmark


class LandmarkSmoother:
    def __init__(self, alpha: float = 0.35) -> None:
        if not 0 < alpha <= 1:
            raise ValueError("alpha must be in (0, 1]")
        self.alpha = alpha
        self._previous: tuple[HandLandmark, ...] | None = None

    def update(self, landmarks: tuple[HandLandmark, ...]) -> tuple[HandLandmark, ...]:
        if len(landmarks) != 21:
            raise ValueError("landmarks must contain indexes 0 through 20")
        if self._previous is None:
            self._previous = landmarks
            return landmarks

        smoothed = tuple(
            HandLandmark(
                x=self.alpha * current.x + (1 - self.alpha) * previous.x,
                y=self.alpha * current.y + (1 - self.alpha) * previous.y,
                z=self.alpha * current.z + (1 - self.alpha) * previous.z,
            )
            for current, previous in zip(landmarks, self._previous, strict=True)
        )
        self._previous = smoothed
        return smoothed

    def reset(self) -> None:
        self._previous = None

