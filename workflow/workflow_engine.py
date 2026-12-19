"""Pure workflow state machine; it has no MediaPipe or UI dependency.

WorkflowEngine 把 models.interaction.InteractionEvent 映射为流程操作，
输出 models.workflow.WorkflowState 快照。可选挂接：

- repository (services.storage.SQLiteStepFlowRepository)：每次状态变化自动保存进度，
  并支持重新打开程序后恢复上次进度（计时冻结，不倒扣关闭期间的时间）。
- history (services.history.SQLiteHistoryRecorder)：记录关键操作与执行历史。

暂停期间导航、完成与计时事件被忽略，只接受 PAUSE_RESUME。
"""

from models.interaction import InteractionAction, InteractionEvent
from models.workflow import (
    WorkflowDefinition,
    WorkflowState,
    WorkflowStatus,
)
from workflow.timer_manager import TimerManager

_NAVIGATION_ACTIONS = (
    InteractionAction.NEXT_STEP,
    InteractionAction.PREVIOUS_STEP,
    InteractionAction.COMPLETE_STEP,
    InteractionAction.START_TIMER,
)


class WorkflowEngine:
    def __init__(
        self,
        workflow: WorkflowDefinition,
        timers: TimerManager,
        repository=None,
        history=None,
        auto_save: bool = True,
        auto_restore: bool = False,
    ) -> None:
        if not workflow.steps:
            raise ValueError("Workflow must contain at least one step")
        self.workflow = workflow
        self.timers = timers
        self.repository = repository
        self.history = history
        self._auto_save = auto_save
        self._index = 0
        self._status = WorkflowStatus.READY
        self._completed: set[str] = set()
        self._expiry_notified: set[str] = set()
        if auto_restore and repository is not None:
            saved = repository.load_state(workflow.id)
            if saved is not None:
                self.restore_state(saved)

    # ---- 事件入口 ----

    def handle(self, event: InteractionEvent) -> None:
        """把 InteractionEvent 映射为流程操作；被忽略的事件只记录历史。"""
        action = event.action
        if action is InteractionAction.NEXT_STEP:
            self.next_step()
        elif action is InteractionAction.PREVIOUS_STEP:
            self.previous_step()
        elif action is InteractionAction.COMPLETE_STEP:
            self.complete_current_step()
        elif action is InteractionAction.PAUSE_RESUME:
            self.toggle_pause()
        elif action is InteractionAction.START_TIMER:
            self.start_current_timer()
        else:
            # ACTIVATE / READ_STEP / POINTER_* 等不改变流程状态
            return
        self._record_history(action.value, event.source)
        self._save_state()

    # ---- 流程操作 ----

    def _operable(self) -> bool:
        """READY 与 RUNNING 状态可执行导航；PAUSED 冻结、COMPLETED 结束。"""
        return self._status in (WorkflowStatus.READY, WorkflowStatus.RUNNING)

    def next_step(self) -> bool:
        if not self._operable():
            return False
        self._status = WorkflowStatus.RUNNING
        if self._index >= len(self.workflow.steps) - 1:
            return False
        self._index += 1
        return True

    def previous_step(self) -> bool:
        if not self._operable():
            return False
        self._status = WorkflowStatus.RUNNING
        if self._index <= 0:
            return False
        self._index -= 1
        return True

    def complete_current_step(self) -> bool:
        if not self._operable():
            return False
        current = self.workflow.steps[self._index]
        self._completed.add(current.id)
        if self._index == len(self.workflow.steps) - 1:
            self._status = WorkflowStatus.COMPLETED
            self.timers.discard(current.id)
        else:
            self._index += 1
            self._status = WorkflowStatus.RUNNING
        return True

    def toggle_pause(self) -> bool:
        """暂停或恢复。暂停时同时冻结当前步骤的计时。"""
        if self._status is WorkflowStatus.PAUSED:
            self._status = WorkflowStatus.RUNNING
            self.timers.resume(self.workflow.steps[self._index].id)
            return True
        if self._status is WorkflowStatus.COMPLETED:
            return False
        self._status = WorkflowStatus.PAUSED
        self.timers.pause(self.workflow.steps[self._index].id)
        return True

    def restart(self) -> bool:
        """重新开始：清空完成状态，回到第一步（未纳入 V1 手势事件，由界面按钮调用）。"""
        self.timers.discard(self.workflow.steps[self._index].id)
        self._completed.clear()
        self._expiry_notified.clear()
        self._index = 0
        self._status = WorkflowStatus.READY
        self._record_history("restart", "ui")
        self._save_state()
        return True

    # ---- 计时 ----

    def start_current_timer(self) -> bool:
        if not self._operable():
            return False
        step = self.workflow.steps[self._index]
        if step.duration_seconds is None:
            return False
        if self.timers.active(step.id) and not self.timers.expired(step.id):
            # 恢复进度后的计时继续，而不是重置为完整时长
            self.timers.resume(step.id)
        else:
            self.timers.start(step.id, step.duration_seconds)
        self._status = WorkflowStatus.RUNNING
        return True

    def timer_expired(self) -> bool:
        """当前步骤的计时是否已建立并归零。"""
        step = self.workflow.steps[self._index]
        if step.duration_seconds is None:
            return False
        return self.timers.expired(step.id)

    def consume_timer_expiry(self) -> bool:
        """读取并清除到时提醒标志；每个步骤只提醒一次，界面可据此播放提示音。"""
        if not self.timer_expired():
            return False
        step = self.workflow.steps[self._index]
        if step.id in self._expiry_notified:
            return False
        self._expiry_notified.add(step.id)
        self._record_history("timer_expired", "engine")
        return True

    # ---- 状态与持久化 ----

    def state(self) -> WorkflowState:
        step = self.workflow.steps[self._index]
        return WorkflowState(
            workflow_id=self.workflow.id,
            workflow_name=self.workflow.name,
            current_step_index=self._index,
            total_steps=len(self.workflow.steps),
            current_step=step,
            status=self._status,
            completed_step_ids=frozenset(self._completed),
            timer_remaining_seconds=self.timers.remaining(step.id),
        )

    def restore_state(self, saved: WorkflowState) -> bool:
        """恢复已保存的进度；数据不属于当前流程或已损坏时返回 False。

        计时恢复为暂停状态，剩余秒数与关闭前一致，
        通过 START_TIMER 继续倒计时（不会重置为完整时长）。
        """
        if saved is None or saved.workflow_id != self.workflow.id:
            return False
        known_ids = {step.id for step in self.workflow.steps}
        if not known_ids.issuperset(saved.completed_step_ids):
            return False
        if not 0 <= saved.current_step_index < len(self.workflow.steps):
            return False
        try:
            status = WorkflowStatus(saved.status)
        except ValueError:
            return False

        self._index = saved.current_step_index
        self._status = status
        self._completed = set(saved.completed_step_ids)
        self._expiry_notified = set()
        if status is WorkflowStatus.COMPLETED:
            self._completed = {step.id for step in self.workflow.steps}

        step = self.workflow.steps[self._index]
        if step.duration_seconds is not None and saved.timer_remaining_seconds is not None:
            remaining = max(0.0, float(saved.timer_remaining_seconds))
            if remaining < step.duration_seconds:
                self.timers.restore(step.id, step.duration_seconds, remaining)
        return True

    # ---- 内部 ----

    def _save_state(self) -> None:
        if self._auto_save and self.repository is not None:
            try:
                self.repository.save_state(self.state())
            except Exception:
                # 保存失败不阻断流程运行；恢复时已对损坏数据容错
                pass

    def _record_history(self, action: str, source: str) -> None:
        if self.history is None:
            return
        try:
            step = self.workflow.steps[self._index]
            self.history.record(
                workflow_id=self.workflow.id,
                action=action,
                step_index=self._index,
                step_title=step.title,
                detail=f"source={source}",
            )
        except Exception:
            # 历史记录失败不阻断流程运行
            pass
