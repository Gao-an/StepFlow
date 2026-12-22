"""Timer state independent from the UI event loop.

计时支持注入时钟（默认 monotonic），便于测试与进度恢复；
到时判断由引擎轮询完成，不依赖线程。
"""

from dataclasses import dataclass
from time import monotonic
from typing import Callable


@dataclass
class TimerState:
    duration_seconds: float
    started_at: float
    paused_at: float | None = None
    accumulated_pause_seconds: float = 0.0


class TimerManager:
    def __init__(self, time_func: Callable[[], float] = monotonic) -> None:
        self._time_func = time_func
        self._timers: dict[str, TimerState] = {}

    def start(self, timer_id: str, duration_seconds: float) -> None:
        self._timers[timer_id] = TimerState(duration_seconds, self._time_func())

    def remaining(self, timer_id: str) -> float | None:
        timer = self._timers.get(timer_id)
        if timer is None:
            return None
        now = timer.paused_at if timer.paused_at is not None else self._time_func()
        elapsed = now - timer.started_at - timer.accumulated_pause_seconds
        return max(0.0, timer.duration_seconds - elapsed)

    def pause(self, timer_id: str) -> None:
        timer = self._timers.get(timer_id)
        if timer is not None and timer.paused_at is None:
            timer.paused_at = self._time_func()

    def resume(self, timer_id: str) -> None:
        timer = self._timers.get(timer_id)
        if timer is not None and timer.paused_at is not None:
            timer.accumulated_pause_seconds += self._time_func() - timer.paused_at
            timer.paused_at = None

    def active(self, timer_id: str) -> bool:
        """该步骤是否已经建立过计时。"""
        return timer_id in self._timers

    def expired(self, timer_id: str) -> bool:
        """计时是否已建立且归零。"""
        timer = self._timers.get(timer_id)
        if timer is None:
            return False
        return self.remaining(timer_id) <= 0.0

    def discard(self, timer_id: str) -> None:
        """移除计时状态（重新开始时使用）。"""
        self._timers.pop(timer_id, None)

    def restore(self, timer_id: str, duration_seconds: float, remaining: float) -> None:
        """恢复已保存的计时，处于暂停状态；关闭程序期间不倒扣时间。

        用"已流逝时间锚点"表达剩余量：started_at = 现在 - 已流逝，
        暂停期间 elapsed 恒为已流逝值，恢复倒计时后从剩余量继续递减。
        """
        duration = float(duration_seconds)
        remaining = max(0.0, min(float(remaining), duration))
        consumed = duration - remaining
        now = self._time_func()
        self._timers[timer_id] = TimerState(
            duration_seconds=duration,
            started_at=now - consumed,
            paused_at=now,
        )
