"""SQLite storage for workflow definitions and resumable session state."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from enum import Enum
from pathlib import Path

from models.workflow import WorkflowDefinition, WorkflowState


def _json_default(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


class SQLiteStepFlowRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path)
        try:
            # sqlite3's own context manager handles transactions but not closing.
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connect() as connection:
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

    def save_workflow(self, workflow: WorkflowDefinition) -> None:
        payload = json.dumps(
            asdict(workflow),
            ensure_ascii=False,
            default=_json_default,
        )
        with self._connect() as connection:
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

    def save_state(self, state: WorkflowState) -> None:
        payload = json.dumps(
            asdict(state),
            ensure_ascii=False,
            default=_json_default,
        )
        with self._connect() as connection:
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

