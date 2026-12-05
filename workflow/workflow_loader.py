"""Load and validate V1 workflow JSON files."""

import json
from pathlib import Path, PurePath
from typing import Any

from models.workflow import StepType, WorkflowDefinition, WorkflowStep


TOP_LEVEL_FIELDS = {"id", "name", "description", "version", "steps"}
STEP_FIELDS = {
    "id",
    "title",
    "instruction",
    "type",
    "duration_seconds",
    "image_path",
    "required",
    "checklist_items",
}


def _object(value: Any, location: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be a JSON object")
    return value


def _text(value: Any, location: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise ValueError(f"{location} must be a non-empty string")
    return value.strip() if not allow_empty else value


def _check_fields(document: dict[str, Any], allowed: set[str], location: str) -> None:
    unknown = set(document) - allowed
    if unknown:
        names = ", ".join(sorted(unknown))
        raise ValueError(f"{location} contains unknown fields: {names}")


def _project_relative_path(value: Any, location: str) -> str | None:
    if value is None:
        return None
    path_text = _text(value, location)
    path = PurePath(path_text)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"{location} must be relative to the StepFlow project root")
    return path_text.replace("\\", "/")


def load_workflow(path: Path | str) -> WorkflowDefinition:
    source = Path(path)
    with source.open("r", encoding="utf-8") as file:
        document = _object(json.load(file), "workflow")

    _check_fields(document, TOP_LEVEL_FIELDS, "workflow")
    workflow_id = _text(document.get("id"), "workflow.id")
    name = _text(document.get("name"), "workflow.name")
    description = _text(
        document.get("description", ""), "workflow.description", allow_empty=True
    )
    version = document.get("version", 1)
    if version != 1:
        raise ValueError(f"unsupported workflow version: {version!r}; expected 1")

    raw_steps = document.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("workflow.steps must contain at least one step")

    steps: list[WorkflowStep] = []
    step_ids: set[str] = set()
    for index, raw_step in enumerate(raw_steps):
        location = f"workflow.steps[{index}]"
        item = _object(raw_step, location)
        _check_fields(item, STEP_FIELDS, location)

        step_id = _text(item.get("id"), f"{location}.id")
        if step_id in step_ids:
            raise ValueError(f"duplicate step id: {step_id!r}")
        step_ids.add(step_id)

        try:
            step_type = StepType(item.get("type", StepType.INSTRUCTION.value))
        except ValueError as error:
            raise ValueError(f"{location}.type is not supported") from error

        duration = item.get("duration_seconds")
        if step_type is StepType.TIMED:
            if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
                raise ValueError(
                    f"{location}.duration_seconds must be a positive integer for timed steps"
                )
        elif duration is not None:
            raise ValueError(f"{location}.duration_seconds is only valid for timed steps")

        checklist = item.get("checklist_items", [])
        if not isinstance(checklist, list) or not all(
            isinstance(entry, str) and entry.strip() for entry in checklist
        ):
            raise ValueError(f"{location}.checklist_items must be a list of non-empty strings")
        if step_type is StepType.CHECKLIST and not checklist:
            raise ValueError(f"{location}.checklist_items cannot be empty for checklist steps")
        if step_type is not StepType.CHECKLIST and checklist:
            raise ValueError(f"{location}.checklist_items is only valid for checklist steps")

        required = item.get("required", True)
        if not isinstance(required, bool):
            raise ValueError(f"{location}.required must be true or false")

        steps.append(
            WorkflowStep(
                id=step_id,
                title=_text(item.get("title"), f"{location}.title"),
                instruction=_text(
                    item.get("instruction", ""),
                    f"{location}.instruction",
                    allow_empty=True,
                ),
                step_type=step_type,
                duration_seconds=duration,
                image_path=_project_relative_path(
                    item.get("image_path"), f"{location}.image_path"
                ),
                required=required,
                checklist_items=tuple(entry.strip() for entry in checklist),
            )
        )

    return WorkflowDefinition(
        id=workflow_id,
        name=name,
        description=description,
        version=version,
        steps=tuple(steps),
    )
