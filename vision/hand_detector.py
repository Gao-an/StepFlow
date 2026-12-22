"""Hand detector interface, development mock, and the MediaPipe implementation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from time import monotonic
from typing import Any
from urllib.request import urlopen

from models.hand import DetectedHand, HandFrame, HandLandmark
from vision.mediapipe_bridge import from_mediapipe_result

# Official Google-hosted model used by the MediaPipe hand-landmarker task.
# 官方地址（storage.googleapis.com）在国内网络经常不可达，默认使用 jsDelivr 镜像；
# 模型已随仓库放在 resources/models/hand_landmarker.task，正常情况下不会触发下载。
DEFAULT_MODEL_URL = (
    "https://cdn.jsdelivr.net/gh/Akila-G05/Hand-Landmarks-Detection@main/"
    "hand_landmarker.task"
)
DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parent.parent / "resources" / "models" / "hand_landmarker.task"
)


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
    """MediaPipe Hands converted into the project's frozen ``HandFrame``.

    The detector tries the modern ``mediapipe.tasks`` hand-landmarker first and
    falls back to the legacy ``mediapipe.solutions.hands`` graph, because both
    are still shipped and which one exists depends on the wheel version.

    ``frame`` must be a BGR NumPy array like the one produced by
    :class:`vision.camera.OpenCVCamera`.  The camera already flips the image for
    the selfie preview, so handedness labels are swapped by default
    (``mirrored_input=True``) to match what the user sees.
    """

    def __init__(
        self,
        *,
        model_path: str | Path | None = None,
        model_url: str = DEFAULT_MODEL_URL,
        max_num_hands: int = 2,
        min_detection_confidence: float = 0.60,
        min_tracking_confidence: float = 0.50,
        mirrored_input: bool = True,
        min_confidence: float = 0.0,
        backend: str = "auto",
    ) -> None:
        if backend not in ("auto", "tasks", "legacy"):
            raise ValueError('backend must be "auto", "tasks" or "legacy"')
        self.model_path = Path(model_path) if model_path else DEFAULT_MODEL_PATH
        self.model_url = model_url
        self.max_num_hands = max_num_hands
        self.min_detection_confidence = min_detection_confidence
        self.min_tracking_confidence = min_tracking_confidence
        self.mirrored_input = mirrored_input
        self.min_confidence = min_confidence
        self.backend = backend
        self._backend: str | None = None
        self.active_backend: str | None = None
        self._landmarker: Any = None
        self._solutions_hands: Any = None
        self._cv2: Any = None

    # -- lifecycle ---------------------------------------------------------
    def open(self) -> None:
        """Load MediaPipe and build the underlying model once."""
        if self._landmarker is not None or self._solutions_hands is not None:
            return
        import cv2  # noqa: F401  (validates the dependency early)

        self._cv2 = cv2
        errors: list[str] = []
        if self.backend in ("auto", "tasks"):
            try:
                self._open_tasks_backend(cv2)
                return
            except Exception as exc:  # pragma: no cover - depends on wheel
                errors.append(f"tasks backend failed: {exc}")
        if self.backend in ("auto", "legacy"):
            try:
                self._open_legacy_backend()
                return
            except Exception as exc:  # pragma: no cover - depends on wheel
                errors.append(f"legacy backend failed: {exc}")
        raise RuntimeError("MediaPipe is unavailable. " + " | ".join(errors))

    def close(self) -> None:
        if self._landmarker is not None:
            close = getattr(self._landmarker, "close", None)
            if close is not None:
                close()
            self._landmarker = None
        if self._solutions_hands is not None:
            self._solutions_hands.close()
            self._solutions_hands = None
        self._backend = None
        self.active_backend = None

    # -- per-frame ---------------------------------------------------------
    def detect(self, frame: Any) -> HandFrame:
        if frame is None:
            return HandFrame(timestamp=monotonic())
        if self._landmarker is None and self._solutions_hands is None:
            self.open()

        cv2 = self._cv2
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width = frame.shape[:2]

        if self._backend == "tasks":
            result = self._detect_tasks(rgb)
        else:
            result = self._detect_legacy(rgb)

        frame_data = from_mediapipe_result(
            result,
            timestamp=monotonic(),
            frame_width=width,
            frame_height=height,
            mirrored=self.mirrored_input,
            min_confidence=self.min_confidence,
        )
        return HandFrame(
            timestamp=frame_data.timestamp,
            hands=frame_data.hands,
            frame_width=width,
            frame_height=height,
            annotated_frame=frame,
        )

    # -- backends ----------------------------------------------------------
    def _open_tasks_backend(self, cv2: Any) -> None:
        import mediapipe as mp

        try:  # mediapipe >= 0.10.x exposes both aliases
            from mediapipe.tasks.python import BaseOptions
        except ImportError:  # pragma: no cover - very old wheels
            from mediapipe.tasks.python.core.base_options import BaseOptions
        from mediapipe.tasks.python import vision

        model_path = self._ensure_model()
        # MediaPipe's native file loader can fail on Windows paths containing
        # non-ASCII characters. Passing the model as bytes avoids that boundary.
        model_asset_buffer = model_path.read_bytes()
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=model_asset_buffer),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=self.max_num_hands,
            min_hand_detection_confidence=self.min_detection_confidence,
            min_hand_presence_confidence=self.min_detection_confidence,
            min_tracking_confidence=self.min_tracking_confidence,
        )
        self._vision = vision
        self._mp_image = mp.Image
        self._image_format = mp.ImageFormat.SRGB
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._backend = "tasks"
        self.active_backend = "tasks"
        self._cv2 = cv2
        self._last_timestamp_ms = 0

    def _open_legacy_backend(self) -> None:
        import mediapipe as mp

        self._solutions_hands = mp.solutions.hands.Hands(
            static_image_mode=False,
            max_num_hands=self.max_num_hands,
            model_complexity=1,
            min_detection_confidence=self.min_detection_confidence,
            min_tracking_confidence=self.min_tracking_confidence,
        )
        self._backend = "legacy"
        self.active_backend = "legacy"

    def _detect_tasks(self, rgb: Any) -> Any:
        # The task requires strictly increasing timestamps in milliseconds.
        timestamp_ms = int(monotonic() * 1000)
        if timestamp_ms <= self._last_timestamp_ms:
            timestamp_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = timestamp_ms
        image = self._mp_image(image_format=self._image_format, data=rgb)
        return self._landmarker.detect_for_video(image, timestamp_ms)

    def _detect_legacy(self, rgb: Any) -> Any:
        return self._solutions_hands.process(rgb)

    def _ensure_model(self) -> Path:
        if self.model_path.exists() and self.model_path.stat().st_size > 0:
            return self.model_path
        self.model_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urlopen(self.model_url, timeout=120) as response:
                data = response.read()
        except Exception as exc:  # pragma: no cover - network dependent
            raise RuntimeError(
                f"Cannot download MediaPipe model to {self.model_path}: {exc}"
            ) from exc
        self.model_path.write_bytes(data)
        return self.model_path


def create_detector(
    use_mediapipe: bool = True,
    **kwargs: Any,
) -> HandDetector:
    """Factory used by scripts and the app wiring."""
    if use_mediapipe:
        return MediaPipeHandDetector(**kwargs)
    return MockHandDetector()
