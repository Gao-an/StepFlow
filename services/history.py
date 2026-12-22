"""Command and workflow completion history backed by SQLite.

与 SQLiteStepFlowRepository 共用同一个数据库文件（workflow_history 表）。
记录关键操作、步骤完成、暂停恢复与计时到时，供界面回放和报告统计。
"""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HistoryEntry:
    timestamp: str
    workflow_id: str
    action: str
    detail: str = ""
    step_index: int = -1
    step_title: str = ""


class SQLiteHistoryRecorder:
    """执行历史记录器；写入失败不应影响流程运行。"""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path)
        if not self._initialized:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS workflow_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workflow_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    step_index INTEGER NOT NULL DEFAULT -1,
                    step_title TEXT NOT NULL DEFAULT '',
                    detail TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_history_workflow
                    ON workflow_history(workflow_id, created_at);
                """
            )
            self._initialized = True
        return connection

    def record(
        self,
        workflow_id: str,
        action: str,
        step_index: int = -1,
        step_title: str = "",
        detail: str = "",
    ) -> None:
        """写入一条历史记录。"""
        with closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO workflow_history
                    (workflow_id, action, step_index, step_title, detail)
                VALUES (?, ?, ?, ?, ?)
                """,
                (workflow_id, action, int(step_index), step_title, detail),
            )
            connection.commit()

    def get_entries(self, workflow_id: str | None = None, limit: int = 200) -> list[HistoryEntry]:
        """按时间倒序查询历史记录，可限定单个流程。"""
        with closing(self._connect()) as connection:
            if workflow_id is None:
                rows = connection.execute(
                    "SELECT created_at, workflow_id, action, detail, step_index, step_title "
                    "FROM workflow_history ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT created_at, workflow_id, action, detail, step_index, step_title "
                    "FROM workflow_history WHERE workflow_id = ? "
                    "ORDER BY id DESC LIMIT ?",
                    (workflow_id, int(limit)),
                ).fetchall()
        return [
            HistoryEntry(
                timestamp=row[0],
                workflow_id=row[1],
                action=row[2],
                detail=row[3],
                step_index=row[4],
                step_title=row[5],
            )
            for row in rows
        ]

    def clear(self, workflow_id: str | None = None) -> int:
        """清空历史，可限定流程；返回删除条数。"""
        with closing(self._connect()) as connection:
            if workflow_id is None:
                cursor = connection.execute("DELETE FROM workflow_history")
            else:
                cursor = connection.execute(
                    "DELETE FROM workflow_history WHERE workflow_id = ?",
                    (workflow_id,),
                )
            connection.commit()
        return cursor.rowcount
