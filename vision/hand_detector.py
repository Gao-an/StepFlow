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
        # MediaPipe canonical landmark indexes 0 through 20.
        landmarks = tuple(
            HandLandmark(0.50 + (index % 4) * 0.03, 0.72 - index * 0.02)
            for index in range(21)
        )
        return HandFrame(
            timestamp=monotonic(),
            hands=(DetectedHand("right", landmarks, 0.98),),
            frame_width=1280,
            frame_height=720,
            annotated_frame=frame,
        )


class MediaPipeHandDetector(HandDetector):
    """Integration point owned by the vision teammate."""

    def detect(self, frame: Any) -> HandFrame:
        raise NotImplementedError("Implement MediaPipe Hands conversion to HandFrame")

