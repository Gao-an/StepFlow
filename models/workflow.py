"""Workflow domain models independent from UI and MediaPipe."""

from dataclasses import dataclass, field
from enum import Enum


class StepType(str, Enum):
    INSTRUCTION = "instruction"
    TIMED = "timed"
    CHECKLIST = "checklist"


class WorkflowStatus(str, Enum):
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"


@dataclass(frozen=True)
class WorkflowStep:
    id: str
    title: str
    instruction: str
    step_type: StepType = StepType.INSTRUCTION
    duration_seconds: int | None = None
    image_path: str | None = None
    required: bool = True
    checklist_items: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkflowDefinition:
    id: str
    name: str
    description: str
    steps: tuple[WorkflowStep, ...]
    version: int = 1


@dataclass(frozen=True)
class WorkflowState:
    workflow_id: str
    workflow_name: str
    current_step_index: int
    total_steps: int
    current_step: WorkflowStep
    status: WorkflowStatus
    completed_step_ids: frozenset[str] = field(default_factory=frozenset)
    timer_remaining_seconds: float | None = None

