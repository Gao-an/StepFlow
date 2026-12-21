"""Frame-by-frame tracking pipeline for the workflow UI.

``HandTracker`` wires the pieces of the vision module together:

camera -> detector -> calibration filter -> smoothing -> optional overlay

It owns no GUI: the UI thread calls :meth:`read` in its refresh loop and shows
the returned ``TrackingUpdate``.  That keeps the Qt and console entry points
identical and makes the pipeline testable with a fake camera and fake detector.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from time import monotonic
from typing import TYPE_CHECKING

from models.hand import HandFrame
from vision.calibration import CalibrationProfile, filter_hands
from vision.hand_smoother import HandSmoother

if TYPE_CHECKING:  # pragma: no cover - typing only
    import numpy as np

    from config.settings import AppSettings
    from vision.camera import Camera
    from vision.hand_detector import HandDetector


STATUS_TRACKING = "tracking"
STATUS_WAITING = "waiting"
STATUS_LOST = "lost"
STATUS_STOPPED = "stopped"


@dataclass
class TrackingUpdate:
    """One processed camera frame plus its overlay and status."""

    frame_data: HandFrame
    annotated_frame: "np.ndarray | None" = None
    status: str = STATUS_WAITING
    fps: float = 0.0
    detail: str = ""

    @property
    def hand_count(self) -> int:
        return len(self.frame_data.hands)

    @property
    def has_hands(self) -> bool:
        return bool(self.frame_data.hands)


@dataclass
class _FpsMeter:
    window: int = 30
    _timestamps: deque[float] = field(default_factory=deque)

    def tick(self, now: float) -> float:
        self._timestamps.append(now)
        while len(self._timestamps) > self.window:
            self._timestamps.popleft()
        if len(self._timestamps) < 2:
            return 0.0
        elapsed = self._timestamps[-1] - self._timestamps[0]
        return (len(self._timestamps) - 1) / elapsed if elapsed > 0 else 0.0


class HandTracker:
    """Reads frames from a camera and turns them into smoothed ``HandFrame``s."""

    def __init__(
        self,
        camera: "Camera",
        detector: "HandDetector",
        *,
        calibration: CalibrationProfile | None = None,
        settings: "AppSettings | None" = None,
        smoother: HandSmoother | None = None,
        draw_overlay: bool = True,
    ) -> None:
        self.camera = camera
        self.detector = detector
        self.calibration = calibration or CalibrationProfile()
        self.settings = settings
        self.smoother = smoother or HandSmoother(
            alpha=self.calibration.smoothing_alpha,
            forget_after_seconds=0.35,
        )
        self.draw_overlay = draw_overlay
        self.mirror = (
            settings.mirror_preview
            if settings is not None
            else self.calibration.mirror_preview
        )
        self._fps = _FpsMeter()
        self._lost_since: float | None = None
        self._closed = False
        self._opened = False

    # -- lifecycle ---------------------------------------------------------
    def open(self) -> None:
        if self._opened:
            return
        self.camera.open()
        opener = getattr(self.detector, "open", None)
        if callable(opener):
            opener()
        self._closed = False
        self._opened = True

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._opened = False
        for closer in (getattr(self.detector, "close", None), self.camera.close):
            if not callable(closer):
                continue
            try:
                closer()
            except Exception:  # pragma: no cover - best effort cleanup
                pass

    def __enter__(self) -> "HandTracker":
        self.open()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -- per-frame ---------------------------------------------------------
    def read(self) -> TrackingUpdate:
        """Process one frame.  Returns a ``stopped`` update when the feed ends."""
        if self._closed:
            return TrackingUpdate(
                frame_data=HandFrame(timestamp=monotonic()), status=STATUS_STOPPED
            )

        ok, frame = self.camera.read()
        now = monotonic()
        fps = self._fps.tick(now)

        if not ok or frame is None:
            return TrackingUpdate(
                frame_data=HandFrame(timestamp=now),
                status=STATUS_STOPPED,
                fps=fps,
                detail="camera returned no frame",
            )

        detected = self.detector.detect(frame)
        hands = filter_hands(detected.hands, self.calibration)
        if self.calibration.smoothing_alpha < 1.0:
            hands = self.smoother.update(hands, now)

        height, width = frame.shape[:2]
        frame_data = HandFrame(
            timestamp=now,
            hands=hands,
            frame_width=width,
            frame_height=height,
        )
        status, detail = self._status_for(bool(hands), now)
        annotated = None
        if self.draw_overlay:
            annotated = self._draw(frame, frame_data, status, detail, fps)

        return TrackingUpdate(
            frame_data=frame_data,
            annotated_frame=annotated,
            status=status,
            fps=fps,
            detail=detail,
        )

    def _status_for(self, has_hands: bool, now: float) -> tuple[str, str]:
        if has_hands:
            self._lost_since = None
            return STATUS_TRACKING, ""
        if self._lost_since is None:
            self._lost_since = now
            return STATUS_LOST, ""
        if now - self._lost_since > 1.5:
            return STATUS_WAITING, "show a hand to start"
        return STATUS_LOST, ""

    def _draw(
        self,
        frame: "np.ndarray",
        frame_data: HandFrame,
        status: str,
        detail: str,
        fps: float,
    ) -> "np.ndarray":
        from vision.overlay import DebugStats, render

        stats = DebugStats(
            fps=fps,
            hand_count=len(frame_data.hands),
            status=status,
            detail=detail,
        )
        return render(frame, frame_data, stats, mirrored=self.mirror)
