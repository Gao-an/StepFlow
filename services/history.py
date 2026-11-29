"""Future home for command and workflow completion history."""

from dataclasses import dataclass


@dataclass(frozen=True)
class HistoryEntry:
    timestamp: str
    workflow_id: str
    action: str
    detail: str = ""

