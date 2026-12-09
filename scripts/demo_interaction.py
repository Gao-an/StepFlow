"""Run the member-two pipeline with synthetic landmarks, no camera required."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from interaction.interaction_manager import MediaPipeInteractionManager
from tests.hand_fixtures import frame, open_palm, thumbs_up


def show(label: str, result) -> None:
    actions = [event.action.value for event in result.events]
    print(
        f"{label:<16} gate={result.feedback.gate_state:<10} "
        f"gesture={str(result.feedback.gesture_name):<12} "
        f"progress={result.feedback.activation_progress:.2f} "
        f"events={actions}"
    )


def main() -> None:
    manager = MediaPipeInteractionManager()
    sequence = [
        ("张掌开始", open_palm(), 0.00),
        ("继续保持", open_palm(), 0.30),
        ("激活成功", open_palm(), 0.61),
        ("挥手轨迹1", open_palm(offset_x=0.00), 0.70),
        ("挥手轨迹2", open_palm(offset_x=0.08), 0.82),
        ("挥手轨迹3", open_palm(offset_x=0.16), 0.94),
        ("向右挥手", open_palm(offset_x=0.25), 1.06),
        ("冷却中", open_palm(offset_x=0.30), 1.20),
        ("仍保持激活", open_palm(), 1.90),
        ("点赞开始", thumbs_up(), 2.00),
        ("点赞完成", thumbs_up(), 2.31),
    ]
    for label, hand, timestamp in sequence:
        show(label, manager.process(frame(hand, timestamp)))


if __name__ == "__main__":
    main()
