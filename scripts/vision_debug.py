"""Standalone debug entry point for 分工 1 (vision).

Two modes:

``python scripts/vision_debug.py``
    Opens the real camera and MediaPipe, shows the 21-landmark overlay, the
    handedness labels and the FPS counter.

``python scripts/vision_debug.py --demo``
    No camera required.  A synthetic hand is animated on a black canvas so the
    smoothing / overlay / status logic can be demonstrated and recorded on any
    machine (useful for the report and for CI).

Keys: ``q`` quit, ``s`` save snapshot (PNG + JSON), ``m`` toggle mirror label,
``space`` pause, ``f`` print a one-line status.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from models.hand import DetectedHand, HandFrame, HandLandmark  # noqa: E402
from vision.calibration import CalibrationProfile  # noqa: E402
from vision.hand_smoother import HandSmoother  # noqa: E402


# --------------------------------------------------------------------------
# Synthetic hand (demo mode)
# --------------------------------------------------------------------------
# (dx, dy) offsets from the middle-finger MCP joint (landmark 9) for a right
# hand, normalized to a hand roughly 0.35 of the image height.
_HAND_TEMPLATE: tuple[tuple[float, float], ...] = (
    (0.000, 0.130),   # 0  wrist
    (-0.060, 0.080),  # 1  thumb CMC
    (-0.115, 0.040),  # 2  thumb MCP
    (-0.160, 0.000),  # 3  thumb IP
    (-0.200, -0.045), # 4  thumb tip
    (-0.070, -0.045), # 5  index MCP
    (-0.090, -0.150), # 6  index PIP
    (-0.100, -0.235), # 7  index DIP
    (-0.105, -0.300), # 8  index tip
    (0.000, -0.060),  # 9  middle MCP
    (0.005, -0.175),  # 10 middle PIP
    (0.008, -0.265),  # 11 middle DIP
    (0.010, -0.335),  # 12 middle tip
    (0.075, -0.050),  # 13 ring MCP
    (0.095, -0.160),  # 14 ring PIP
    (0.105, -0.245),  # 15 ring DIP
    (0.110, -0.315),  # 16 ring tip
    (0.140, -0.030),  # 17 pinky MCP
    (0.160, -0.115),  # 18 pinky PIP
    (0.170, -0.190),  # 19 pinky DIP
    (0.175, -0.250),  # 20 pinky tip
)

_HAND_EDGES: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)


class SyntheticHandSource:
    """Generates a jittery animated right hand for camera-less demos."""

    def __init__(self, width: int = 960, height: int = 540, seed: int = 7) -> None:
        self.width = width
        self.height = height
        self._rng = random.Random(seed)
        self._start = time.monotonic()

    def frame(self) -> tuple[bool, object, HandFrame]:
        import cv2
        import numpy as np

        now = time.monotonic()
        t = now - self._start

        cx = 0.50 + 0.12 * math.sin(t * 0.7)
        cy = 0.58 + 0.06 * math.sin(t * 1.1)
        scale = 1.0 + 0.10 * math.sin(t * 1.7)
        rotation = 0.22 * math.sin(t * 0.6)
        cos_r, sin_r = math.cos(rotation), math.sin(rotation)

        landmarks: list[HandLandmark] = []
        for dx, dy in _HAND_TEMPLATE:
            rx = dx * scale
            ry = dy * scale
            px = cx + rx * cos_r - ry * sin_r
            py = cy + rx * sin_r + ry * cos_r
            jitter = 0.0035
            landmarks.append(
                HandLandmark(
                    x=min(1.0, max(0.0, px + self._rng.uniform(-jitter, jitter))),
                    y=min(1.0, max(0.0, py + self._rng.uniform(-jitter, jitter))),
                    z=0.0,
                )
            )

        confidence = 0.93 + 0.05 * math.sin(t * 2.3)
        frame_data = HandFrame(
            timestamp=now,
            hands=(
                DetectedHand(
                    handedness="right",
                    landmarks=tuple(landmarks),
                    confidence=min(1.0, confidence),
                ),
            ),
            frame_width=self.width,
            frame_height=self.height,
        )

        canvas = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        cv2.putText(
            canvas,
            "DEMO - synthetic hand (no camera)",
            (14, self.height - 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (120, 120, 120),
            1,
            cv2.LINE_AA,
        )
        return True, canvas, frame_data


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
@dataclass
class RunStats:
    frames: int = 0
    hands_frames: int = 0
    fps_samples: list[float] = field(default_factory=list)

    def add(self, fps: float, hand_count: int) -> None:
        self.frames += 1
        self.hands_frames += 1 if hand_count else 0
        if fps > 0:
            self.fps_samples.append(fps)

    def summary(self) -> dict[str, float]:
        avg_fps = sum(self.fps_samples) / len(self.fps_samples) if self.fps_samples else 0.0
        ratio = self.hands_frames / self.frames if self.frames else 0.0
        return {
            "frames": float(self.frames),
            "avg_fps": round(avg_fps, 2),
            "hand_visible_ratio": round(ratio, 3),
        }


def save_snapshot(
    annotated: object,
    frame_data: HandFrame,
    output_dir: Path,
    *,
    fps: float,
    status: str,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    image_path = output_dir / f"snapshot-{stamp}.png"
    json_path = output_dir / f"snapshot-{stamp}.json"
    try:
        import cv2

        cv2.imwrite(str(image_path), annotated)
    except Exception as exc:  # pragma: no cover - depends on cv2
        print(f"[warn] cannot write snapshot image: {exc}")
    payload = {
        "timestamp": frame_data.timestamp,
        "status": status,
        "fps": round(fps, 2),
        "frame_width": frame_data.frame_width,
        "frame_height": frame_data.frame_height,
        "hands": [
            {
                "handedness": hand.handedness,
                "confidence": round(hand.confidence, 4),
                "landmarks": [
                    {"x": round(point.x, 5), "y": round(point.y, 5), "z": round(point.z, 5)}
                    for point in hand.landmarks
                ],
            }
            for hand in frame_data.hands
        ],
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[info] snapshot saved: {image_path.name}, {json_path.name}")
    return image_path


def _window_title(mode: str, backend: str) -> str:
    return f"StepFlow vision - {mode} ({backend})"


def _put_status_line(frame: object, text: str) -> object:
    import cv2

    cv2.putText(
        frame, text, (12, frame.shape[0] - 62),
        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA,
    )
    cv2.putText(
        frame, text, (12, frame.shape[0] - 62),
        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1, cv2.LINE_AA,
    )
    return frame


# --------------------------------------------------------------------------
# Demo mode
# --------------------------------------------------------------------------
def run_demo(args: argparse.Namespace) -> int:
    import cv2

    from vision.overlay import DebugStats, render

    source = SyntheticHandSource()
    smoother = HandSmoother(alpha=args.alpha)
    stats = RunStats()
    record_path = Path(args.record) if args.record else None
    if record_path is not None:
        record_path.parent.mkdir(parents=True, exist_ok=True)
        record_path.write_text("", encoding="utf-8")

    paused = False
    fps = 0.0
    previous_ts = time.monotonic()
    current = None

    frame_budget = args.frames
    while frame_budget <= 0 or stats.frames < frame_budget:
        if not paused:
            ok, canvas, frame_data = source.frame()
            if not ok:
                break
            now = time.monotonic()
            dt = now - previous_ts
            previous_ts = now
            if 0.0 < dt < 1.0:
                instant = 1.0 / dt
                fps = instant if fps == 0.0 else 0.9 * fps + 0.1 * instant

            hands = smoother.update(frame_data.hands, frame_data.timestamp)
            current = HandFrame(
                timestamp=frame_data.timestamp,
                hands=hands,
                frame_width=frame_data.frame_width,
                frame_height=frame_data.frame_height,
            )
            display = render(
                canvas,
                current,
                DebugStats(fps=fps, hand_count=len(current.hands), status="demo"),
                mirrored=args.mirror,
            )
            _put_status_line(
                display,
                f"demo | alpha={args.alpha:.2f} | smoothing ON | paused={paused}",
            )
            stats.add(fps, len(current.hands))
            if record_path is not None:
                with record_path.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            {
                                "t": round(current.timestamp, 3),
                                "fps": round(fps, 2),
                                "hands": [
                                    {
                                        "label": hand.handedness,
                                        "conf": round(hand.confidence, 3),
                                        "tip8": [
                                            round(hand.landmarks[8].x, 4),
                                            round(hand.landmarks[8].y, 4),
                                        ],
                                    }
                                    for hand in current.hands
                                ],
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )

        if current is not None:
            cv2.imshow(_window_title("demo", "synthetic"), display)

        key = cv2.waitKey(16) & 0xFF
        if key == ord("q"):
            break
        if key == ord("s") and current is not None:
            save_snapshot(display, current, Path(args.save_dir), fps=fps, status="demo")
        if key == ord(" "):
            paused = not paused
            print(f"[info] paused={paused}")
        if key == ord("f"):
            print("[info]", stats.summary())

    cv2.destroyAllWindows()
    print("[info] demo finished:", stats.summary())
    return 0


# --------------------------------------------------------------------------
# Real camera mode
# --------------------------------------------------------------------------
def run_camera(args: argparse.Namespace) -> int:
    try:
        import cv2  # noqa: F401
    except ImportError as exc:
        print(f"[error] OpenCV is required for camera mode: {exc}")
        return 2

    from config.settings import AppSettings
    from vision.calibration import CalibrationProfile
    from vision.camera import OpenCVCamera
    from vision.hand_detector import MediaPipeHandDetector
    from vision.overlay import DebugStats, render
    from vision.tracker import HandTracker

    settings = AppSettings()
    camera = OpenCVCamera(camera_id=args.camera, mirror=settings.mirror_preview)
    detector = MediaPipeHandDetector(
        max_num_hands=args.max_hands,
        min_detection_confidence=args.min_confidence,
        mirrored_input=settings.mirror_preview,
        backend=args.backend,
        model_path=args.model_path,
    )
    profile = CalibrationProfile(
        max_num_hands=args.max_hands,
        min_detection_confidence=args.min_confidence,
        smoothing_alpha=args.alpha,
        mirror_preview=settings.mirror_preview,
    )
    tracker = HandTracker(
        camera, detector, calibration=profile, settings=settings, draw_overlay=True
    )

    try:
        tracker.open()
    except Exception as exc:
        print(f"[error] cannot start camera/detector: {exc}")
        print("        try `--demo` to run without a camera, or `--backend legacy`.")
        return 3

    stats = RunStats()
    window = _window_title("camera", detector.active_backend or "mediapipe")
    print(f"[info] running ({detector.active_backend}); press q to quit, s to save")
    try:
        frame_budget = args.frames
        while frame_budget <= 0 or stats.frames < frame_budget:
            update = tracker.read()
            stats.add(update.fps, update.hand_count)
            if update.annotated_frame is None:
                if update.status == "stopped":
                    print("[warn] camera stopped returning frames")
                    break
                continue
            cv2.imshow(window, update.annotated_frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("s"):
                save_snapshot(
                    update.annotated_frame,
                    update.frame_data,
                    Path(args.save_dir),
                    fps=update.fps,
                    status=update.status,
                )
            if key == ord("f"):
                print("[info]", update.status, f"hands={update.hand_count}", f"fps={update.fps:.1f}")
    finally:
        tracker.close()
        cv2.destroyAllWindows()
        print("[info] camera session finished:", stats.summary())
    return 0


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="StepFlow vision debugger (分工 1)")
    parser.add_argument("--demo", action="store_true", help="run a synthetic hand without a camera")
    parser.add_argument("--camera", type=int, default=0, help="camera device id")
    parser.add_argument("--max-hands", type=int, default=2, help="maximum hands to track")
    parser.add_argument("--min-confidence", type=float, default=0.60, help="detection confidence threshold")
    parser.add_argument("--alpha", type=float, default=0.35, help="smoothing alpha, 1 disables smoothing")
    parser.add_argument("--backend", default="auto", choices=("auto", "tasks", "legacy"))
    parser.add_argument("--model-path", default=None, help="path to hand_landmarker.task")
    parser.add_argument("--mirror", action="store_true", default=True, help="labels match mirrored preview")
    parser.add_argument("--save-dir", default=str(PROJECT_ROOT / "artifacts"), help="snapshot output dir")
    parser.add_argument("--record", default=None, help="append per-frame JSON lines to this file")
    parser.add_argument(
        "--frames",
        type=int,
        default=0,
        help="stop after N frames (0 = run until q is pressed)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run_demo(args) if args.demo else run_camera(args)
    except KeyboardInterrupt:
        print("\n[info] interrupted")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
