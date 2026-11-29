"""Events emitted by MediaPipe interaction modules."""

from dataclasses import dataclass
from enum import Enum


class InteractionAction(str, Enum):
    ACTIVATE = "activate"
    NEXT_STEP = "next_step"
    PREVIOUS_STEP = "previous_step"
    COMPLETE_STEP = "complete_step"
    PAUSE_RESUME = "pause_resume"
    START_TIMER = "start_timer"
    READ_STEP = "read_step"
    POINTER_MOVE = "pointer_move"
    POINTER_CLICK = "pointer_click"
    CANCEL = "cancel"


@dataclass(frozen=True)
class InteractionEvent:
    action: InteractionAction
    confidence: float
    timestamp: float
    source: str
    position: tuple[float, float] | None = None
    value: float | str | None = None

