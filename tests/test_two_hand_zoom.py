import unittest

from interaction.two_hand_zoom import TwoHandZoomRecognizer
from tests.hand_fixtures import open_palm


class TwoHandZoomRecognizerTests(unittest.TestCase):
    def test_moving_hands_apart_emits_zoom_in(self) -> None:
        recognizer = TwoHandZoomRecognizer()
        self.assertIsNone(
            recognizer.update(open_palm(offset_x=-0.10), open_palm(offset_x=0.10))
        )
        result = recognizer.update(
            open_palm(offset_x=-0.17), open_palm(offset_x=0.17)
        )
        self.assertIsNotNone(result)
        self.assertGreater(result.scale_factor, 1.0)

    def test_moving_hands_together_emits_zoom_out(self) -> None:
        recognizer = TwoHandZoomRecognizer()
        recognizer.update(open_palm(offset_x=-0.20), open_palm(offset_x=0.20))
        result = recognizer.update(
            open_palm(offset_x=-0.11), open_palm(offset_x=0.11)
        )
        self.assertIsNotNone(result)
        self.assertLess(result.scale_factor, 1.0)

    def test_small_jitter_does_not_emit_zoom(self) -> None:
        recognizer = TwoHandZoomRecognizer()
        recognizer.update(open_palm(offset_x=-0.15), open_palm(offset_x=0.15))
        result = recognizer.update(
            open_palm(offset_x=-0.151), open_palm(offset_x=0.151)
        )
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
