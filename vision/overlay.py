"""OpenCV drawing helpers for the vision preview window.

Everything here is optional: the detector never needs an overlay to work, and
``cv2`` is imported inside the functions so machines without OpenCV can still
import and unit test the rest of the vision package.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:  # pragma: no cover - typing only
    import numpy as np

    from models.hand import DetectedHand, HandFrame, HandLandmark

# MediaPipe's canonical hand topology.
HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)

FINGERTIPS = (4, 8, 12, 16, 20)

COLOR_LEFT = (235, 170, 60)      # BGR: blue-ish (left hand)
COLOR_RIGHT = (70, 200, 70)      # BGR: green (right hand)
COLOR_JOINT = (245, 245, 245)    # BGR: near white
COLOR_TIP = (60, 60, 240)        # BGR: red-ish
COLOR_TEXT = (245, 245, 245)
COLOR_MUTED = (150, 150, 150)


@dataclass
class DebugStats:
    """Live numbers rendered by the HUD."""

    fps: float = 0.0
    hand_count: int = 0
    status: str = "waiting"
    detail: str = ""


def _color_for(hand: "DetectedHand") -> tuple[int, int, int]:
    return COLOR_LEFT if hand.handedness == "left" else COLOR_RIGHT


def _to_pixel(landmark: "HandLandmark", width: int, height: int) -> tuple[int, int]:
    x = max(0, min(width - 1, int(round(landmark.x * width))))
    y = max(0, min(height - 1, int(round(landmark.y * height))))
    return x, y


def draw_hand(
    frame: "np.ndarray",
    hand: "DetectedHand",
    *,
    show_landmarks: bool = True,
    show_connections: bool = True,
) -> "np.ndarray":
    """Draw one hand's skeleton onto ``frame`` in place and return it."""
    import cv2

    height, width = frame.shape[:2]
    color = _color_for(hand)
    points = [_to_pixel(landmark, width, height) for landmark in hand.landmarks]

    if show_connections:
        for start, end in HAND_CONNECTIONS:
            cv2.line(frame, points[start], points[end], color, 2, cv2.LINE_AA)

    if show_landmarks:
        for index, point in enumerate(points):
            radius = 7 if index in FINGERTIPS else 4
            fill = COLOR_TIP if index in FINGERTIPS else COLOR_JOINT
            cv2.circle(frame, point, radius, fill, -1, cv2.LINE_AA)
            cv2.circle(frame, point, radius, color, 1, cv2.LINE_AA)

    return frame


def draw_hands(
    frame: "np.ndarray",
    hands: Iterable["DetectedHand"],
) -> "np.ndarray":
    for hand in hands:
        draw_hand(frame, hand)
    return frame


def _put_line(frame: "np.ndarray", text: str, y: int, *, color=COLOR_TEXT, scale=0.6) -> int:
    import cv2

    cv2.putText(
        frame, text, (12, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 3, cv2.LINE_AA
    )
    cv2.putText(
        frame, text, (12, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA
    )
    return y + int(scale * 34)


def draw_hud(
    frame: "np.ndarray",
    frame_data: "HandFrame",
    stats: DebugStats,
    *,
    mirrored: bool = True,
) -> "np.ndarray":
    """Render FPS, hand labels/confidence and tracking state."""
    y = 28
    y = _put_line(frame, f"FPS {stats.fps:5.1f}", y)
    y = _put_line(frame, f"hands: {stats.hand_count}", y)

    for index, hand in enumerate(frame_data.hands):
        y = _put_line(
            frame,
            f"  #{index + 1} {hand.handedness:<7} conf {hand.confidence:0.2f}",
            y,
            color=_color_for(hand),
            scale=0.55,
        )

    y = _put_line(frame, f"state: {stats.status}", y, color=COLOR_MUTED, scale=0.55)
    if stats.detail:
        y = _put_line(frame, stats.detail, y, color=COLOR_MUTED, scale=0.5)

    hint = "q quit | s save snapshot | m mirror"
    import cv2

    cv2.putText(
        frame, hint, (12, frame.shape[0] - 14),
        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA,
    )
    cv2.putText(
        frame, hint, (12, frame.shape[0] - 14),
        cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLOR_MUTED, 1, cv2.LINE_AA,
    )
    if mirrored:
        cv2.putText(
            frame, "MIRROR", (frame.shape[1] - 90, 24),
            cv2.FONT_HERSHEY_SIMPLEX, 0.55, COLOR_MUTED, 1, cv2.LINE_AA,
        )
    return frame


def render(
    frame: "np.ndarray",
    frame_data: "HandFrame",
    stats: DebugStats,
    *,
    mirrored: bool = True,
) -> "np.ndarray":
    """Convenience: draw hands + HUD on one BGR frame."""
    draw_hands(frame, frame_data.hands)
    return draw_hud(frame, frame_data, stats, mirrored=mirrored)
