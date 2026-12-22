"""WorkflowEngine、TimerManager、自动保存与进度恢复测试。"""

import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from models.interaction import InteractionAction, InteractionEvent
from models.workflow import WorkflowStatus
from services.history import SQLiteHistoryRecorder
from services.storage import SQLiteStepFlowRepository
from workflow.timer_manager import TimerManager
from workflow.workflow_engine import WorkflowEngine
from workflow.workflow_loader import load_workflow

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def make_event(action: InteractionAction, source: str = "test") -> InteractionEvent:
    return InteractionEvent(action=action, confidence=1.0, timestamp=0.0, source=source)


class FakeClock:
    """手动推进的假时钟。"""

    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def load_demo_workflow():
    return load_workflow(PROJECT_ROOT / "resources" / "workflows" / "assembly_demo.json")


class TimerManagerTests(unittest.TestCase):
    def test_pause_freezes_remaining(self) -> None:
        clock = FakeClock()
        timers = TimerManager(time_func=clock)
        timers.start("s1", 10.0)
        clock.advance(3.0)
        self.assertAlmostEqual(timers.remaining("s1"), 7.0)
        timers.pause("s1")
        clock.advance(100.0)
        self.assertAlmostEqual(timers.remaining("s1"), 7.0)
        timers.resume("s1")
        clock.advance(2.0)
        self.assertAlmostEqual(timers.remaining("s1"), 5.0)

    def test_expired_and_active(self) -> None:
        clock = FakeClock()
        timers = TimerManager(time_func=clock)
        timers.start("s1", 5.0)
        self.assertTrue(timers.active("s1"))
        self.assertFalse(timers.expired("s1"))
        clock.advance(5.0)
        self.assertTrue(timers.expired("s1"))
        self.assertFalse(timers.active("missing"))
        self.assertFalse(timers.expired("missing"))

    def test_restore_keeps_remaining(self) -> None:
        clock = FakeClock()
        timers = TimerManager(time_func=clock)
        timers.restore("s1", 30.0, 12.0)
        self.assertAlmostEqual(timers.remaining("s1"), 12.0)
        clock.advance(60.0)
        self.assertAlmostEqual(timers.remaining("s1"), 12.0)  # 恢复后暂停
        timers.resume("s1")
        clock.advance(2.0)
        self.assertAlmostEqual(timers.remaining("s1"), 10.0)


class WorkflowEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workflow = load_demo_workflow()

    def test_complete_all_steps_reaches_completed(self) -> None:
        engine = WorkflowEngine(self.workflow, TimerManager())
        engine.handle(make_event(InteractionAction.COMPLETE_STEP))
        engine.handle(make_event(InteractionAction.COMPLETE_STEP))
        state = engine.state()
        self.assertEqual(state.status, WorkflowStatus.RUNNING)
        engine.handle(make_event(InteractionAction.COMPLETE_STEP))
        engine.handle(make_event(InteractionAction.COMPLETE_STEP))
        state = engine.state()
        self.assertEqual(state.status, WorkflowStatus.COMPLETED)
        self.assertEqual(len(state.completed_step_ids), 4)

    def test_first_step_cannot_go_back(self) -> None:
        engine = WorkflowEngine(self.workflow, TimerManager())
        self.assertFalse(engine.previous_step())
        self.assertEqual(engine.state().current_step_index, 0)

    def test_next_step_at_last_step_stays(self) -> None:
        engine = WorkflowEngine(self.workflow, TimerManager())
        for _ in range(10):
            engine.next_step()
        self.assertEqual(
            engine.state().current_step_index, len(self.workflow.steps) - 1
        )

    def test_pause_blocks_navigation_and_freezes_timer(self) -> None:
        clock = FakeClock()
        engine = WorkflowEngine(self.workflow, TimerManager(time_func=clock))
        engine.next_step()
        engine.next_step()  # hold_connection：30 秒计时步骤
        engine.handle(make_event(InteractionAction.START_TIMER))
        clock.advance(10.0)
        engine.handle(make_event(InteractionAction.PAUSE_RESUME))
        state = engine.state()
        self.assertEqual(state.status, WorkflowStatus.PAUSED)
        self.assertAlmostEqual(state.timer_remaining_seconds, 20.0)
        self.assertFalse(engine.next_step())
        self.assertFalse(engine.complete_current_step())
        clock.advance(50.0)  # 暂停期间计时冻结
        self.assertAlmostEqual(engine.state().timer_remaining_seconds, 20.0)
        engine.handle(make_event(InteractionAction.PAUSE_RESUME))
        clock.advance(2.0)
        self.assertAlmostEqual(engine.state().timer_remaining_seconds, 18.0)

    def test_restart_resets_everything(self) -> None:
        engine = WorkflowEngine(self.workflow, TimerManager())
        engine.handle(make_event(InteractionAction.COMPLETE_STEP))
        engine.restart()
        state = engine.state()
        self.assertEqual(state.current_step_index, 0)
        self.assertEqual(state.status, WorkflowStatus.READY)
        self.assertEqual(len(state.completed_step_ids), 0)

    def test_timer_expiry_notified_once(self) -> None:
        clock = FakeClock()
        engine = WorkflowEngine(self.workflow, TimerManager(time_func=clock))
        engine.next_step()
        engine.next_step()
        engine.handle(make_event(InteractionAction.START_TIMER))
        clock.advance(30.0)
        self.assertTrue(engine.timer_expired())
        self.assertTrue(engine.consume_timer_expiry())
        self.assertFalse(engine.consume_timer_expiry())  # 每步只提醒一次

    def test_paused_engine_ignores_navigation_events(self) -> None:
        engine = WorkflowEngine(self.workflow, TimerManager())
        engine.handle(make_event(InteractionAction.PAUSE_RESUME))
        index = engine.state().current_step_index
        engine.handle(make_event(InteractionAction.NEXT_STEP))
        engine.handle(make_event(InteractionAction.COMPLETE_STEP))
        self.assertEqual(engine.state().current_step_index, index)
        self.assertEqual(engine.state().status, WorkflowStatus.PAUSED)


class EnginePersistenceTests(unittest.TestCase):
    """验收标准：使用模拟事件走完流程；退出后重新打开恢复进度。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "test.db"
        self.workflow = load_demo_workflow()

    def test_autosave_and_reopen_restore(self) -> None:
        repository = SQLiteStepFlowRepository(self.db_path)
        repository.initialize()

        clock = FakeClock()
        engine = WorkflowEngine(
            self.workflow,
            TimerManager(time_func=clock),
            repository=repository,
            auto_save=True,
        )
        engine.handle(make_event(InteractionAction.COMPLETE_STEP))
        engine.handle(make_event(InteractionAction.NEXT_STEP))  # 计时步骤
        engine.handle(make_event(InteractionAction.START_TIMER))
        clock.advance(12.0)
        engine.handle(make_event(InteractionAction.PAUSE_RESUME))

        # 模拟重新打开程序：全新引擎从数据库恢复
        clock2 = FakeClock()
        engine2 = WorkflowEngine(
            self.workflow,
            TimerManager(time_func=clock2),
            repository=repository,
            auto_restore=True,
        )
        state = engine2.state()
        self.assertEqual(state.status, WorkflowStatus.PAUSED)
        self.assertEqual(state.current_step_index, 2)
        self.assertEqual(len(state.completed_step_ids), 1)
        self.assertAlmostEqual(state.timer_remaining_seconds, 18.0)
        # 继续倒计时不重置为完整时长
        engine2.handle(make_event(InteractionAction.PAUSE_RESUME))
        engine2.handle(make_event(InteractionAction.START_TIMER))
        clock2.advance(3.0)
        self.assertAlmostEqual(engine2.state().timer_remaining_seconds, 15.0)

    def test_restore_rejects_foreign_or_corrupt_state(self) -> None:
        engine = WorkflowEngine(self.workflow, TimerManager())
        self.assertFalse(engine.restore_state(None))
        repository = SQLiteStepFlowRepository(self.db_path)
        repository.initialize()
        # 写入损坏状态 JSON
        with closing(repository._connect()) as connection:
            connection.execute(
                "INSERT INTO session_state (workflow_id, state_json) VALUES (?, ?)",
                (self.workflow.id, "{broken"),
            )
            connection.commit()
        self.assertIsNone(repository.load_state(self.workflow.id))
        # 其他流程的进度不恢复
        from models.workflow import WorkflowState

        foreign = WorkflowState(
            workflow_id="other",
            workflow_name="other",
            current_step_index=0,
            total_steps=4,
            current_step=self.workflow.steps[0],
            status=WorkflowStatus.RUNNING,
        )
        self.assertFalse(engine.restore_state(foreign))

    def test_history_records_actions(self) -> None:
        repository = SQLiteStepFlowRepository(self.db_path)
        repository.initialize()
        history = SQLiteHistoryRecorder(self.db_path)
        engine = WorkflowEngine(
            self.workflow,
            TimerManager(),
            repository=repository,
            history=history,
        )
        engine.handle(make_event(InteractionAction.COMPLETE_STEP))
        engine.handle(make_event(InteractionAction.PAUSE_RESUME))
        engine.restart()
        entries = history.get_entries(self.workflow.id)
        actions = [entry.action for entry in entries]
        self.assertIn("complete_step", actions)
        self.assertIn("pause_resume", actions)
        self.assertIn("restart", actions)
        self.assertEqual(history.clear(self.workflow.id), len(entries))
        self.assertEqual(history.get_entries(self.workflow.id), [])


if __name__ == "__main__":
    unittest.main()
