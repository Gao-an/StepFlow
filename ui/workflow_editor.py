"""Workflow editor service contract for the PySide6 editor window."""

from models.workflow import WorkflowDefinition


class WorkflowEditor:
    def create(self) -> WorkflowDefinition:
        raise NotImplementedError("Implement editor form and validation in PySide6")

    def edit(self, workflow: WorkflowDefinition) -> WorkflowDefinition:
        raise NotImplementedError("Implement editor form and validation in PySide6")

