"""Events emitted by MediaPipe interaction modules."""

from dataclasses import dataclass
from enum import Enum
from typing import Literal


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
    ZOOM_IMAGE = "zoom_image"
    CANCEL = "cancel"


@dataclass(frozen=True)
class InteractionEvent:
    action: InteractionAction
    confidence: float
    timestamp: float
    source: str
    position: tuple[float, float] | None = None
    value: float | str | None = None

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("InteractionEvent.confidence must be between 0 and 1")
        if self.position is not None and not all(
            0.0 <= coordinate <= 1.0 for coordinate in self.position
        ):
            raise ValueError("InteractionEvent.position must use normalized coordinates")


@dataclass(frozen=True)
class InteractionFeedback:
    """Latest recognition state displayed by the UI; it is not a command."""

    gesture_name: str | None = None
    confidence: float = 0.0
    gate_state: Literal["idle", "activating", "active", "cooldown"] = "idle"
    activation_progress: float = 0.0
    cooldown_remaining_seconds: float = 0.0
    pointer_position: tuple[float, float] | None = None

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("InteractionFeedback.confidence must be between 0 and 1")
        if not 0.0 <= self.activation_progress <= 1.0:
            raise ValueError("activation_progress must be between 0 and 1")
        if self.cooldown_remaining_seconds < 0.0:
            raise ValueError("cooldown_remaining_seconds cannot be negative")

