"""SQLite storage for workflow definitions and resumable session state.

- workflows 表保存流程定义（JSON 全文）。
- session_state 表保存每个流程的运行进度，按 workflow_id 覆盖更新。
- 读取损坏数据返回 None，不抛出异常，保证程序重新打开后仍可运行。
- 提供 V1 JSON 文件的导入与导出（导入经 workflow_loader 校验）。
"""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from enum import Enum
from pathlib import Path

from models.workflow import StepType, WorkflowDefinition, WorkflowState, WorkflowStep
from workflow.workflow_loader import load_workflow


def _json_default(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def _step_from_payload(item: dict) -> WorkflowStep:
    """把数据库中的步骤 JSON 还原为 WorkflowStep。"""
    return WorkflowStep(
        id=item["id"],
        title=item["title"],
        instruction=item.get("instruction", ""),
        step_type=StepType(item.get("step_type", StepType.INSTRUCTION.value)),
        duration_seconds=item.get("duration_seconds"),
        image_path=item.get("image_path"),
        required=item.get("required", True),
        checklist_items=tuple(item.get("checklist_items", ())),
    )


def _definition_from_payload(payload: dict) -> WorkflowDefinition:
    """把数据库中的定义 JSON 还原为 WorkflowDefinition。"""
    return WorkflowDefinition(
        id=payload["id"],
        name=payload.get("name", ""),
        description=payload.get("description", ""),
        version=payload.get("version", 1),
        steps=tuple(_step_from_payload(item) for item in payload.get("steps", ())),
    )


def _definition_to_document(workflow: WorkflowDefinition) -> dict:
    """导出为与 workflow_loader 兼容的 V1 JSON 文档。"""
    return {
        "id": workflow.id,
        "name": workflow.name,
        "description": workflow.description,
        "version": workflow.version,
        "steps": [
            {
                "id": step.id,
                "title": step.title,
                "instruction": step.instruction,
                "type": step.step_type.value,
                **({"duration_seconds": step.duration_seconds}
                   if step.duration_seconds is not None else {}),
                **({"image_path": step.image_path}
                   if step.image_path else {}),
                **({"required": step.required} if not step.required else {}),
                **({"checklist_items": list(step.checklist_items)}
                   if step.checklist_items else {}),
            }
            for step in workflow.steps
        ],
    }


class SQLiteStepFlowRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> sqlite3.Connection:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS workflows (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    definition_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS session_state (
                    workflow_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )

    # ---- 流程定义 ----

    def save_workflow(self, workflow: WorkflowDefinition) -> None:
        payload = json.dumps(
            asdict(workflow),
            ensure_ascii=False,
            default=_json_default,
        )
        with closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO workflows (id, name, definition_json)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    definition_json = excluded.definition_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (workflow.id, workflow.name, payload),
            )
            connection.commit()

    def load_workflow(self, workflow_id: str) -> WorkflowDefinition | None:
        """按 id 读取流程定义；不存在或数据损坏返回 None。"""
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT definition_json FROM workflows WHERE id = ?",
                (workflow_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            return _definition_from_payload(json.loads(row[0]))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            return None

    def list_workflows(self) -> list[dict]:
        """列出全部流程摘要，按更新时间倒序。"""
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT id, name, updated_at FROM workflows ORDER BY updated_at DESC"
            ).fetchall()
        return [
            {"id": row[0], "name": row[1], "updated_at": row[2]} for row in rows
        ]

    def delete_workflow(self, workflow_id: str) -> bool:
        """删除流程定义及其运行进度。"""
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "DELETE FROM workflows WHERE id = ?", (workflow_id,)
            )
            connection.execute(
                "DELETE FROM session_state WHERE workflow_id = ?", (workflow_id,)
            )
            connection.commit()
        return cursor.rowcount > 0

    def export_workflow(self, workflow_id: str, path: Path | str) -> Path:
        """把流程定义导出为 V1 格式 JSON 文件；流程不存在时抛出 KeyError。"""
        workflow = self.load_workflow(workflow_id)
        if workflow is None:
            raise KeyError(f"workflow not found: {workflow_id}")
        document = _definition_to_document(workflow)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(document, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return path

    def import_workflow(self, path: Path | str) -> WorkflowDefinition:
        """从 V1 格式 JSON 文件导入流程定义（经 workflow_loader 校验）并保存。"""
        workflow = load_workflow(path)
        self.save_workflow(workflow)
        return workflow

    # ---- 运行进度 ----

    def save_state(self, state: WorkflowState) -> None:
        payload = json.dumps(
            asdict(state),
            ensure_ascii=False,
            default=_json_default,
        )
        with closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO session_state (workflow_id, state_json)
                VALUES (?, ?)
                ON CONFLICT(workflow_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (state.workflow_id, payload),
            )
            connection.commit()

    def load_state(self, workflow_id: str) -> WorkflowState | None:
        """读取运行进度；不存在或数据损坏返回 None。"""
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT state_json FROM session_state WHERE workflow_id = ?",
                (workflow_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            payload = json.loads(row[0])
            return WorkflowState(
                workflow_id=payload["workflow_id"],
                workflow_name=payload.get("workflow_name", ""),
                current_step_index=int(payload["current_step_index"]),
                total_steps=int(payload["total_steps"]),
                current_step=_step_from_payload(payload["current_step"]),
                status=payload["status"],
                completed_step_ids=frozenset(payload.get("completed_step_ids", ())),
                timer_remaining_seconds=payload.get("timer_remaining_seconds"),
            )
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            return None

    def delete_state(self, workflow_id: str) -> bool:
        """清除运行进度（重新开始时可选调用）。"""
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "DELETE FROM session_state WHERE workflow_id = ?", (workflow_id,)
            )
            connection.commit()
        return cursor.rowcount > 0
