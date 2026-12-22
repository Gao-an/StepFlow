"""Build valid V1 workflow JSON files without the unfinished visual editor.

The builder intentionally emits the same schema consumed by
``workflow.workflow_loader`` and validates the saved file by loading it again.
It does not change workflow runtime behavior.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from models.workflow import StepType
from workflow.workflow_loader import load_workflow


def build_step(
    step_id: str,
    title: str,
    instruction: str,
    step_type: str | StepType = StepType.INSTRUCTION,
    duration_seconds: int | None = None,
    checklist_items: Iterable[str] | None = None,
    image_path: str | None = None,
    required: bool = True,
) -> dict[str, Any]:
    """Create one JSON-safe step dictionary."""
    try:
        type_value = step_type.value if isinstance(step_type, StepType) else StepType(step_type).value
    except ValueError as exc:
        raise ValueError(f"不支持的步骤类型：{step_type!r}") from exc

    items = [str(item).strip() for item in (checklist_items or []) if str(item).strip()]
    if type_value == StepType.TIMED.value:
        if duration_seconds is None:
            raise ValueError("计时步骤必须填写 duration_seconds")
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int):
            raise ValueError("duration_seconds 必须是正整数秒")
        if duration_seconds <= 0:
            raise ValueError("duration_seconds 必须大于 0")
    elif duration_seconds is not None:
        raise ValueError("只有计时步骤才能填写 duration_seconds")

    if type_value == StepType.CHECKLIST.value and not items:
        raise ValueError("清单步骤至少需要一个清单项")
    if type_value != StepType.CHECKLIST.value and items:
        raise ValueError("只有清单步骤才能填写 checklist_items")

    return {
        "id": step_id.strip(),
        "title": title.strip(),
        "instruction": instruction.strip(),
        "type": type_value,
        "duration_seconds": duration_seconds,
        "image_path": image_path,
        "required": bool(required),
        "checklist_items": items,
    }


def build_workflow_document(
    workflow_id: str,
    name: str,
    description: str,
    steps: Iterable[dict[str, Any]],
    version: int = 1,
) -> dict[str, Any]:
    """Create the top-level workflow JSON document."""
    document = {
        "id": workflow_id.strip(),
        "name": name.strip(),
        "description": description.strip(),
        "version": version,
        "steps": list(steps),
    }
    if not document["id"]:
        raise ValueError("流程 id 不能为空")
    if not document["name"]:
        raise ValueError("流程名称不能为空")
    if not document["steps"]:
        raise ValueError("至少需要一个步骤")
    return document


def save_workflow_document(document: dict[str, Any], output_path: Path | str) -> Path:
    """Write JSON and validate it through the production loader."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    # Validate before writing when possible; load_workflow also catches schema errors.
    path.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    load_workflow(path)
    return path
