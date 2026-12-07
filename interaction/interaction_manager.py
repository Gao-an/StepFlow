"""Convert hand frames into deduplicated application interaction events."""

from collections.abc import Iterable
from math import hypot
from time import monotonic

from interaction.activation import CommandGate, GateState
from interaction.air_pointer import AirPointer, PointerPosition
from interaction.config import InteractionConfig
from interaction.dynamic_gestures import (
    DynamicGestureRecognizer,
    HandTrajectory,
    TrajectoryPoint,
)
from interaction.static_gestures import GestureObservation, StaticGestureRecognizer
from models.hand import DetectedHand, HandFrame
from models.interaction import InteractionAction, InteractionEvent, InteractionFeedback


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
    """Recognize gestures and own all activation, deduplication and cooldown.

    The class depends only on frozen HandFrame objects. A vision implementation
    can call process_frame() directly, or an iterable of frames can be supplied
    for independent testing and replay.
    """

    COMMAND_ACTIONS = {
        "swipe_right": InteractionAction.NEXT_STEP,
        "swipe_left": InteractionAction.PREVIOUS_STEP,
        "thumbs_up": InteractionAction.COMPLETE_STEP,
        "fist": InteractionAction.PAUSE_RESUME,
    }

    def __init__(
        self,
        frames: Iterable[HandFrame] | None = None,
        config: InteractionConfig | None = None,
    ) -> None:
        self.config = config or InteractionConfig()
        self.static_gestures = StaticGestureRecognizer(self.config)
        self.dynamic_gestures = DynamicGestureRecognizer(self.config)
        self.gate = CommandGate(
            activation_hold_seconds=self.config.activation_hold_seconds,
            command_window_seconds=self.config.command_window_seconds,
            cooldown_seconds=self.config.command_cooldown_seconds,
        )
        self.pointer = AirPointer(smoothing=self.config.pointer_smoothing)
        self._frames = frames
        self._trajectories: dict[str, HandTrajectory] = {}
        self._active_hand_key: str | None = None
        self._static_command_latch: str | None = None
        self._pinch_latched = False
        self._last_click_at = float("-inf")
        self._last_emitted_pointer: PointerPosition | None = None
        self._activation_anchor: TrajectoryPoint | None = None
        self._feedback = InteractionFeedback()

    @property
    def feedback(self) -> InteractionFeedback:
        return self._feedback

    def _primary_hand(self, frame: HandFrame) -> DetectedHand | None:
        eligible = [
            hand
            for hand in frame.hands
            if hand.confidence >= self.config.min_hand_confidence
        ]
        return max(eligible, key=lambda hand: hand.confidence, default=None)

    def _update_feedback(
        self,
        timestamp: float,
        observation: GestureObservation | None = None,
        pointer: PointerPosition | None = None,
    ) -> None:
        self._feedback = InteractionFeedback(
            gesture_name=observation.name if observation is not None else None,
            confidence=observation.confidence if observation is not None else 0.0,
            gate_state=self.gate.state.value,
            activation_progress=self.gate.activation_progress(timestamp),
            cooldown_remaining_seconds=self.gate.cooldown_remaining(timestamp),
            pointer_position=(pointer.x, pointer.y) if pointer is not None else None,
        )

    def _reset_tracking(self) -> None:
        self._trajectories.clear()
        self._active_hand_key = None
        self._static_command_latch = None
        self._pinch_latched = False
        self._last_emitted_pointer = None
        self._activation_anchor = None
        self.pointer.reset()

    def process_frame(self, frame: HandFrame) -> tuple[InteractionEvent, ...]:
        timestamp = frame.timestamp
        self.gate.update(timestamp)
        hand = self._primary_hand(frame)
        if hand is None:
            self.gate.update_open_palm(False, timestamp)
            self._reset_tracking()
            self._update_feedback(timestamp)
            return ()

        hand_key = hand.handedness
        if hand_key != self._active_hand_key:
            self._trajectories.clear()
            self._active_hand_key = hand_key
            self._static_command_latch = None
            self._pinch_latched = False
            self._last_emitted_pointer = None
            self._activation_anchor = None
            self.pointer.reset()

        events: list[InteractionEvent] = []
        observation = self.static_gestures.recognize(hand)

        index_tip = hand.landmark(8)
        pointer = self.pointer.update(index_tip.x, index_tip.y)
        pointer_moved = (
            self._last_emitted_pointer is None
            or abs(pointer.x - self._last_emitted_pointer.x) >= self.config.pointer_min_delta
            or abs(pointer.y - self._last_emitted_pointer.y) >= self.config.pointer_min_delta
        )
        if pointer_moved:
            events.append(InteractionEvent(
                action=InteractionAction.POINTER_MOVE,
                confidence=hand.confidence,
                timestamp=timestamp,
                source="pointer",
                position=(pointer.x, pointer.y),
            ))
            self._last_emitted_pointer = pointer

        is_pinching = observation is not None and observation.name == "pinch"
        if is_pinching:
            if (
                not self._pinch_latched
                and timestamp - self._last_click_at >= self.config.pinch_click_cooldown_seconds
            ):
                events.append(InteractionEvent(
                    action=InteractionAction.POINTER_CLICK,
                    confidence=observation.confidence,
                    timestamp=timestamp,
                    source="pointer",
                    position=(pointer.x, pointer.y),
                ))
                self._last_click_at = timestamp
            self._pinch_latched = True
        else:
            self._pinch_latched = False

        wrist = hand.landmark(0)
        middle_mcp = hand.landmark(9)
        palm_point = TrajectoryPoint(
            timestamp=timestamp,
            x=(wrist.x + middle_mcp.x) / 2.0,
            y=(wrist.y + middle_mcp.y) / 2.0,
        )

        # A moving open palm is a potential swipe, not a stable activation hold.
        is_open_palm = observation is not None and observation.name == "open_palm"
        stable_open_palm = False
        if is_open_palm:
            if self._activation_anchor is None:
                self._activation_anchor = palm_point
                stable_open_palm = True
            else:
                movement = hypot(
                    palm_point.x - self._activation_anchor.x,
                    palm_point.y - self._activation_anchor.y,
                )
                if movement > self.config.activation_position_tolerance:
                    self._activation_anchor = palm_point
                else:
                    stable_open_palm = True
        else:
            self._activation_anchor = None

        just_activated = self.gate.update_open_palm(stable_open_palm, timestamp)
        if just_activated:
            events.append(InteractionEvent(
                action=InteractionAction.ACTIVATE,
                confidence=observation.confidence,
                timestamp=timestamp,
                source="gesture",
            ))

        if self._static_command_latch is not None:
            if observation is None or observation.name != self._static_command_latch:
                self._static_command_latch = None

        trajectory = self._trajectories.setdefault(
            hand_key,
            HandTrajectory(max_points=self.config.trajectory_max_points),
        )
        trajectory.append(palm_point)
        dynamic_observation = self.dynamic_gestures.recognize_observation(trajectory)
        if dynamic_observation is not None:
            dynamic_observation = GestureObservation(
                dynamic_observation.name,
                dynamic_observation.confidence * hand.confidence,
            )

        command = dynamic_observation
        if command is None and observation is not None:
            if observation.name in ("thumbs_up", "fist"):
                command = observation

        if command is not None:
            can_emit = (
                self.gate.state is GateState.ACTIVE
                and not just_activated
                and command.confidence >= self.config.min_command_confidence
                and command.name != self._static_command_latch
            )
            if can_emit:
                events.append(InteractionEvent(
                    action=self.COMMAND_ACTIONS[command.name],
                    confidence=command.confidence,
                    timestamp=timestamp,
                    source="gesture",
                ))
                self.gate.consume_command(timestamp)
                if command.name in ("thumbs_up", "fist"):
                    self._static_command_latch = command.name
            if dynamic_observation is not None:
                # A recognized trajectory is consumed whether accepted or gated.
                trajectory.clear()

        feedback_observation = dynamic_observation or observation
        self._update_feedback(timestamp, feedback_observation, pointer)
        return tuple(events)

    def events(self) -> Iterable[InteractionEvent]:
        if self._frames is None:
            return
        for frame in self._frames:
            yield from self.process_frame(frame)
