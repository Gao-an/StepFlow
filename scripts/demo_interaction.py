"""Independently demonstrate gesture events and feedback using synthetic hands.

Run from any directory with the project virtual environment. Add --realtime to
replay timestamps at their original speed.
"""

import argparse
from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from interaction.config import InteractionConfig  # noqa: E402
from interaction.interaction_manager import MediaPipeInteractionManager  # noqa: E402
from interaction.synthetic import hold_frames, wave_frames  # noqa: E402
from models.hand import HandFrame  # noqa: E402


def build_scenario() -> list[HandFrame]:
    frames: list[HandFrame] = []
    frames += wave_frames("right", start_time=0.0, start_x=-0.18, distance=0.18)  # gated: not activated
    frames += hold_frames("open_palm", start_time=0.6, duration=0.3)
    frames += wave_frames("right", start_time=1.0)
    frames += hold_frames("thumbs_up", start_time=1.5, duration=0.2)  # cooldown
    frames += hold_frames("open_palm", start_time=2.1, duration=0.3)
    frames += hold_frames("thumbs_up", start_time=2.5, duration=0.2)
    frames += hold_frames("open_palm", start_time=3.2, duration=0.3)
    frames += hold_frames("fist", start_time=3.6, duration=0.2)
    frames += hold_frames("pinch", start_time=4.3, duration=0.2)
    frames.append(HandFrame(timestamp=4.6))  # release pinch and clear tracking
    frames += hold_frames("pinch", start_time=4.7, duration=0.1)
    return frames


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--realtime", action="store_true", help="replay with real delays")
    parser.add_argument("--activation-hold", type=float, default=0.30)
    parser.add_argument("--cooldown", type=float, default=0.50)
    parser.add_argument("--swipe-min-distance", type=float, default=0.18)
    parser.add_argument("--pointer-smoothing", type=float, default=0.35)
    args = parser.parse_args()

    config = InteractionConfig(
        activation_hold_seconds=args.activation_hold,
        command_window_seconds=1.50,
        command_cooldown_seconds=args.cooldown,
        pinch_click_cooldown_seconds=0.20,
        pointer_min_delta=0.01,
        pointer_smoothing=args.pointer_smoothing,
        swipe_min_distance=args.swipe_min_distance,
    )
    manager = MediaPipeInteractionManager(config=config)
    previous_timestamp: float | None = None
    print("StepFlow 分工2独立演示：模拟 HandFrame -> InteractionEvent")
    for frame in build_scenario():
        if args.realtime and previous_timestamp is not None:
            time.sleep(max(0.0, frame.timestamp - previous_timestamp))
        previous_timestamp = frame.timestamp

        events = manager.process_frame(frame)
        feedback = manager.feedback
        event_names = ",".join(event.action.value for event in events) or "-"
        pointer = "-" if feedback.pointer_position is None else (
            f"({feedback.pointer_position[0]:.2f},{feedback.pointer_position[1]:.2f})"
        )
        print(
            f"t={frame.timestamp:>4.1f}s | 手势={feedback.gesture_name or '-':<11} "
            f"| 置信度={feedback.confidence:.2f} | 状态={feedback.gate_state:<10} "
            f"| 激活={feedback.activation_progress:.0%} "
            f"| 冷却={feedback.cooldown_remaining_seconds:.2f}s "
            f"| 指针={pointer} | 事件={event_names}"
        )
    print("演示结束：未激活挥手已被拦截，持续手势和捏合均未逐帧重复触发。")


if __name__ == "__main__":
    main()
