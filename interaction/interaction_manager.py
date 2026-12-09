"""Convert hand frames into stable application interaction events."""

from collections.abc import Iterable
from dataclasses import dataclass
from time import monotonic

from interaction.activation import CommandGate, GateState
from interaction.air_pointer import AirPointer
from interaction.dynamic_gestures import (
    DynamicGestureConfig,
    DynamicGestureRecognizer,
    HandTrajectory,
    TrajectoryPoint,
)
from interaction.static_gestures import StaticGestureConfig, StaticGestureRecognizer
from interaction.two_hand_zoom import TwoHandZoomRecognizer
from models.hand import DetectedHand, HandFrame
from models.interaction import (
    InteractionAction,
    InteractionEvent,
    InteractionFeedback,
)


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


@dataclass(frozen=True)
class InteractionResult:
    events: tuple[InteractionEvent, ...]
    feedback: InteractionFeedback


@dataclass(frozen=True)
class InteractionManagerConfig:
    min_hand_confidence: float = 0.60
    activation_hold_seconds: float = 0.60
    command_window_seconds: float = 8.0
    cooldown_seconds: float = 0.80
    static_command_hold_seconds: float = 0.30
    pinch_ratio_threshold: float = 0.38
    swipe_min_distance: float = 0.14
    pointer_smoothing: float = 0.35


STATIC_ACTIONS = {
    "thumbs_up": InteractionAction.COMPLETE_STEP,
    "fist": InteractionAction.PAUSE_RESUME,
    "pinch": InteractionAction.POINTER_CLICK,
}

DYNAMIC_ACTIONS = {
    "swipe_right": InteractionAction.NEXT_STEP,
    "swipe_left": InteractionAction.PREVIOUS_STEP,
}


class MediaPipeInteractionManager:
    """Stateful member-two pipeline.

    Call :meth:`process` once for every ``HandFrame``. The manager owns gesture
    history, activation, deduplication and cooldown; downstream modules receive
    only confirmed one-shot events.
    """

    def __init__(self, config: InteractionManagerConfig | None = None) -> None:
        self.config = config or InteractionManagerConfig()
        self.static = StaticGestureRecognizer(
            StaticGestureConfig(pinch_ratio_threshold=self.config.pinch_ratio_threshold)
        )
        self.dynamic = DynamicGestureRecognizer(
            DynamicGestureConfig(min_distance=self.config.swipe_min_distance)
        )
        self.gate = CommandGate(
            activation_hold_seconds=self.config.activation_hold_seconds,
            command_window_seconds=self.config.command_window_seconds,
            cooldown_seconds=self.config.cooldown_seconds,
        )
        self.pointer = AirPointer(self.config.pointer_smoothing)
        self.zoom = TwoHandZoomRecognizer()
        self.trajectory = HandTrajectory()
        self._candidate_name: str | None = None
        self._candidate_started_at = 0.0
        self._blocked_static_gesture: str | None = None

    def process(self, frame: HandFrame) -> InteractionResult:
        timestamp = frame.timestamp
        self.gate.update(timestamp)
        hands = self._eligible_hands(frame)
        if not hands:
            self.gate.observe_activation(False, timestamp)
            self.pointer.reset()
            self.zoom.reset()
            self.trajectory.clear()
            self._reset_candidate()
            self._blocked_static_gesture = None
            return self._result((), timestamp, None, 0.0, None)

        hand = hands[0]
        static_observation = self.static.recognize(hand)
        gesture_name = static_observation.name if static_observation else None
        gesture_confidence = static_observation.confidence if static_observation else 0.0
        if (
            self._blocked_static_gesture is not None
            and gesture_name != self._blocked_static_gesture
        ):
            self._blocked_static_gesture = None

        activated = self.gate.observe_activation(gesture_name == "open_palm", timestamp)
        if activated:
            self.trajectory.clear()
            self._reset_candidate()
            event = InteractionEvent(
                action=InteractionAction.ACTIVATE,
                confidence=gesture_confidence,
                timestamp=timestamp,
                source="gesture",
            )
            return self._result((event,), timestamp, gesture_name, gesture_confidence, None)

        pointer_position: tuple[float, float] | None = None
        if self.gate.state is GateState.ACTIVE:
            if len(hands) >= 2:
                self.pointer.reset()
                self.trajectory.clear()
                self._reset_candidate()
                zoom = self.zoom.update(hands[0], hands[1])
                if zoom is not None:
                    self.gate.touch(timestamp)
                    event = InteractionEvent(
                        action=InteractionAction.ZOOM_IMAGE,
                        confidence=zoom.confidence,
                        timestamp=timestamp,
                        source="two_hand",
                        position=zoom.center,
                        value=zoom.scale_factor,
                    )
                    return self._result(
                        (event,),
                        timestamp,
                        "two_hand_zoom",
                        zoom.confidence,
                        zoom.center,
                    )
                return self._result(
                    (),
                    timestamp,
                    "two_hand_zoom",
                    min(hands[0].confidence, hands[1].confidence),
                    None,
                )

            self.zoom.reset()
            hand = hands[0]
            index_tip = hand.landmark(8)
            pointer = self.pointer.update(index_tip.x, index_tip.y)
            pointer_position = (pointer.x, pointer.y)

            palm_indexes = (0, 5, 9, 13, 17)
            palm_x = sum(hand.landmark(index).x for index in palm_indexes) / len(
                palm_indexes
            )
            palm_y = sum(hand.landmark(index).y for index in palm_indexes) / len(
                palm_indexes
            )
            self.trajectory.discard_before(
                timestamp - self.dynamic.config.max_duration_seconds
            )
            self.trajectory.append(
                TrajectoryPoint(timestamp, palm_x, palm_y)
            )

            dynamic_observation = self.dynamic.recognize(self.trajectory)
            if dynamic_observation is not None:
                action = DYNAMIC_ACTIONS[dynamic_observation.name]
                event = self._command_event(
                    action,
                    dynamic_observation.confidence,
                    timestamp,
                )
                return self._result(
                    (event,),
                    timestamp,
                    dynamic_observation.name,
                    dynamic_observation.confidence,
                    pointer_position,
                )

            static_event = self._confirmed_static_event(
                gesture_name, gesture_confidence, timestamp, pointer_position
            )
            events: tuple[InteractionEvent, ...]
            if static_event is not None:
                events = (static_event,)
            else:
                events = (
                    InteractionEvent(
                        action=InteractionAction.POINTER_MOVE,
                        confidence=hand.confidence,
                        timestamp=timestamp,
                        source="pointer",
                        position=pointer_position,
                    ),
                )
            return self._result(
                events,
                timestamp,
                gesture_name,
                gesture_confidence,
                pointer_position,
            )

        self.trajectory.clear()
        self.zoom.reset()
        self._reset_candidate()
        return self._result(
            (), timestamp, gesture_name, gesture_confidence, pointer_position
        )

    def reset(self, timestamp: float = 0.0) -> None:
        self.gate.reset(timestamp)
        self.pointer.reset()
        self.zoom.reset()
        self.trajectory.clear()
        self._reset_candidate()
        self._blocked_static_gesture = None

    def _eligible_hands(self, frame: HandFrame) -> tuple[DetectedHand, ...]:
        eligible = [
            hand
            for hand in frame.hands
            if hand.confidence >= self.config.min_hand_confidence
        ]
        return tuple(sorted(eligible, key=lambda hand: hand.confidence, reverse=True))

    def _confirmed_static_event(
        self,
        gesture_name: str | None,
        confidence: float,
        timestamp: float,
        pointer_position: tuple[float, float] | None,
    ) -> InteractionEvent | None:
        if gesture_name not in STATIC_ACTIONS:
            self._reset_candidate()
            return None
        if gesture_name == self._blocked_static_gesture:
            self._reset_candidate()
            return None
        if gesture_name != self._candidate_name:
            self._candidate_name = gesture_name
            self._candidate_started_at = timestamp
            return None
        if timestamp - self._candidate_started_at < self.config.static_command_hold_seconds:
            return None

        action = STATIC_ACTIONS[gesture_name]
        position = pointer_position if action is InteractionAction.POINTER_CLICK else None
        self._blocked_static_gesture = gesture_name
        return self._command_event(action, confidence, timestamp, position=position)

    def _command_event(
        self,
        action: InteractionAction,
        confidence: float,
        timestamp: float,
        *,
        position: tuple[float, float] | None = None,
    ) -> InteractionEvent:
        self.gate.consume_command(timestamp)
        self.trajectory.clear()
        self._reset_candidate()
        return InteractionEvent(
            action=action,
            confidence=confidence,
            timestamp=timestamp,
            source="pointer" if action is InteractionAction.POINTER_CLICK else "gesture",
            position=position,
        )

    def _result(
        self,
        events: tuple[InteractionEvent, ...],
        timestamp: float,
        gesture_name: str | None,
        confidence: float,
        pointer_position: tuple[float, float] | None,
    ) -> InteractionResult:
        return InteractionResult(
            events=events,
            feedback=InteractionFeedback(
                gesture_name=gesture_name,
                confidence=confidence,
                gate_state=self.gate.state.value,
                activation_progress=self.gate.activation_progress(timestamp),
                cooldown_remaining_seconds=self.gate.cooldown_remaining(timestamp),
                pointer_position=pointer_position,
            ),
        )

    def _reset_candidate(self) -> None:
        self._candidate_name = None
        self._candidate_started_at = 0.0
