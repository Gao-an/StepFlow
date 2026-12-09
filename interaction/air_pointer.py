"""Map a normalized fingertip coordinate to an application viewport."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PointerPosition:
    x: float
    y: float


class AirPointer:
    def __init__(self, smoothing: float = 0.35) -> None:
        if not 0.0 < smoothing <= 1.0:
            raise ValueError("smoothing must be in (0, 1]")
        self.smoothing = smoothing
        self._previous: PointerPosition | None = None

    def update(self, x: float, y: float) -> PointerPosition:
        x = max(0.0, min(1.0, x))
        y = max(0.0, min(1.0, y))
        current = PointerPosition(x, y)
        if self._previous is None:
            self._previous = current
            return current
        output = PointerPosition(
            self.smoothing * x + (1 - self.smoothing) * self._previous.x,
            self.smoothing * y + (1 - self.smoothing) * self._previous.y,
        )
        self._previous = output
        return output

    def reset(self) -> None:
        self._previous = None

