"""Convert raw MediaPipe results into the frozen ``HandFrame`` contract.

This module deliberately imports nothing from ``mediapipe``.  It only relies on
duck typing (``x``/``y``/``z`` attributes) so the conversion rules can be unit
tested on machines where MediaPipe is not installed, and so both the legacy
``solutions`` API and the newer ``tasks`` API can feed the same conversion.
"""

from time import monotonic
from typing import Any, Iterable, Protocol, Sequence

from models.hand import DetectedHand, HandFrame, HandLandmark


class _PointLike(Protocol):
    x: float
    y: float
    z: float


# MediaPipe reports handedness for the *image as it was given to the model*.
# The camera preview is mirrored (selfie view), so labels must be swapped back
# to match what the user sees.
_SWAP = {"left": "right", "right": "left", "unknown": "unknown"}


def flip_handedness(label: str) -> str:
    """Swap left/right for a mirrored preview; keep unknown untouched."""
    return _SWAP.get(label.lower(), "unknown")


def landmarks_to_hand_landmarks(points: Iterable[_PointLike]) -> tuple[HandLandmark, ...]:
    landmarks = tuple(
        HandLandmark(x=float(point.x), y=float(point.y), z=float(getattr(point, "z", 0.0)))
        for point in points
    )
    if len(landmarks) != 21:
        raise ValueError(
            f"MediaPipe returned {len(landmarks)} landmarks, expected the canonical 21"
        )
    return landmarks


def _label_and_score(category_like: Any) -> tuple[str, float]:
    """Read a MediaPipe Category / Classification / list wrapper."""
    # tasks API: list[Category] with category_name + score
    if hasattr(category_like, "category_name"):
        label = category_like.category_name or "unknown"
        return str(label).lower(), float(getattr(category_like, "score", 0.0))
    # legacy API: ClassificationList -> classification[0]
    classification = getattr(category_like, "classification", None)
    if classification:
        first = classification[0]
        return str(first.label).lower(), float(first.score)
    return "unknown", 0.0


def build_hand_frame(
    landmark_groups: Sequence[Iterable[_PointLike]],
    handedness_groups: Sequence[Sequence[Any]] | None,
    *,
    timestamp: float | None = None,
    frame_width: int = 0,
    frame_height: int = 0,
    mirrored: bool = True,
    min_confidence: float = 0.0,
) -> HandFrame:
    """Build a ``HandFrame`` from MediaPipe landmark/handedness groups."""
    hands: list[DetectedHand] = []
    groups = list(landmark_groups)
    handedness_groups = list(handedness_groups or [])

    for index, points in enumerate(groups):
        landmarks = landmarks_to_hand_landmarks(points)

        label = "unknown"
        score = 0.0
        if index < len(handedness_groups) and handedness_groups[index]:
            label, score = _label_and_score(handedness_groups[index][0])

        if mirrored:
            label = flip_handedness(label)

        if score < min_confidence:
            continue
        hands.append(
            DetectedHand(
                handedness=label,  # type: ignore[arg-type]
                landmarks=landmarks,
                confidence=max(0.0, min(1.0, score)),
            )
        )

    return HandFrame(
        timestamp=monotonic() if timestamp is None else timestamp,
        hands=tuple(hands),
        frame_width=frame_width,
        frame_height=frame_height,
    )


def from_mediapipe_result(
    result: Any,
    *,
    timestamp: float | None = None,
    frame_width: int = 0,
    frame_height: int = 0,
    mirrored: bool = True,
    min_confidence: float = 0.0,
) -> HandFrame:
    """Normalize a legacy ``solutions.hands`` or a ``tasks`` result object."""
    if result is None:
        return HandFrame(
            timestamp=monotonic() if timestamp is None else timestamp,
            frame_width=frame_width,
            frame_height=frame_height,
        )

    # tasks API
    if hasattr(result, "hand_landmarks"):
        return build_hand_frame(
            result.hand_landmarks,
            getattr(result, "handedness", None),
            timestamp=timestamp,
            frame_width=frame_width,
            frame_height=frame_height,
            mirrored=mirrored,
            min_confidence=min_confidence,
        )

    # legacy API
    if hasattr(result, "multi_hand_landmarks"):
        groups = result.multi_hand_landmarks or []
        return build_hand_frame(
            [group.landmark for group in groups],
            getattr(result, "multi_handedness", None),
            timestamp=timestamp,
            frame_width=frame_width,
            frame_height=frame_height,
            mirrored=mirrored,
            min_confidence=min_confidence,
        )

    raise TypeError(f"Unsupported MediaPipe result type: {type(result).__name__}")
