"""Dependency-free unit and integration tests for member 2 (interaction)."""

from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from interaction.activation import CommandGate, GateState
from interaction.air_pointer import AirPointer
from interaction.config import InteractionConfig
from interaction.dynamic_gestures import (
    DynamicGestureRecognizer,
    HandTrajectory,
    TrajectoryPoint,
)
from interaction.interaction_manager import MediaPipeInteractionManager
from interaction.static_gestures import StaticGestureRecognizer
from interaction.synthetic import hold_frames, make_frame, make_hand, wave_frames
from models.hand import HandFrame
from models.interaction import InteractionAction
from workflow.timer_manager import TimerManager
from workflow.workflow_engine import WorkflowEngine
from workflow.workflow_loader import load_workflow


def test_config(**overrides: float) -> InteractionConfig:
    parameters = {
        "activation_hold_seconds": 0.30,
        "command_window_seconds": 2.0,
        "command_cooldown_seconds": 0.50,
        "pointer_min_delta": 0.0,
    }
    parameters.update(overrides)
    return InteractionConfig(**parameters)


def process_all(
    manager: MediaPipeInteractionManager, frames: list[HandFrame]
) -> list[InteractionAction]:
    return [
        event.action
        for frame in frames
        for event in manager.process_frame(frame)
    ]


def activate(manager: MediaPipeInteractionManager, start: float = 0.0) -> None:
    actions = process_all(
        manager,
        hold_frames("open_palm", start_time=start, duration=0.30),
    )
    if InteractionAction.ACTIVATE not in actions:
        raise AssertionError("test setup failed to activate command mode")


def make_trajectory(
    delta_x: float,
    duration: float,
    *,
    delta_y: float = 0.0,
    steps: int = 6,
) -> HandTrajectory:
    trajectory = HandTrajectory(max_points=30)
    for index in range(steps):
        fraction = index / (steps - 1)
        trajectory.append(TrajectoryPoint(
            timestamp=fraction * duration,
            x=0.2 + delta_x * fraction,
            y=0.5 + delta_y * fraction,
        ))
    return trajectory


class StaticGestureTests(unittest.TestCase):
    def test_recognizes_all_required_static_gestures(self) -> None:
        recognizer = StaticGestureRecognizer()
        for gesture in ("open_palm", "fist", "thumbs_up", "pinch"):
            with self.subTest(gesture=gesture):
                observation = recognizer.recognize(make_hand(gesture))
                self.assertIsNotNone(observation)
                self.assertEqual(observation.name, gesture)
                self.assertGreater(observation.confidence, 0.0)
                self.assertLessEqual(observation.confidence, 1.0)

    def test_left_hand_uses_the_same_geometry(self) -> None:
        recognizer = StaticGestureRecognizer()
        for gesture in ("open_palm", "fist", "thumbs_up", "pinch"):
            with self.subTest(gesture=gesture):
                observation = recognizer.recognize(make_hand(gesture, handedness="left"))
                self.assertEqual(observation.name, gesture)

    def test_fist_is_not_misclassified_as_pinch(self) -> None:
        observation = StaticGestureRecognizer().recognize(make_hand("fist"))
        self.assertEqual(observation.name, "fist")
        self.assertNotEqual(observation.name, "pinch")


class DynamicGestureTests(unittest.TestCase):
    def test_left_and_right_swipes_at_different_speeds(self) -> None:
        recognizer = DynamicGestureRecognizer()
        cases = (
            ("swipe_right", 0.30, 0.25),
            ("swipe_right", 0.24, 0.90),
            ("swipe_left", -0.30, 0.30),
            ("swipe_left", -0.24, 1.00),
        )
        for name, distance, duration in cases:
            with self.subTest(name=name, duration=duration):
                observation = recognizer.recognize_observation(
                    make_trajectory(distance, duration)
                )
                self.assertIsNotNone(observation)
                self.assertEqual(observation.name, name)

    def test_stationary_hand_is_not_a_swipe(self) -> None:
        trajectory = make_trajectory(0.0, 0.5)
        self.assertIsNone(DynamicGestureRecognizer().recognize(trajectory))

    def test_short_distance_is_not_a_swipe(self) -> None:
        trajectory = make_trajectory(0.10, 0.3)
        self.assertIsNone(DynamicGestureRecognizer().recognize(trajectory))

    def test_vertical_movement_is_not_a_horizontal_swipe(self) -> None:
        trajectory = make_trajectory(0.25, 0.4, delta_y=0.30)
        self.assertIsNone(DynamicGestureRecognizer().recognize(trajectory))

    def test_backtracking_trajectory_is_rejected(self) -> None:
        trajectory = HandTrajectory()
        for index, x in enumerate((0.1, 0.3, 0.1, 0.3, 0.1, 0.12)):
            trajectory.append(TrajectoryPoint(index * 0.08, x, 0.5))
        self.assertIsNone(DynamicGestureRecognizer().recognize(trajectory))

    def test_backwards_timestamp_resets_trajectory(self) -> None:
        trajectory = HandTrajectory()
        trajectory.append(TrajectoryPoint(2.0, 0.4, 0.5))
        trajectory.append(TrajectoryPoint(1.0, 0.3, 0.5))
        self.assertEqual(len(trajectory.points), 1)
        self.assertEqual(trajectory.points[0].timestamp, 1.0)


class CommandGateTests(unittest.TestCase):
    def test_open_palm_must_be_held(self) -> None:
        gate = CommandGate(activation_hold_seconds=0.3)
        self.assertFalse(gate.update_open_palm(True, 0.0))
        self.assertFalse(gate.update_open_palm(True, 0.2))
        self.assertTrue(gate.update_open_palm(True, 0.3))
        self.assertEqual(gate.state, GateState.ACTIVE)
        self.assertFalse(gate.update_open_palm(True, 0.4))

    def test_release_resets_an_incomplete_hold(self) -> None:
        gate = CommandGate(activation_hold_seconds=0.3)
        gate.update_open_palm(True, 0.0)
        gate.update_open_palm(False, 0.2)
        self.assertFalse(gate.update_open_palm(True, 0.3))
        self.assertTrue(gate.update_open_palm(True, 0.6))

    def test_command_window_and_cooldown_expire(self) -> None:
        gate = CommandGate(
            activation_hold_seconds=0.3,
            command_window_seconds=1.0,
            cooldown_seconds=0.5,
        )
        gate.activate(0.0)
        gate.consume_command(0.2)
        self.assertEqual(gate.state, GateState.COOLDOWN)
        self.assertAlmostEqual(gate.cooldown_remaining(0.4), 0.3)
        self.assertEqual(gate.update(0.7), GateState.IDLE)
        gate.activate(1.0)
        self.assertEqual(gate.update(2.0), GateState.IDLE)


class InteractionManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = MediaPipeInteractionManager(config=test_config())

    def test_open_palm_activation_is_emitted_only_once(self) -> None:
        actions = process_all(
            self.manager,
            hold_frames("open_palm", start_time=0.0, duration=0.8),
        )
        self.assertEqual(actions.count(InteractionAction.ACTIVATE), 1)

    def test_moving_open_palm_does_not_activate_during_swipe(self) -> None:
        actions = process_all(
            self.manager,
            wave_frames("right", start_time=0.0, duration=0.4),
        )
        self.assertNotIn(InteractionAction.ACTIVATE, actions)
        self.assertNotIn(InteractionAction.NEXT_STEP, actions)

    def test_inactive_swipe_cannot_change_a_step(self) -> None:
        actions = process_all(
            self.manager,
            wave_frames("right", start_time=0.0),
        )
        self.assertNotIn(InteractionAction.NEXT_STEP, actions)
        self.assertNotIn(InteractionAction.PREVIOUS_STEP, actions)

    def test_right_swipe_emits_once_then_enters_cooldown(self) -> None:
        activate(self.manager)
        first_actions = process_all(
            self.manager,
            wave_frames("right", start_time=0.5),
        )
        self.assertEqual(first_actions.count(InteractionAction.NEXT_STEP), 1)
        self.assertEqual(self.manager.feedback.gate_state, "cooldown")
        self.assertGreater(self.manager.feedback.cooldown_remaining_seconds, 0.0)

        second_actions = process_all(
            self.manager,
            wave_frames("right", start_time=1.0),
        )
        self.assertNotIn(InteractionAction.NEXT_STEP, second_actions)

    def test_left_swipe_maps_to_previous_step(self) -> None:
        activate(self.manager)
        actions = process_all(self.manager, wave_frames("left", start_time=0.5))
        self.assertIn(InteractionAction.PREVIOUS_STEP, actions)
        self.assertNotIn(InteractionAction.NEXT_STEP, actions)

    def test_sustained_thumbs_up_completes_only_once(self) -> None:
        activate(self.manager)
        actions = process_all(
            self.manager,
            hold_frames("thumbs_up", start_time=0.5, duration=0.8),
        )
        self.assertEqual(actions.count(InteractionAction.COMPLETE_STEP), 1)

    def test_sustained_fist_pauses_only_once(self) -> None:
        activate(self.manager)
        actions = process_all(
            self.manager,
            hold_frames("fist", start_time=0.5, duration=0.8),
        )
        self.assertEqual(actions.count(InteractionAction.PAUSE_RESUME), 1)

    def test_no_hand_resets_hold_and_pointer_tracking(self) -> None:
        process_all(
            self.manager,
            hold_frames("open_palm", start_time=0.0, duration=0.2),
        )
        self.assertEqual(self.manager.process_frame(HandFrame(timestamp=0.25)), ())
        actions = process_all(
            self.manager,
            hold_frames("open_palm", start_time=0.4, duration=0.3),
        )
        self.assertEqual(actions.count(InteractionAction.ACTIVATE), 1)
        self.assertEqual(self.manager.feedback.activation_progress, 1.0)

    def test_low_confidence_hand_is_ignored(self) -> None:
        events = self.manager.process_frame(make_frame("open_palm", 0.0, confidence=0.3))
        self.assertEqual(events, ())
        self.assertIsNone(self.manager.feedback.gesture_name)

    def test_highest_confidence_hand_is_selected(self) -> None:
        frame = HandFrame(timestamp=0.0, hands=(
            make_hand("open_palm", confidence=0.65),
            make_hand("fist", confidence=0.95),
        ))
        self.manager.process_frame(frame)
        self.assertEqual(self.manager.feedback.gesture_name, "fist")

    def test_sustained_pinch_clicks_once_until_release(self) -> None:
        actions = process_all(
            self.manager,
            hold_frames("pinch", start_time=0.0, duration=1.0),
        )
        self.assertEqual(actions.count(InteractionAction.POINTER_CLICK), 1)

    def test_pinch_can_click_again_after_release(self) -> None:
        process_all(
            self.manager,
            hold_frames("pinch", start_time=0.0, duration=0.2),
        )
        self.manager.process_frame(HandFrame(timestamp=0.3))
        actions = process_all(
            self.manager,
            hold_frames("pinch", start_time=0.5, duration=0.2),
        )
        self.assertEqual(actions.count(InteractionAction.POINTER_CLICK), 1)
        for frame in hold_frames("pinch", start_time=1.0, duration=0.0):
            for event in self.manager.process_frame(frame):
                if event.position is not None:
                    self.assertTrue(all(0.0 <= value <= 1.0 for value in event.position))

    def test_frame_iterable_can_drive_events(self) -> None:
        manager = MediaPipeInteractionManager(
            frames=hold_frames("open_palm", start_time=0.0, duration=0.3),
            config=test_config(),
        )
        actions = [event.action for event in manager.events()]
        self.assertEqual(actions.count(InteractionAction.ACTIVATE), 1)

    def test_generated_event_feeds_real_workflow_without_ui(self) -> None:
        activate(self.manager)
        actions = process_all(self.manager, wave_frames("right", start_time=0.5))
        self.assertIn(InteractionAction.NEXT_STEP, actions)

        # Replay the same frames and pass actual event objects to member 3's API.
        manager = MediaPipeInteractionManager(config=test_config())
        frames = hold_frames("open_palm", start_time=0.0, duration=0.3)
        frames += wave_frames("right", start_time=0.5)
        events = [event for frame in frames for event in manager.process_frame(frame)]
        workflow = load_workflow(
            PROJECT_ROOT / "resources" / "workflows" / "assembly_demo.json"
        )
        engine = WorkflowEngine(workflow, TimerManager())
        for event in events:
            engine.handle(event)
        self.assertEqual(engine.state().current_step_index, 1)


class AirPointerTests(unittest.TestCase):
    def test_pointer_is_clamped_and_smoothed(self) -> None:
        pointer = AirPointer(smoothing=0.5)
        first = pointer.update(0.2, 0.2)
        second = pointer.update(0.8, 1.2)
        self.assertEqual((first.x, first.y), (0.2, 0.2))
        self.assertAlmostEqual(second.x, 0.5)
        self.assertAlmostEqual(second.y, 0.6)

    def test_work_area_is_mapped_to_normalized_coordinates(self) -> None:
        pointer = AirPointer(smoothing=1.0, work_area=(0.2, 0.1, 0.8, 0.9))
        centre = pointer.update(0.5, 0.5)
        self.assertAlmostEqual(centre.x, 0.5)
        self.assertAlmostEqual(centre.y, 0.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
