"""Temporary console shell used while the PySide6 interface is developed."""

from interaction.interaction_manager import InteractionSource
from models.interaction import InteractionAction
from services.speech import SpeechService
from services.storage import SQLiteStepFlowRepository
from ui.runtime_view import format_state
from workflow.workflow_engine import WorkflowEngine


class ConsoleDemoApp:
    def __init__(
        self,
        engine: WorkflowEngine,
        interaction_source: InteractionSource,
        repository: SQLiteStepFlowRepository,
        speech: SpeechService,
    ) -> None:
        self.engine = engine
        self.interaction_source = interaction_source
        self.repository = repository
        self.speech = speech

    def run(self) -> None:
        print("StepFlow 模块化模拟流程已启动")
        print(format_state(self.engine.state()))
        for event in self.interaction_source.events():
            if event.action is InteractionAction.ACTIVATE:
                print("[交互] 命令模式已激活")
                continue
            if event.action is InteractionAction.READ_STEP:
                self.speech.speak(self.engine.state().current_step.instruction)
                continue
            self.engine.handle(event)
            state = self.engine.state()
            self.repository.save_state(state)
            print(f"[事件] {event.action.value} <- {event.source}")
            print(format_state(state))

