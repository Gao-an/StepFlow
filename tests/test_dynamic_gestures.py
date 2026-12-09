import unittest

from interaction.dynamic_gestures import (
    DynamicGestureRecognizer,
    HandTrajectory,
    TrajectoryPoint,
)


class DynamicGestureRecognizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.recognizer = DynamicGestureRecognizer()

    @staticmethod
    def trajectory(coordinates: list[tuple[float, float]]) -> HandTrajectory:
        trajectory = HandTrajectory()
        for index, (x, y) in enumerate(coordinates):
            trajectory.append(TrajectoryPoint(index * 0.12, x, y))
        return trajectory

    def test_recognizes_right_swipe(self) -> None:
        result = self.recognizer.recognize(
            self.trajectory([(0.20, 0.5), (0.28, 0.5), (0.37, 0.51), (0.47, 0.5)])
        )
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "swipe_right")

    def test_recognizes_left_swipe(self) -> None:
        result = self.recognizer.recognize(
            self.trajectory([(0.75, 0.5), (0.67, 0.5), (0.57, 0.49), (0.47, 0.5)])
        )
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "swipe_left")

    def test_rejects_small_jitter(self) -> None:
        result = self.recognizer.recognize(
            self.trajectory([(0.50, 0.5), (0.51, 0.49), (0.49, 0.51), (0.50, 0.5)])
        )
        self.assertIsNone(result)

    def test_rejects_mostly_vertical_motion(self) -> None:
        result = self.recognizer.recognize(
            self.trajectory([(0.4, 0.7), (0.48, 0.55), (0.56, 0.4), (0.64, 0.25)])
        )
        self.assertIsNone(result)

    def test_recognizes_slower_right_swipe(self) -> None:
        trajectory = HandTrajectory()
        for timestamp, x, y in (
            (0.00, 0.25, 0.50),
            (0.28, 0.29, 0.51),
            (0.55, 0.34, 0.50),
            (0.82, 0.39, 0.52),
            (1.05, 0.44, 0.51),
        ):
            trajectory.append(TrajectoryPoint(timestamp, x, y))
        result = self.recognizer.recognize(trajectory)
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "swipe_right")

    def test_tolerates_small_backtrack_during_left_swipe(self) -> None:
        result = self.recognizer.recognize(
            self.trajectory(
                [(0.72, 0.50), (0.65, 0.51), (0.66, 0.50), (0.57, 0.51), (0.49, 0.50)]
            )
        )
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "swipe_left")


if __name__ == "__main__":
    unittest.main()
