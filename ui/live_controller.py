"""UI/runtime controller that connects gesture events to the workflow engine.

The controller is intentionally independent from OpenCV and Qt.  Both camera
gestures and keyboard/mouse fallback controls produce the same
``InteractionEvent`` objects, so tests can verify application behavior without
opening a camera or a window.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from time import monotonic
from typing import Any

from interaction.interaction_manager import MediaPipeInteractionManager
from models.interaction import (
    InteractionAction,
    InteractionEvent,
    InteractionFeedback,
)
from services.speech import ConsoleSpeechService, SpeechService
from workflow.workflow_engine import WorkflowEngine


ACTION_LABELS_ZH = {
    InteractionAction.ACTIVATE: "手势控制已激活",
    InteractionAction.NEXT_STEP: "下一步",
    InteractionAction.PREVIOUS_STEP: "上一步",
    InteractionAction.COMPLETE_STEP: "完成当前步骤",
    InteractionAction.PAUSE_RESUME: "暂停 / 继续",
    InteractionAction.START_TIMER: "开始计时",
    InteractionAction.READ_STEP: "朗读步骤",
    InteractionAction.POINTER_CLICK: "点击",
    InteractionAction.ZOOM_IMAGE: "缩放图片",
    InteractionAction.CANCEL: "取消",
}

GATE_LABELS_ZH = {
    "idle": "待激活：张开手掌并保持",
    "activating": "正在识别张掌保持",
    "active": "命令模式已激活",
    "cooldown": "冷却中",
}

# OpenCV waitKeyEx special key codes on Windows.
KEY_LEFT = 2424832
KEY_RIGHT = 2555904
KEY_UP = 2490368
KEY_DOWN = 2621440


@dataclass
class Notice:
    text: str
    created_at: float
    ttl_seconds: float = 2.2

    def visible(self, now: float) -> bool:
        return now - self.created_at < self.ttl_seconds


@dataclass
class LiveController:
    """Dispatch input events and retain only UI-facing transient state."""

    engine: WorkflowEngine
    speech: SpeechService | None = None
    interaction_manager: MediaPipeInteractionManager | None = None
    last_command: str = "等待操作"
    last_feedback: InteractionFeedback = field(default_factory=InteractionFeedback)
    notice: Notice | None = None
    timer_alarm_pending: bool = False

    def __post_init__(self) -> None:
        if self.speech is None:
            self.speech = ConsoleSpeechService()

    def notify(self, text: str, ttl: float = 2.2) -> None:
        self.notice = Notice(text=text, created_at=monotonic(), ttl_seconds=ttl)

    def visible_notice(self, now: float | None = None) -> str:
        now = monotonic() if now is None else now
        if self.notice is not None and self.notice.visible(now):
            return self.notice.text
        return ""

    def process_hand_frame(self, frame: Any) -> Any | None:
        """Run gesture recognition and dispatch all confirmed events."""
        if self.interaction_manager is None:
            return None
        result = self.interaction_manager.process(frame)
        self.last_feedback = result.feedback
        for event in result.events:
            self.dispatch(event)
        return result

    def dispatch(self, event: InteractionEvent) -> None:
        action = event.action

        if action is InteractionAction.ACTIVATE:
            self.last_command = "激活"
            self.notify("命令模式已激活：挥手、点赞或握拳")
            return

        if action is InteractionAction.READ_STEP:
            state = self.engine.state()
            self.speech.speak(state.current_step.instruction)
            self.last_command = "朗读"
            self.notify("正在朗读当前步骤")
            return

        if action is InteractionAction.POINTER_MOVE:
            # Pointer movement is high-frequency and does not change workflow state.
            return

        if action is InteractionAction.ZOOM_IMAGE:
            self.last_command = "缩放"
            self.notify("步骤图片已缩放")
            return

        if action is InteractionAction.POINTER_CLICK:
            # The OpenCV fallback currently uses keyboard shortcuts; click events
            # are accepted so future on-screen buttons share the same path.
            self.last_command = "点击"
            return

        before = self.engine.state()
        if action is InteractionAction.PAUSE_RESUME:
            self.engine.handle(event)
            after = self.engine.state()
            if after.status.value == "paused":
                message = "流程已暂停，按 P 或握拳继续"
            elif before.status.value == "paused":
                message = "已继续运行"
            else:
                message = "当前状态不允许暂停"
            self.last_command = ACTION_LABELS_ZH.get(action, action.value)
            self.notify(message)
            return

        self.engine.handle(event)
        after = self.engine.state()
        label = ACTION_LABELS_ZH.get(action, action.value)
        self.last_command = label

        if action is InteractionAction.COMPLETE_STEP and after.status.value == "completed":
            self.notify("全部步骤已完成", 4.0)
        elif action is InteractionAction.START_TIMER:
            current_step = before.current_step
            if current_step.duration_seconds is None:
                self.notify("该步骤没有计时要求")
            elif before.status.value == "paused":
                self.notify("流程已暂停，请先恢复后再计时")
            elif after.status.value == "running":
                self.notify("计时已开始")
            else:
                self.notify("当前状态不能开始计时")
        elif action is InteractionAction.NEXT_STEP and after.current_step_index == before.current_step_index:
            self.notify("已经是最后一步，可使用点赞完成整个流程")
        elif action is InteractionAction.PREVIOUS_STEP and after.current_step_index == before.current_step_index:
            self.notify("已经是第一步")
        else:
            self.notify(label)

    def handle_key(self, key: int) -> bool:
        """Handle a keyboard fallback event. Return False when window should close."""
        if key in (27, ord("q"), ord("Q")):
            return False

        action = self.key_to_action(key)
        if action == "restart":
            self.engine.restart()
            self.last_command = "重新开始"
            self.notify("流程已重置到第一步")
            return True
        if action is None:
            return True

        event = InteractionEvent(
            action=action,
            confidence=1.0,
            timestamp=monotonic(),
            source="keyboard",
        )
        self.dispatch(event)
        return True

    @staticmethod
    def key_to_action(key: int) -> InteractionAction | str | None:
        if key in (KEY_RIGHT, ord("d"), ord("D")):
            return InteractionAction.NEXT_STEP
        if key in (KEY_LEFT, ord("a"), ord("A")):
            return InteractionAction.PREVIOUS_STEP
        if key in (13, 32, ord("e"), ord("E")):
            return InteractionAction.COMPLETE_STEP
        if key in (ord("t"), ord("T")):
            return InteractionAction.START_TIMER
        if key in (ord("p"), ord("P")):
            return InteractionAction.PAUSE_RESUME
        if key in (ord("c"), ord("C")):
            return InteractionAction.READ_STEP
        if key in (ord("r"), ord("R")):
            return "restart"
        return None

    def poll_timer_alarm(self) -> bool:
        if self.engine.consume_timer_expiry():
            self.timer_alarm_pending = True
            self.notify("计时结束，请检查当前步骤", 4.0)
            return True
        return False

    def clear_timer_alarm(self) -> None:
        self.timer_alarm_pending = False
