"""Pure workflow state machine; it has no MediaPipe or UI dependency."""

from models.interaction import InteractionAction, InteractionEvent
from models.workflow import WorkflowDefinition, WorkflowState, WorkflowStatus
from workflow.timer_manager import TimerManager


class WorkflowEngine:
    def __init__(self, workflow: WorkflowDefinition, timers: TimerManager) -> None:
        if not workflow.steps:
            raise ValueError("Workflow must contain at least one step")
        self.workflow = workflow
        self.timers = timers
        self._index = 0
        self._status = WorkflowStatus.READY
        self._completed: set[str] = set()

    def handle(self, event: InteractionEvent) -> None:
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

    def next_step(self) -> None:
        self._status = WorkflowStatus.RUNNING
        self._index = min(self._index + 1, len(self.workflow.steps) - 1)

    def previous_step(self) -> None:
        self._status = WorkflowStatus.RUNNING
        self._index = max(0, self._index - 1)

    def complete_current_step(self) -> None:
        current = self.workflow.steps[self._index]
        self._completed.add(current.id)
        if self._index == len(self.workflow.steps) - 1:
            self._status = WorkflowStatus.COMPLETED
        else:
            self._index += 1
            self._status = WorkflowStatus.RUNNING

    def toggle_pause(self) -> None:
        if self._status is WorkflowStatus.PAUSED:
            self._status = WorkflowStatus.RUNNING
        elif self._status is not WorkflowStatus.COMPLETED:
            self._status = WorkflowStatus.PAUSED

    def start_current_timer(self) -> None:
        step = self.workflow.steps[self._index]
        if step.duration_seconds is not None:
            self.timers.start(step.id, step.duration_seconds)
            self._status = WorkflowStatus.RUNNING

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

