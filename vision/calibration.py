"""Camera and hand-position calibration contracts."""

from dataclasses import dataclass

from models.hand import HandFrame


@dataclass(frozen=True)
class CalibrationResult:
    ready: bool
    message: str
    preferred_hand: str = "unknown"


def inspect_calibration_frame(frame: HandFrame) -> CalibrationResult:
    if not frame.hands:
        return CalibrationResult(False, "请将一只手完整放入摄像头画面")
    best_hand = max(frame.hands, key=lambda hand: hand.confidence)
    if best_hand.confidence < 0.60:
        return CalibrationResult(False, "手部关键点不稳定，请调整光线或距离")
    return CalibrationResult(True, "摄像头与手部识别状态正常", best_hand.handedness)

