import unittest

from interaction.interaction_manager import MediaPipeInteractionManager
from models.hand import HandFrame
from models.interaction import InteractionAction
from tests.hand_fixtures import fist, frame, open_palm, thumbs_up


class InteractionManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = MediaPipeInteractionManager()

    def activate(self) -> None:
        first = self.manager.process(frame(open_palm(), 0.0))
        middle = self.manager.process(frame(open_palm(), 0.3))
        activated = self.manager.process(frame(open_palm(), 0.61))
        self.assertEqual(first.feedback.gate_state, "activating")
        self.assertFalse(middle.events)
        self.assertEqual(activated.events[0].action, InteractionAction.ACTIVATE)

    def test_open_palm_hold_activates_once(self) -> None:
        self.activate()
        result = self.manager.process(frame(open_palm(), 0.7))
        actions = [event.action for event in result.events]
        self.assertNotIn(InteractionAction.ACTIVATE, actions)

    def test_right_swipe_emits_next_step_then_cooldown(self) -> None:
        self.activate()
        results = [
            self.manager.process(frame(open_palm(offset_x=offset), timestamp))
            for offset, timestamp in ((0.00, 0.70), (0.08, 0.82), (0.16, 0.94), (0.25, 1.06))
        ]
        actions = [event.action for result in results for event in result.events]
        self.assertIn(InteractionAction.NEXT_STEP, actions)
        self.assertEqual(results[-1].feedback.gate_state, "cooldown")

        repeated = self.manager.process(frame(open_palm(offset_x=0.35), 1.18))
        self.assertFalse(repeated.events)

    def test_thumbs_up_must_be_held_before_completion(self) -> None:
        self.activate()
        first = self.manager.process(frame(thumbs_up(), 0.70))
        second = self.manager.process(frame(thumbs_up(), 1.01))
        self.assertNotIn(
            InteractionAction.COMPLETE_STEP,
            [event.action for event in first.events],
        )
        self.assertEqual(second.events[0].action, InteractionAction.COMPLETE_STEP)

    def test_second_command_does_not_require_reactivation(self) -> None:
        self.activate()
        self.manager.process(frame(thumbs_up(), 0.70))
        completed = self.manager.process(frame(thumbs_up(), 1.01))
        self.assertEqual(completed.events[0].action, InteractionAction.COMPLETE_STEP)

        # Release the previous static gesture during cooldown, wait until the
        # gate returns to ACTIVE, then issue a different command.
        self.manager.process(frame(open_palm(), 1.20))
        active_again = self.manager.process(frame(fist(), 1.82))
        paused = self.manager.process(frame(fist(), 2.13))
        self.assertEqual(active_again.feedback.gate_state, "active")
        self.assertEqual(paused.events[0].action, InteractionAction.PAUSE_RESUME)

    def test_held_static_gesture_cannot_repeat_after_cooldown(self) -> None:
        self.activate()
        self.manager.process(frame(thumbs_up(), 0.70))
        completed = self.manager.process(frame(thumbs_up(), 1.01))
        self.assertEqual(completed.events[0].action, InteractionAction.COMPLETE_STEP)

        during_cooldown = self.manager.process(frame(thumbs_up(), 1.40))
        after_cooldown = self.manager.process(frame(thumbs_up(), 1.90))
        still_held = self.manager.process(frame(thumbs_up(), 2.30))
        actions = [
            event.action
            for result in (during_cooldown, after_cooldown, still_held)
            for event in result.events
        ]
        self.assertNotIn(InteractionAction.COMPLETE_STEP, actions)

    def test_session_expires_without_commands(self) -> None:
        self.activate()
        expired = self.manager.process(frame(None, 8.70))
        self.assertEqual(expired.feedback.gate_state, "idle")

    def test_two_hands_emit_continuous_zoom_without_cooldown(self) -> None:
        self.activate()
        baseline = HandFrame(
            0.70,
            (open_palm(offset_x=-0.10), open_palm(offset_x=0.10)),
            1280,
            720,
        )
        expanded = HandFrame(
            0.90,
            (open_palm(offset_x=-0.17), open_palm(offset_x=0.17)),
            1280,
            720,
        )
        self.assertFalse(self.manager.process(baseline).events)
        result = self.manager.process(expanded)
        self.assertEqual(result.events[0].action, InteractionAction.ZOOM_IMAGE)
        self.assertGreater(result.events[0].value, 1.0)
        self.assertEqual(result.feedback.gate_state, "active")

    def test_low_confidence_hand_is_ignored(self) -> None:
        result = self.manager.process(frame(open_palm(confidence=0.2), 0.0))
        self.assertFalse(result.events)
        self.assertEqual(result.feedback.gate_state, "idle")


if __name__ == "__main__":
    unittest.main()
