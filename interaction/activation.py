"""Open-palm hold activation, command window and cooldown state."""

from dataclasses import dataclass, field
from enum import Enum


class GateState(str, Enum):
    IDLE = "idle"
    ACTIVATING = "activating"
    ACTIVE = "active"
    COOLDOWN = "cooldown"


@dataclass
class CommandGate:
    activation_hold_seconds: float = 0.60
    command_window_seconds: float = 3.0
    cooldown_seconds: float = 1.25
    state: GateState = GateState.IDLE
    state_started_at: float = 0.0
    hold_started_at: float | None = None
    _activation_latched: bool = field(default=False, init=False, repr=False)

    def activate(self, timestamp: float) -> None:
        self.state = GateState.ACTIVE
        self.state_started_at = timestamp
        self.hold_started_at = None

    def consume_command(self, timestamp: float) -> None:
        self.state = GateState.COOLDOWN
        self.state_started_at = timestamp
        self.hold_started_at = None

    def update(self, timestamp: float) -> GateState:
        elapsed = timestamp - self.state_started_at
        if (
            self.state is GateState.ACTIVE
            and elapsed + 1e-9 >= self.command_window_seconds
        ):
            self.state = GateState.IDLE
            self.state_started_at = timestamp
        elif (
            self.state is GateState.COOLDOWN
            and elapsed + 1e-9 >= self.cooldown_seconds
        ):
            self.state = GateState.IDLE
            self.state_started_at = timestamp
        return self.state

    def update_open_palm(self, is_open_palm: bool, timestamp: float) -> bool:
        """Update the hold detector and return True only on the activation edge."""
        self.update(timestamp)
        if not is_open_palm:
            self._activation_latched = False
            self.hold_started_at = None
            if self.state is GateState.ACTIVATING:
                self.state = GateState.IDLE
                self.state_started_at = timestamp
            return False

        if self.state in (GateState.ACTIVE, GateState.COOLDOWN):
            return False
        if self._activation_latched:
            return False

        if self.state is GateState.IDLE:
            self.state = GateState.ACTIVATING
            self.state_started_at = timestamp
            self.hold_started_at = timestamp
            return False

        if self.state is GateState.ACTIVATING:
            if self.hold_started_at is None:
                self.hold_started_at = timestamp
            if timestamp - self.hold_started_at + 1e-9 >= self.activation_hold_seconds:
                self.activate(timestamp)
                self._activation_latched = True
                return True
        return False

    def activation_progress(self, timestamp: float) -> float:
        if self.state is GateState.ACTIVE:
            return 1.0
        if self.state is not GateState.ACTIVATING or self.hold_started_at is None:
            return 0.0
        elapsed = max(0.0, timestamp - self.hold_started_at)
        return min(1.0, elapsed / self.activation_hold_seconds)

    def cooldown_remaining(self, timestamp: float) -> float:
        if self.state is not GateState.COOLDOWN:
            return 0.0
        elapsed = max(0.0, timestamp - self.state_started_at)
        return max(0.0, self.cooldown_seconds - elapsed)
