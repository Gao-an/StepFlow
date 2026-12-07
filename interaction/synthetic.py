"""Synthetic HandFrame data for interaction development without a camera."""

from models.hand import DetectedHand, HandFrame, HandLandmark


def _open_landmarks() -> dict[int, tuple[float, float]]:
    return {
        0: (0.50, 0.85),
        1: (0.43, 0.75), 2: (0.35, 0.68), 3: (0.29, 0.60), 4: (0.23, 0.52),
        5: (0.42, 0.58), 6: (0.42, 0.48), 7: (0.42, 0.40), 8: (0.42, 0.32),
        9: (0.50, 0.55), 10: (0.50, 0.43), 11: (0.50, 0.34), 12: (0.50, 0.25),
        13: (0.58, 0.58), 14: (0.58, 0.47), 15: (0.58, 0.39), 16: (0.58, 0.31),
        17: (0.66, 0.62), 18: (0.66, 0.54), 19: (0.66, 0.47), 20: (0.66, 0.40),
    }


def _curl_four_fingers(points: dict[int, tuple[float, float]]) -> None:
    curled = {
        5: (0.42, 0.58), 6: (0.42, 0.52), 7: (0.45, 0.57), 8: (0.48, 0.63),
        9: (0.50, 0.55), 10: (0.50, 0.49), 11: (0.52, 0.55), 12: (0.54, 0.62),
        13: (0.58, 0.58), 14: (0.58, 0.52), 15: (0.56, 0.58), 16: (0.55, 0.65),
        17: (0.66, 0.62), 18: (0.66, 0.57), 19: (0.63, 0.62), 20: (0.61, 0.68),
    }
    points.update(curled)


def make_hand(
    gesture: str = "open_palm",
    *,
    handedness: str = "right",
    confidence: float = 0.95,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
) -> DetectedHand:
    """Build a canonical 21-point hand for a known synthetic gesture."""
    points = _open_landmarks()
    if gesture in ("fist", "thumbs_up"):
        _curl_four_fingers(points)
        points.update({1: (0.45, 0.74), 2: (0.43, 0.68), 3: (0.44, 0.61), 4: (0.46, 0.57)})
    if gesture == "thumbs_up":
        points.update({1: (0.46, 0.73), 2: (0.44, 0.64), 3: (0.43, 0.52), 4: (0.42, 0.39)})
    elif gesture == "pinch":
        points.update({
            1: (0.43, 0.75), 2: (0.40, 0.66), 3: (0.41, 0.53), 4: (0.43, 0.39),
            5: (0.42, 0.58), 6: (0.40, 0.48), 7: (0.40, 0.42), 8: (0.44, 0.40),
        })
    elif gesture not in ("open_palm", "fist", "thumbs_up"):
        raise ValueError(f"unsupported synthetic gesture: {gesture}")

    landmarks = []
    for index in range(21):
        x, y = points[index]
        if handedness == "left":
            x = 1.0 - x
        landmarks.append(HandLandmark(x + offset_x, y + offset_y))
    return DetectedHand(
        handedness=handedness,  # type: ignore[arg-type]
        landmarks=tuple(landmarks),
        confidence=confidence,
    )


def make_frame(
    gesture: str,
    timestamp: float,
    *,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    confidence: float = 0.95,
    handedness: str = "right",
) -> HandFrame:
    return HandFrame(
        timestamp=timestamp,
        hands=(make_hand(
            gesture,
            handedness=handedness,
            confidence=confidence,
            offset_x=offset_x,
            offset_y=offset_y,
        ),),
        frame_width=1280,
        frame_height=720,
    )


def wave_frames(
    direction: str,
    *,
    start_time: float,
    start_x: float = -0.12,
    distance: float = 0.30,
    duration: float = 0.40,
    steps: int = 6,
    gesture: str = "open_palm",
) -> list[HandFrame]:
    if direction not in ("left", "right"):
        raise ValueError("direction must be left or right")
    if steps < 2 or duration <= 0.0:
        raise ValueError("a wave needs at least two points and positive duration")
    sign = 1.0 if direction == "right" else -1.0
    return [
        make_frame(
            gesture,
            start_time + duration * index / (steps - 1),
            offset_x=start_x + sign * distance * index / (steps - 1),
        )
        for index in range(steps)
    ]


def hold_frames(
    gesture: str,
    *,
    start_time: float,
    duration: float,
    step_seconds: float = 0.10,
) -> list[HandFrame]:
    count = int(round(duration / step_seconds))
    return [
        make_frame(gesture, start_time + index * step_seconds)
        for index in range(count + 1)
    ]
