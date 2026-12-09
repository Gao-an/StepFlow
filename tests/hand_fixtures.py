"""Synthetic 21-point hands used without a camera or MediaPipe runtime."""

from models.hand import DetectedHand, HandFrame, HandLandmark


def _points(values: list[tuple[float, float]]) -> tuple[HandLandmark, ...]:
    if len(values) != 21:
        raise ValueError("a fixture must contain exactly 21 landmarks")
    return tuple(HandLandmark(x, y) for x, y in values)


def open_palm(*, offset_x: float = 0.0, confidence: float = 0.99) -> DetectedHand:
    values = [
        (0.50, 0.90),
        (0.43, 0.78), (0.36, 0.68), (0.28, 0.58), (0.20, 0.48),
        (0.40, 0.68), (0.40, 0.50), (0.40, 0.32), (0.40, 0.14),
        (0.48, 0.65), (0.48, 0.45), (0.48, 0.25), (0.48, 0.08),
        (0.56, 0.68), (0.56, 0.50), (0.56, 0.32), (0.56, 0.14),
        (0.64, 0.72), (0.64, 0.56), (0.64, 0.40), (0.64, 0.24),
    ]
    shifted = [(x + offset_x, y) for x, y in values]
    return DetectedHand("right", _points(shifted), confidence)


def fist(*, confidence: float = 0.99) -> DetectedHand:
    values = [
        (0.50, 0.90),
        (0.44, 0.78), (0.40, 0.72), (0.44, 0.68), (0.48, 0.70),
        (0.40, 0.68), (0.39, 0.57), (0.46, 0.62), (0.48, 0.72),
        (0.48, 0.65), (0.47, 0.54), (0.53, 0.59), (0.54, 0.70),
        (0.56, 0.68), (0.55, 0.57), (0.61, 0.62), (0.61, 0.72),
        (0.64, 0.72), (0.63, 0.62), (0.68, 0.66), (0.67, 0.76),
    ]
    return DetectedHand("right", _points(values), confidence)


def thumbs_up(*, confidence: float = 0.99) -> DetectedHand:
    values = list((point.x, point.y) for point in fist().landmarks)
    values[1] = (0.45, 0.76)
    values[2] = (0.45, 0.62)
    values[3] = (0.45, 0.40)
    values[4] = (0.45, 0.17)
    return DetectedHand("right", _points(values), confidence)


def pinch(*, confidence: float = 0.99) -> DetectedHand:
    values = list((point.x, point.y) for point in open_palm().landmarks)
    values[1] = (0.43, 0.76)
    values[2] = (0.42, 0.58)
    values[3] = (0.41, 0.36)
    values[4] = (0.405, 0.15)
    return DetectedHand("right", _points(values), confidence)


def frame(hand: DetectedHand | None, timestamp: float) -> HandFrame:
    hands = () if hand is None else (hand,)
    return HandFrame(timestamp, hands, 1280, 720)
