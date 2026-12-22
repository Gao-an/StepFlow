"""Camera abstraction and OpenCV implementation."""

from abc import ABC, abstractmethod
from typing import Any


class Camera(ABC):
    @abstractmethod
    def open(self) -> None:
        """Open the camera resource."""

    @abstractmethod
    def read(self) -> tuple[bool, Any]:
        """Return ``(success, frame)``."""

    @abstractmethod
    def close(self) -> None:
        """Release the camera resource."""


class OpenCVCamera(Camera):
    def __init__(self, camera_id: int = 0, mirror: bool = True) -> None:
        self.camera_id = camera_id
        self.mirror = mirror
        self._capture = None

    def open(self) -> None:
        import cv2

        self._capture = cv2.VideoCapture(self.camera_id)
        if not self._capture.isOpened():
            raise RuntimeError(f"Cannot open camera {self.camera_id}")
        # Request a wider preview when the webcam supports 720p; drivers that
        # do not support these values simply keep their default mode.
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    def read(self) -> tuple[bool, Any]:
        if self._capture is None:
            raise RuntimeError("Camera has not been opened")
        ok, frame = self._capture.read()
        if ok and self.mirror:
            import cv2

            frame = cv2.flip(frame, 1)
        return ok, frame

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

