"""Hand detector interface and development mock."""

from abc import ABC, abstractmethod
from time import monotonic
from typing import Any

from models.hand import DetectedHand, HandFrame, HandLandmark


class HandDetector(ABC):
    @abstractmethod
    def detect(self, frame: Any) -> HandFrame:
        """Extract normalized hand landmarks from one image frame."""


class MockHandDetector(HandDetector):
    def detect(self, frame: Any) -> HandFrame:
        landmarks = {
            "wrist": HandLandmark(0.50, 0.72),
            "thumb_tip": HandLandmark(0.38, 0.45),
            "index_tip": HandLandmark(0.46, 0.24),
            "middle_tip": HandLandmark(0.53, 0.20),
            "ring_tip": HandLandmark(0.60, 0.25),
            "pinky_tip": HandLandmark(0.66, 0.34),
        }
        return HandFrame(
            timestamp=monotonic(),
            hands=[DetectedHand("right", landmarks, 0.98)],
            frame_width=1280,
            frame_height=720,
            annotated_frame=frame,
        )


class MediaPipeHandDetector(HandDetector):
    """Integration point owned by the vision teammate."""

    def detect(self, frame: Any) -> HandFrame:
        raise NotImplementedError("Implement MediaPipe Hands conversion to HandFrame")

