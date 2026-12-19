"""Application assembly.

Only this module should decide which concrete implementations are used.  Team
members can replace mocks without changing the workflow or UI contracts.
"""

from config.settings import AppSettings
from interaction.interaction_manager import DemoInteractionSource
from services.history import SQLiteHistoryRecorder
from services.speech import ConsoleSpeechService
from services.storage import SQLiteStepFlowRepository
from ui.main_window import ConsoleDemoApp
from workflow.timer_manager import TimerManager
from workflow.workflow_engine import WorkflowEngine
from workflow.workflow_loader import load_workflow


def create_demo_app() -> ConsoleDemoApp:
    settings = AppSettings()
    workflow = load_workflow(settings.demo_workflow_path)
    repository = SQLiteStepFlowRepository(settings.database_path)
    repository.initialize()
    repository.save_workflow(workflow)
    history = SQLiteHistoryRecorder(settings.database_path)

    engine = WorkflowEngine(
        workflow,
        TimerManager(),
        repository=repository,
        history=history,
        auto_restore=True,
    )
    return ConsoleDemoApp(
        engine=engine,
        interaction_source=DemoInteractionSource(),
        repository=repository,
        speech=ConsoleSpeechService(),
    )

