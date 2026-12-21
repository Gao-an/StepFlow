"""Exponential moving average for landmark jitter reduction."""

from dataclasses import dataclass
from time import monotonic

from models.hand import DetectedHand, HandLandmark


class LandmarkSmoother:
    def __init__(self, alpha: float = 0.35) -> None:
        if not 0 < alpha <= 1:
            raise ValueError("alpha must be in (0, 1]")
        self.alpha = alpha
        self._previous: tuple[HandLandmark, ...] | None = None

    def update(self, landmarks: tuple[HandLandmark, ...]) -> tuple[HandLandmark, ...]:
        if len(landmarks) != 21:
            raise ValueError("landmarks must contain indexes 0 through 20")
        if self._previous is None:
            self._previous = landmarks
            return landmarks

        smoothed = tuple(
            HandLandmark(
                x=self.alpha * current.x + (1 - self.alpha) * previous.x,
                y=self.alpha * current.y + (1 - self.alpha) * previous.y,
                z=self.alpha * current.z + (1 - self.alpha) * previous.z,
            )
            for current, previous in zip(landmarks, self._previous, strict=True)
        )
        self._previous = smoothed
        return smoothed

    def reset(self) -> None:
        self._previous = None


@dataclass
class _SmootherEntry:
    smoother: LandmarkSmoother
    last_seen: float


class HandSmoother:
    """Per-hand exponential smoothing with a short memory after a miss.

    ``LandmarkSmoother`` smooths a stream of landmarks; this class keeps one
    such stream per hand label (left / right) so two hands never bleed into
    each other, and forgets a hand that has been absent for a moment so the
    next person does not inherit stale coordinates.
    """

    def __init__(self, alpha: float = 0.35, forget_after_seconds: float = 0.35) -> None:
        if not 0.0 < alpha <= 1.0:
            raise ValueError("alpha must be in (0, 1]")
        if forget_after_seconds < 0:
            raise ValueError("forget_after_seconds cannot be negative")
        self.alpha = alpha
        self.forget_after_seconds = forget_after_seconds
        self._entries: dict[str, _SmootherEntry] = {}

    def update(
        self, hands: tuple[DetectedHand, ...] | list[DetectedHand], timestamp: float | None = None
    ) -> tuple[DetectedHand, ...]:
        now = monotonic() if timestamp is None else timestamp
        self._forget(now)
        smoothed_hands: list[DetectedHand] = []
        used_keys: set[str] = set()

        for index, hand in enumerate(hands):
            key = self._key_for(hand, index, used_keys)
            used_keys.add(key)
            entry = self._entries.get(key)
            if entry is None:
                entry = _SmootherEntry(LandmarkSmoother(self.alpha), now)
                self._entries[key] = entry
            entry.last_seen = now
            smoothed_hands.append(
                DetectedHand(
                    handedness=hand.handedness,
                    landmarks=entry.smoother.update(hand.landmarks),
                    confidence=hand.confidence,
                )
            )

        return tuple(smoothed_hands)

    def reset(self) -> None:
        self._entries.clear()

    def visible_hand_count(self) -> int:
        return len(self._entries)

    def _forget(self, timestamp: float) -> None:
        stale = [
            key
            for key, entry in self._entries.items()
            if timestamp - entry.last_seen > self.forget_after_seconds
        ]
        for key in stale:
            del self._entries[key]

    @staticmethod
    def _key_for(hand: DetectedHand, index: int, used_keys: set[str]) -> str:
        label = hand.handedness if hand.handedness in ("left", "right") else "unknown"
        key = label
        if key in used_keys:
            key = f"{label}#{index}"
        return key
