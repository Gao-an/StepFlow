"""Collect reproducible interaction statistics for experiments and reports."""

from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from interaction.interaction_manager import InteractionResult
from models.hand import HandFrame


@dataclass
class InteractionMetrics:
    frames: int = 0
    frames_with_hands: int = 0
    max_hands: int = 0
    gesture_frames: Counter[str] = field(default_factory=Counter)
    event_counts: Counter[str] = field(default_factory=Counter)
    confidence_total: float = 0.0
    confidence_samples: int = 0
    first_timestamp: float | None = None
    last_timestamp: float | None = None

    def observe(self, frame: HandFrame, result: InteractionResult) -> None:
        self.frames += 1
        self.first_timestamp = (
            frame.timestamp if self.first_timestamp is None else self.first_timestamp
        )
        self.last_timestamp = frame.timestamp
        if frame.hands:
            self.frames_with_hands += 1
            self.max_hands = max(self.max_hands, len(frame.hands))
        if result.feedback.gesture_name:
            self.gesture_frames[result.feedback.gesture_name] += 1
            self.confidence_total += result.feedback.confidence
            self.confidence_samples += 1
        for event in result.events:
            self.event_counts[event.action.value] += 1

    def summary(self) -> dict[str, Any]:
        duration = 0.0
        if self.first_timestamp is not None and self.last_timestamp is not None:
            duration = max(0.0, self.last_timestamp - self.first_timestamp)
        average_confidence = (
            self.confidence_total / self.confidence_samples
            if self.confidence_samples
            else 0.0
        )
        return {
            "frames": self.frames,
            "duration_seconds": round(duration, 3),
            "frames_with_hands": self.frames_with_hands,
            "hand_detection_frame_rate": round(
                self.frames_with_hands / self.frames if self.frames else 0.0, 4
            ),
            "max_hands": self.max_hands,
            "average_gesture_confidence": round(average_confidence, 4),
            "gesture_frames": dict(sorted(self.gesture_frames.items())),
            "event_counts": dict(sorted(self.event_counts.items())),
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.summary(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
