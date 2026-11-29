"""Timer state independent from the UI event loop."""

from dataclasses import dataclass
from time import monotonic


@dataclass
class TimerState:
    duration_seconds: float
    started_at: float
    paused_at: float | None = None
    accumulated_pause_seconds: float = 0.0


class TimerManager:
    def __init__(self) -> None:
        self._timers: dict[str, TimerState] = {}

    def start(self, timer_id: str, duration_seconds: float) -> None:
        self._timers[timer_id] = TimerState(duration_seconds, monotonic())

    def remaining(self, timer_id: str) -> float | None:
        timer = self._timers.get(timer_id)
        if timer is None:
            return None
        now = timer.paused_at if timer.paused_at is not None else monotonic()
        elapsed = now - timer.started_at - timer.accumulated_pause_seconds
        return max(0.0, timer.duration_seconds - elapsed)

    def pause(self, timer_id: str) -> None:
        timer = self._timers.get(timer_id)
        if timer is not None and timer.paused_at is None:
            timer.paused_at = monotonic()

    def resume(self, timer_id: str) -> None:
        timer = self._timers.get(timer_id)
        if timer is not None and timer.paused_at is not None:
            timer.accumulated_pause_seconds += monotonic() - timer.paused_at
            timer.paused_at = None

