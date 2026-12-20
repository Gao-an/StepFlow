"""Unit tests for 分工 1 (vision): conversion, smoothing, calibration, tracker."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from models.hand import DetectedHand, HandFrame, HandLandmark
from vision.calibration import (
    CalibrationProfile,
    WorkArea,
    filter_hands,
    inspect_calibration_frame,
)
from vision.camera import Camera
from vision.hand_detector import HandDetector, MockHandDetector, create_detector
from vision.hand_smoother import HandSmoother, LandmarkSmoother
from vision.mediapipe_bridge import (
    build_hand_frame,
    flip_handedness,
    from_mediapipe_result,
    landmarks_to_hand_landmarks,
)
from vision.tracker import (
    STATUS_STOPPED,
    STATUS_TRACKING,
    HandTracker,
)


def make_points(offset: float = 0.0) -> list[SimpleNamespace]:
    return [SimpleNamespace(x=0.1 + offset + i * 0.01, y=0.2 + i * 0.01, z=0.0) for i in range(21)]


def make_hand(label: str = "right", confidence: float = 0.9, **kw) -> DetectedHand:
    return DetectedHand(
        handedness=label,  # type: ignore[arg-type]
        landmarks=tuple(HandLandmark(0.5 + i * 0.001, 0.5) for i in range(21)),
        confidence=confidence,
        **kw,
    )


class FakeFrame:
    def __init__(self, shape: tuple[int, int, int] = (480, 640, 3)) -> None:
        self.shape = shape


class FakeCamera(Camera):
    def __init__(self, frames: list[object], fail_after: int | None = None) -> None:
        self._frames = list(frames)
        self._fail_after = fail_after
        self._count = 0
        self.opened = False
        self.closed = False

    def open(self) -> None:
        self.opened = True

    def read(self) -> tuple[bool, object | None]:
        self._count += 1
        if self._fail_after is not None and self._count > self._fail_after:
            return False, None
        if not self._frames:
            return False, None
        return True, self._frames.pop(0)

    def close(self) -> None:
        self.closed = True


class CountingDetector(HandDetector):
    def __init__(self, hands: tuple[DetectedHand, ...]) -> None:
        self.hands = hands
        self.calls = 0
        self.opened = False
        self.closed = False

    def open(self) -> None:
        self.opened = True

    def close(self) -> None:
        self.closed = True

    def detect(self, frame: object) -> HandFrame:
        self.calls += 1
        return HandFrame(timestamp=1.0, hands=self.hands)


class TestLandmarkConversion(unittest.TestCase):
    def test_requires_21_points(self):
        with self.assertRaises(ValueError):
            landmarks_to_hand_landmarks(make_points()[:20])

    def test_flip_handedness(self):
        self.assertEqual(flip_handedness("Left"), "right")
        self.assertEqual(flip_handedness("right"), "left")
        self.assertEqual(flip_handedness("unknown"), "unknown")
        self.assertEqual(flip_handedness("weird"), "unknown")

    def test_build_hand_frame_mirrors_labels_by_default(self):
        frame = build_hand_frame([make_points()], [[SimpleNamespace(
            classification=[SimpleNamespace(label="Left", score=0.9)]
        )]])
        self.assertEqual(frame.hands[0].handedness, "right")

    def test_build_hand_frame_keeps_labels_when_not_mirrored(self):
        frame = build_hand_frame(
            [make_points()],
            [[SimpleNamespace(classification=[SimpleNamespace(label="Left", score=0.9)])]],
            mirrored=False,
        )
        self.assertEqual(frame.hands[0].handedness, "left")

    def test_low_confidence_is_dropped(self):
        frame = build_hand_frame(
            [make_points()],
            [[SimpleNamespace(classification=[SimpleNamespace(label="Right", score=0.3)])]],
            min_confidence=0.6,
        )
        self.assertEqual(frame.hands, ())

    def test_missing_handedness_becomes_unknown(self):
        frame = build_hand_frame([make_points()], None)
        self.assertEqual(frame.hands[0].handedness, "unknown")
        self.assertEqual(frame.hands[0].confidence, 0.0)

    def test_tasks_api_result(self):
        result = SimpleNamespace(
            hand_landmarks=[make_points()],
            handedness=[[SimpleNamespace(category_name="Right", score=0.77)]],
        )
        frame = from_mediapipe_result(result, timestamp=5.0, frame_width=640, frame_height=480)
        self.assertEqual(frame.hands[0].handedness, "left")
        self.assertAlmostEqual(frame.hands[0].confidence, 0.77)
        self.assertEqual(frame.frame_width, 640)
        self.assertEqual(frame.timestamp, 5.0)

    def test_legacy_api_result(self):
        group = SimpleNamespace(landmark=make_points())
        result = SimpleNamespace(
            multi_hand_landmarks=[group],
            multi_handedness=[[SimpleNamespace(
                classification=[SimpleNamespace(label="Right", score=0.88)]
            )]],
        )
        frame = from_mediapipe_result(result, mirrored=False)
        self.assertEqual(frame.hands[0].handedness, "right")

    def test_empty_result_returns_empty_frame(self):
        self.assertEqual(from_mediapipe_result(None).hands, ())
        self.assertEqual(
            from_mediapipe_result(SimpleNamespace(hand_landmarks=[], handedness=[])).hands, ()
        )

    def test_unsupported_result_type(self):
        with self.assertRaises(TypeError):
            from_mediapipe_result(object())


class TestSmoothing(unittest.TestCase):
    def test_first_frame_passes_through(self):
        smoother = LandmarkSmoother(alpha=0.5)
        landmarks = make_hand().landmarks
        self.assertEqual(smoother.update(landmarks), landmarks)

    def test_alpha_one_keeps_input(self):
        smoother = LandmarkSmoother(alpha=1.0)
        smoother.update(make_hand().landmarks)
        moved = tuple(HandLandmark(0.9, 0.1) for _ in range(21))
        self.assertEqual(smoother.update(moved), moved)

    def test_half_alpha_averages(self):
        smoother = LandmarkSmoother(alpha=0.5)
        smoother.update(tuple(HandLandmark(0.2, 0.4) for _ in range(21)))
        out = smoother.update(tuple(HandLandmark(0.4, 0.6) for _ in range(21)))
        self.assertAlmostEqual(out[0].x, 0.3)
        self.assertAlmostEqual(out[0].y, 0.5)

    def test_rejects_invalid_alpha(self):
        with self.assertRaises(ValueError):
            LandmarkSmoother(alpha=0)
        with self.assertRaises(ValueError):
            LandmarkSmoother(alpha=1.5)

    def test_hand_smoother_keeps_hands_separate(self):
        smoother = HandSmoother(alpha=0.5)
        left = make_hand("left")
        right = make_hand("right")
        smoother.update((left, right), timestamp=1.0)
        out = smoother.update((left, right), timestamp=1.1)
        self.assertEqual([h.handedness for h in out], ["left", "right"])
        self.assertEqual(smoother.visible_hand_count(), 2)

    def test_hand_smoother_forgets_missing_hand(self):
        smoother = HandSmoother(alpha=0.5, forget_after_seconds=0.2)
        smoother.update((make_hand("left"),), timestamp=1.0)
        smoother.update((), timestamp=2.0)
        self.assertEqual(smoother.visible_hand_count(), 0)


class TestCalibration(unittest.TestCase):
    def test_work_area_bounds(self):
        with self.assertRaises(ValueError):
            WorkArea(x_min=0.9, x_max=0.1)
        self.assertTrue(WorkArea().contains((0.5, 0.5)))
        self.assertFalse(WorkArea(x_min=0.2).contains((0.1, 0.5)))

    def test_profile_validation(self):
        with self.assertRaises(ValueError):
            CalibrationProfile(max_num_hands=0)
        with self.assertRaises(ValueError):
            CalibrationProfile(smoothing_alpha=2)
        with self.assertRaises(ValueError):
            CalibrationProfile(preferred_hand="both")
        copy = CalibrationProfile().with_updates(max_num_hands=1)
        self.assertEqual(copy.max_num_hands, 1)

    def test_filter_by_confidence_and_area(self):
        near = make_hand("right", 0.9)
        weak = make_hand("left", 0.3)
        profile = CalibrationProfile(min_detection_confidence=0.6)
        self.assertEqual(filter_hands((near, weak), profile), (near,))

    def test_filter_respects_max_hands(self):
        hands = (make_hand("left"), make_hand("right"))
        profile = CalibrationProfile(max_num_hands=1)
        self.assertEqual(len(filter_hands(hands, profile)), 1)

    def test_filter_prefers_requested_hand(self):
        left = make_hand("left")
        right = make_hand("right")
        profile = CalibrationProfile(max_num_hands=1, preferred_hand="left")
        self.assertEqual(filter_hands((right, left), profile), (left,))

    def test_inspect_reports_missing_hand(self):
        result = inspect_calibration_frame(HandFrame(timestamp=0.0))
        self.assertFalse(result.ready)

    def test_inspect_accepts_confident_hand(self):
        frame = HandFrame(timestamp=0.0, hands=(make_hand("right", 0.95),))
        result = inspect_calibration_frame(frame)
        self.assertTrue(result.ready)
        self.assertEqual(result.preferred_hand, "right")


class TestMockDetector(unittest.TestCase):
    def test_create_detector_returns_mock(self):
        detector = create_detector(use_mediapipe=False)
        self.assertIsInstance(detector, MockHandDetector)

    def test_active_backend_defaults_to_none(self):
        from vision.hand_detector import MediaPipeHandDetector

        detector = MediaPipeHandDetector()
        self.assertIsNone(detector.active_backend)

    def test_mock_hand_shape(self):
        frame = MockHandDetector().detect(FakeFrame())
        self.assertEqual(len(frame.hands), 1)
        self.assertEqual(len(frame.hands[0].landmarks), 21)
        self.assertIs(frame.annotated_frame, frame.annotated_frame)


class TestHandTracker(unittest.TestCase):
    def test_tracks_hand_and_reports_status(self):
        camera = FakeCamera([FakeFrame(), FakeFrame()])
        detector = CountingDetector((make_hand("right"),))
        tracker = HandTracker(camera, detector, draw_overlay=False)
        tracker.open()
        first = tracker.read()
        second = tracker.read()
        self.assertEqual(first.status, STATUS_TRACKING)
        self.assertEqual(first.hand_count, 1)
        self.assertEqual(second.status, STATUS_TRACKING)
        self.assertEqual(detector.calls, 2)
        tracker.close()
        self.assertTrue(camera.closed)
        self.assertTrue(detector.closed)

    def test_no_frame_stops(self):
        camera = FakeCamera([], fail_after=0)
        tracker = HandTracker(camera, CountingDetector(()), draw_overlay=False)
        tracker.open()
        update = tracker.read()
        self.assertEqual(update.status, STATUS_STOPPED)
        tracker.close()

    def test_closed_tracker_returns_stopped(self):
        tracker = HandTracker(FakeCamera([]), CountingDetector(()), draw_overlay=False)
        tracker.open()
        tracker.close()
        self.assertEqual(tracker.read().status, STATUS_STOPPED)

    def test_frame_dimensions_come_from_camera(self):
        camera = FakeCamera([FakeFrame((720, 1280, 3))])
        tracker = HandTracker(camera, CountingDetector(()), draw_overlay=False)
        tracker.open()
        update = tracker.read()
        self.assertEqual(update.frame_data.frame_width, 1280)
        self.assertEqual(update.frame_data.frame_height, 720)
        tracker.close()


if __name__ == "__main__":
    unittest.main()
