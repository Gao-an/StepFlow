"""Live webcam harness for the member-two gesture interaction pipeline."""

import argparse
from collections.abc import Sequence
from pathlib import Path
import sys
from time import monotonic


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import cv2  # noqa: E402
import mediapipe as mp  # noqa: E402

from config.settings import AppSettings  # noqa: E402
from interaction.interaction_manager import (  # noqa: E402
    InteractionManagerConfig,
    MediaPipeInteractionManager,
)
from interaction.metrics import InteractionMetrics  # noqa: E402
from models.hand import DetectedHand, HandFrame, HandLandmark  # noqa: E402
from models.interaction import InteractionAction  # noqa: E402


HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)


def parse_args() -> argparse.Namespace:
    settings = AppSettings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=settings.camera_id)
    parser.add_argument("--model", type=Path, default=settings.hand_model_path)
    parser.add_argument("--headless", action="store_true", help="do not open a window")
    parser.add_argument("--max-frames", type=int, help="stop after this many frames")
    parser.add_argument(
        "--report",
        type=Path,
        help="save gesture and event statistics as a JSON report",
    )
    return parser.parse_args()


def convert_result(result, timestamp: float, width: int, height: int) -> HandFrame:
    hands: list[DetectedHand] = []
    for index, raw_landmarks in enumerate(result.hand_landmarks):
        category = result.handedness[index][0]
        raw_label = (category.category_name or "unknown").lower()
        # The input image is mirrored for a natural preview, so correct the label.
        handedness = {"left": "right", "right": "left"}.get(raw_label, "unknown")
        landmarks = tuple(
            HandLandmark(point.x, point.y, point.z) for point in raw_landmarks
        )
        hands.append(DetectedHand(handedness, landmarks, float(category.score)))
    return HandFrame(timestamp, tuple(hands), width, height)


def draw_hand(frame, hand: DetectedHand) -> None:
    height, width = frame.shape[:2]
    pixels = [
        (int(point.x * width), int(point.y * height)) for point in hand.landmarks
    ]
    for start, end in HAND_CONNECTIONS:
        cv2.line(frame, pixels[start], pixels[end], (80, 220, 120), 2)
    for index, point in enumerate(pixels):
        cv2.circle(frame, point, 4, (40, 170, 255), -1)
        if index in (0, 4, 8, 12, 16, 20):
            cv2.putText(
                frame,
                str(index),
                (point[0] + 4, point[1] - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.38,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )


def draw_status(frame, result, last_command: str) -> None:
    feedback = result.feedback
    lines: Sequence[str] = (
        f"Gesture: {feedback.gesture_name or '-'}  conf={feedback.confidence:.2f}",
        f"Gate: {feedback.gate_state}  hold={feedback.activation_progress:.2f}",
        f"Cooldown: {feedback.cooldown_remaining_seconds:.2f}s",
        f"Last command: {last_command}",
        "Hold open palm to activate | Q/ESC quit | R reset",
    )
    for index, line in enumerate(lines):
        y = 28 + index * 27
        cv2.putText(
            frame,
            line,
            (12, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    bar_x, bar_y, bar_width, bar_height = 12, 145, 240, 14
    cv2.rectangle(
        frame,
        (bar_x, bar_y),
        (bar_x + bar_width, bar_y + bar_height),
        (180, 180, 180),
        1,
    )
    filled = int(bar_width * feedback.activation_progress)
    cv2.rectangle(
        frame,
        (bar_x, bar_y),
        (bar_x + filled, bar_y + bar_height),
        (70, 220, 100),
        -1,
    )


def run_camera(
    camera_id: int,
    model_path: Path,
    *,
    headless: bool = False,
    max_frames: int | None = None,
    report_path: Path | None = None,
) -> int:
    if not model_path.exists():
        print(f"Model not found: {model_path}", file=sys.stderr)
        print("Run: python scripts\\download_hand_model.py", file=sys.stderr)
        return 2

    settings = AppSettings()
    manager = MediaPipeInteractionManager(
        InteractionManagerConfig(
            min_hand_confidence=settings.min_hand_confidence,
            activation_hold_seconds=settings.activation_hold_seconds,
            command_window_seconds=settings.command_window_seconds,
            cooldown_seconds=settings.command_cooldown_seconds,
            static_command_hold_seconds=settings.static_command_hold_seconds,
            pinch_ratio_threshold=settings.pinch_threshold,
            swipe_min_distance=settings.swipe_min_distance,
            pointer_smoothing=settings.pointer_smoothing,
        )
    )
    options = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=model_path.read_bytes()),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=settings.min_hand_confidence,
        min_hand_presence_confidence=settings.min_hand_confidence,
        min_tracking_confidence=0.5,
    )

    camera = cv2.VideoCapture(camera_id)
    if not camera.isOpened():
        print(f"Cannot open camera {camera_id}", file=sys.stderr)
        return 3

    last_timestamp_ms = -1
    last_command = "-"
    processed_frames = 0
    max_detected_hands = 0
    metrics = InteractionMetrics()
    try:
        with mp.tasks.vision.HandLandmarker.create_from_options(options) as landmarker:
            while True:
                ok, frame = camera.read()
                if not ok:
                    print("Camera frame read failed", file=sys.stderr)
                    return 4
                frame = cv2.flip(frame, 1)
                height, width = frame.shape[:2]
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                timestamp_ms = max(last_timestamp_ms + 1, int(monotonic() * 1000))
                last_timestamp_ms = timestamp_ms
                detected = landmarker.detect_for_video(mp_image, timestamp_ms)
                hand_frame = convert_result(detected, timestamp_ms / 1000.0, width, height)
                interaction = manager.process(hand_frame)
                metrics.observe(hand_frame, interaction)
                processed_frames += 1
                max_detected_hands = max(max_detected_hands, len(hand_frame.hands))

                for hand in hand_frame.hands:
                    draw_hand(frame, hand)
                for event in interaction.events:
                    if event.action is not InteractionAction.POINTER_MOVE:
                        last_command = event.action.value
                        value_text = (
                            f" value={event.value:.3f}"
                            if isinstance(event.value, float)
                            else ""
                        )
                        print(
                            f"event={event.action.value} "
                            f"confidence={event.confidence:.2f}{value_text}"
                        )
                if max_frames is not None and processed_frames >= max_frames:
                    print(
                        f"Camera check passed: {processed_frames} frame(s), "
                        f"maximum {max_detected_hands} hand(s) detected"
                    )
                    return 0

                if not headless:
                    draw_status(frame, interaction, last_command)
                    cv2.imshow("StepFlow - Camera Gesture Test", frame)

                    key = cv2.waitKey(1) & 0xFF
                    if key in (27, ord("q"), ord("Q")):
                        return 0
                    if key in (ord("r"), ord("R")):
                        manager.reset(timestamp_ms / 1000.0)
                        last_command = "reset"
    finally:
        camera.release()
        cv2.destroyAllWindows()
        if report_path is not None and metrics.frames:
            output_path = (
                report_path
                if report_path.is_absolute()
                else PROJECT_ROOT / report_path
            )
            metrics.save(output_path)
            print(f"Gesture report saved: {output_path}")


def main() -> int:
    arguments = parse_args()
    if arguments.max_frames is not None and arguments.max_frames <= 0:
        print("--max-frames must be positive", file=sys.stderr)
        return 2
    if arguments.headless and arguments.max_frames is None:
        print("--headless requires --max-frames", file=sys.stderr)
        return 2
    return run_camera(
        arguments.camera,
        arguments.model,
        headless=arguments.headless,
        max_frames=arguments.max_frames,
        report_path=arguments.report,
    )


if __name__ == "__main__":
    raise SystemExit(main())
