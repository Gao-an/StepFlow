import unittest

from interaction.static_gestures import StaticGestureRecognizer
from tests.hand_fixtures import fist, open_palm, pinch, thumbs_up


class StaticGestureRecognizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.recognizer = StaticGestureRecognizer()

    def test_recognizes_open_palm(self) -> None:
        observation = self.recognizer.recognize(open_palm())
        self.assertIsNotNone(observation)
        self.assertEqual(observation.name, "open_palm")

    def test_recognizes_fist_without_confusing_it_with_pinch(self) -> None:
        observation = self.recognizer.recognize(fist())
        self.assertIsNotNone(observation)
        self.assertEqual(observation.name, "fist")

    def test_recognizes_thumbs_up(self) -> None:
        observation = self.recognizer.recognize(thumbs_up())
        self.assertIsNotNone(observation)
        self.assertEqual(observation.name, "thumbs_up")

    def test_recognizes_pinch(self) -> None:
        observation = self.recognizer.recognize(pinch())
        self.assertIsNotNone(observation)
        self.assertEqual(observation.name, "pinch")


if __name__ == "__main__":
    unittest.main()
