"""Normalize gesture observations into application interaction events."""

from collections.abc import Iterable
from time import monotonic

from models.interaction import InteractionAction, InteractionEvent


class InteractionSource:
    def events(self) -> Iterable[InteractionEvent]:
        raise NotImplementedError


class DemoInteractionSource(InteractionSource):
    """Development source that lets workflow and UI work without a camera."""

    def events(self) -> Iterable[InteractionEvent]:
        actions = (
            InteractionAction.ACTIVATE,
            InteractionAction.NEXT_STEP,
            InteractionAction.COMPLETE_STEP,
            InteractionAction.PAUSE_RESUME,
            InteractionAction.PAUSE_RESUME,
        )
        for action in actions:
            yield InteractionEvent(
                action=action,
                confidence=1.0,
                timestamp=monotonic(),
                source="demo",
            )


class MediaPipeInteractionManager(InteractionSource):
    """Integration point for detector, gesture recognizers and command gate."""

    def events(self) -> Iterable[InteractionEvent]:
        raise NotImplementedError("Connect MediaPipe hand frames to interactions")

