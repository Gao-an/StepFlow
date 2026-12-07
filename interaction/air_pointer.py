"""Map and smooth a normalized fingertip coordinate for an application viewport."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PointerPosition:
    x: float
    y: float


class AirPointer:
    def __init__(
        self,
        smoothing: float = 0.35,
        work_area: tuple[float, float, float, float] | None = None,
    ) -> None:
        if not 0.0 < smoothing <= 1.0:
            raise ValueError("smoothing must be in (0, 1]")
        if work_area is not None:
            left, top, right, bottom = work_area
            if not left < right or not top < bottom:
                raise ValueError("work_area must be (left, top, right, bottom)")
        self.smoothing = smoothing
        self.work_area = work_area
        self._previous: PointerPosition | None = None

    def update(self, x: float, y: float) -> PointerPosition:
        if self.work_area is not None:
            left, top, right, bottom = self.work_area
            x = (x - left) / (right - left)
            y = (y - top) / (bottom - top)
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
