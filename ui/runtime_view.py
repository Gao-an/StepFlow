"""Presentation helpers shared by console and future desktop UI."""

from models.workflow import WorkflowState


def format_state(state: WorkflowState) -> str:
    step_number = state.current_step_index + 1
    timer = (
        ""
        if state.timer_remaining_seconds is None
        else f" | 剩余 {state.timer_remaining_seconds:.0f} 秒"
    )
    return (
        f"[{state.workflow_name}] 步骤 {step_number}/{state.total_steps} | "
        f"{state.current_step.title} | 状态: {state.status.value}{timer}"
    )

