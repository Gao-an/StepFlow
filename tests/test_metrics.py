import unittest

from interaction.interaction_manager import MediaPipeInteractionManager
from interaction.metrics import InteractionMetrics
from tests.hand_fixtures import frame, open_palm


class InteractionMetricsTests(unittest.TestCase):
    def test_collects_detection_gesture_and_event_counts(self) -> None:
        manager = MediaPipeInteractionManager()
        metrics = InteractionMetrics()
        for timestamp in (0.0, 0.3, 0.61):
            hand_frame = frame(open_palm(), timestamp)
            result = manager.process(hand_frame)
            metrics.observe(hand_frame, result)

        summary = metrics.summary()
        self.assertEqual(summary["frames"], 3)
        self.assertEqual(summary["frames_with_hands"], 3)
        self.assertEqual(summary["event_counts"]["activate"], 1)
        self.assertEqual(summary["gesture_frames"]["open_palm"], 3)


if __name__ == "__main__":
    unittest.main()
