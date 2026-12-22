from __future__ import annotations

import unittest
from time import monotonic

from models.interaction import InteractionAction, InteractionEvent
from models.workflow import (
    StepType,
    WorkflowDefinition,
    WorkflowStatus,
    WorkflowStep,
)
from ui.live_controller import LiveController
from workflow.timer_manager import TimerManager
from workflow.workflow_engine import WorkflowEngine


class RecordingSpeech:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def speak(self, text: str) -> None:
        self.messages.append(text)


def make_workflow() -> WorkflowDefinition:
    return WorkflowDefinition(
        id="controller-test",
        name="控制器测试流程",
        description="用于测试 UI 输入映射",
        steps=(
            WorkflowStep(
                id="intro",
                title="第一步",
                instruction="先阅读操作说明。",
                step_type=StepType.INSTRUCTION,
            ),
            WorkflowStep(
                id="wait",
                title="等待三十秒",
                instruction="等待计时结束。",
                step_type=StepType.TIMED,
                duration_seconds=30,
            ),
            WorkflowStep(
                id="check",
                title="完成清单",
                instruction="确认所有物品准备完毕。",
                step_type=StepType.CHECKLIST,
                checklist_items=("物品 A", "物品 B"),
            ),
        ),
    )


def make_controller() -> tuple[LiveController, RecordingSpeech]:
    speech = RecordingSpeech()
    engine = WorkflowEngine(make_workflow(), TimerManager(), auto_save=False)
    return LiveController(engine=engine, speech=speech), speech


def event(action: InteractionAction) -> InteractionEvent:
    return InteractionEvent(
        action=action,
        confidence=1.0,
        timestamp=monotonic(),
        source="test",
    )


class LiveControllerTest(unittest.TestCase):
    def test_gesture_events_drive_workflow(self) -> None:
        controller, _ = make_controller()
        engine = controller.engine

        controller.dispatch(event(InteractionAction.NEXT_STEP))
        self.assertEqual(engine.state().current_step_index, 1)
        self.assertEqual(engine.state().status, WorkflowStatus.RUNNING)

        controller.dispatch(event(InteractionAction.START_TIMER))
        self.assertIsNotNone(engine.state().timer_remaining_seconds)

        controller.dispatch(event(InteractionAction.PAUSE_RESUME))
        self.assertEqual(engine.state().status, WorkflowStatus.PAUSED)
        paused_remaining = engine.state().timer_remaining_seconds

        # Paused workflow ignores navigation commands.
        controller.dispatch(event(InteractionAction.COMPLETE_STEP))
        self.assertEqual(engine.state().current_step_index, 1)
        self.assertEqual(engine.state().status, WorkflowStatus.PAUSED)

        controller.dispatch(event(InteractionAction.PAUSE_RESUME))
        self.assertEqual(engine.state().status, WorkflowStatus.RUNNING)
        self.assertLessEqual(
            engine.state().timer_remaining_seconds,
            paused_remaining,
        )

        controller.dispatch(event(InteractionAction.COMPLETE_STEP))
        self.assertEqual(engine.state().current_step_index, 2)
        controller.dispatch(event(InteractionAction.COMPLETE_STEP))
        self.assertEqual(engine.state().status, WorkflowStatus.COMPLETED)
        self.assertIn("全部步骤", controller.visible_notice())

    def test_read_step_uses_speech_without_changing_progress(self) -> None:
        controller, speech = make_controller()
        controller.dispatch(event(InteractionAction.READ_STEP))

        self.assertEqual(len(speech.messages), 1)
        self.assertIn("阅读操作说明", speech.messages[0])
        self.assertEqual(controller.engine.state().current_step_index, 0)

    def test_start_timer_on_plain_step_reports_without_timer(self) -> None:
        controller, _ = make_controller()
        controller.dispatch(event(InteractionAction.START_TIMER))

        self.assertIn("没有计时", controller.visible_notice())
        self.assertIsNone(controller.engine.state().timer_remaining_seconds)

    def test_keyboard_fallback_maps_common_keys(self) -> None:
        controller, _ = make_controller()

        self.assertTrue(controller.handle_key(ord("d")))
        self.assertEqual(controller.engine.state().current_step_index, 1)

        self.assertTrue(controller.handle_key(ord("a")))
        self.assertEqual(controller.engine.state().current_step_index, 0)

        self.assertTrue(controller.handle_key(13))
        self.assertEqual(controller.engine.state().current_step_index, 1)

        self.assertTrue(controller.handle_key(ord("r")))
        state = controller.engine.state()
        self.assertEqual(state.current_step_index, 0)
        self.assertEqual(state.status, WorkflowStatus.READY)

        self.assertFalse(controller.handle_key(ord("q")))

    def test_activation_and_pointer_events_do_not_mutate_steps(self) -> None:
        controller, _ = make_controller()
        controller.dispatch(event(InteractionAction.ACTIVATE))
        controller.dispatch(event(InteractionAction.POINTER_MOVE))
        controller.dispatch(event(InteractionAction.ZOOM_IMAGE))

        state = controller.engine.state()
        self.assertEqual(state.current_step_index, 0)
        self.assertEqual(state.status, WorkflowStatus.READY)
        self.assertTrue(controller.visible_notice())


if __name__ == "__main__":
    unittest.main()
