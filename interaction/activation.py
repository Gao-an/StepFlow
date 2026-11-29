"""Two-stage command activation and cooldown state."""

from dataclasses import dataclass
from enum import Enum


class GateState(str, Enum):
    IDLE = "idle"
    ACTIVE = "active"
    COOLDOWN = "cooldown"


@dataclass
class CommandGate:
    command_window_seconds: float = 3.0
    cooldown_seconds: float = 1.25
    state: GateState = GateState.IDLE
    state_started_at: float = 0.0

    def activate(self, timestamp: float) -> None:
        self.state = GateState.ACTIVE
        self.state_started_at = timestamp

    def consume_command(self, timestamp: float) -> None:
        self.state = GateState.COOLDOWN
        self.state_started_at = timestamp

    def update(self, timestamp: float) -> GateState:
        elapsed = timestamp - self.state_started_at
        if self.state is GateState.ACTIVE and elapsed >= self.command_window_seconds:
            self.state = GateState.IDLE
            self.state_started_at = timestamp
        elif self.state is GateState.COOLDOWN and elapsed >= self.cooldown_seconds:
            self.state = GateState.IDLE
            self.state_started_at = timestamp
        return self.state

