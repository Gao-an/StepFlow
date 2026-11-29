"""Load and validate workflow JSON files."""

import json
from pathlib import Path

from models.workflow import StepType, WorkflowDefinition, WorkflowStep


def load_workflow(path: Path | str) -> WorkflowDefinition:
    source = Path(path)
    with source.open("r", encoding="utf-8") as file:
        document = json.load(file)

    raw_steps = document.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("A workflow must contain at least one step")

    steps = tuple(
        WorkflowStep(
            id=str(item["id"]),
            title=str(item["title"]),
            instruction=str(item.get("instruction", "")),
            step_type=StepType(item.get("type", "instruction")),
            duration_seconds=item.get("duration_seconds"),
            image_path=item.get("image_path"),
            required=bool(item.get("required", True)),
            checklist_items=tuple(item.get("checklist_items", [])),
        )
        for item in raw_steps
    )
    return WorkflowDefinition(
        id=str(document["id"]),
        name=str(document["name"]),
        description=str(document.get("description", "")),
        version=int(document.get("version", 1)),
        steps=steps,
    )

