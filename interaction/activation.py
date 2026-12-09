"""Hold-to-activate gate for a short continuous-control session."""

from dataclasses import dataclass
from enum import Enum


class GateState(str, Enum):
    IDLE = "idle"
    ACTIVATING = "activating"
    ACTIVE = "active"
    COOLDOWN = "cooldown"


@dataclass
class CommandGate:
    activation_hold_seconds: float = 0.60
    command_window_seconds: float = 8.0
    cooldown_seconds: float = 0.80
    state: GateState = GateState.IDLE
    state_started_at: float = 0.0

    def __post_init__(self) -> None:
        if self.activation_hold_seconds <= 0:
            raise ValueError("activation_hold_seconds must be positive")
        if self.command_window_seconds <= 0:
            raise ValueError("command_window_seconds must be positive")
        if self.cooldown_seconds < 0:
            raise ValueError("cooldown_seconds cannot be negative")

    def observe_activation(self, observed: bool, timestamp: float) -> bool:
        """Update palm-hold state and return True only on activation."""
        self.update(timestamp)
        if self.state is GateState.IDLE:
            if observed:
                self.state = GateState.ACTIVATING
                self.state_started_at = timestamp
            return False

        if self.state is GateState.ACTIVATING:
            if not observed:
                self._set_state(GateState.IDLE, timestamp)
                return False
            if timestamp - self.state_started_at >= self.activation_hold_seconds:
                self._set_state(GateState.ACTIVE, timestamp)
                return True
        return False

    def activate(self, timestamp: float) -> None:
        """Activate directly; useful for keyboard tests and accessibility."""
        self._set_state(GateState.ACTIVE, timestamp)

    def consume_command(self, timestamp: float) -> None:
        if self.state is GateState.ACTIVE:
            self._set_state(GateState.COOLDOWN, timestamp)

    def touch(self, timestamp: float) -> None:
        """Keep an active continuous gesture session alive."""
        if self.state is GateState.ACTIVE:
            self.state_started_at = timestamp

    def update(self, timestamp: float) -> GateState:
        elapsed = max(0.0, timestamp - self.state_started_at)
        if self.state is GateState.ACTIVE and elapsed >= self.command_window_seconds:
            self._set_state(GateState.IDLE, timestamp)
        elif self.state is GateState.COOLDOWN and elapsed >= self.cooldown_seconds:
            # A command only pauses recognition briefly. Afterwards the same
            # control session remains active until its inactivity timeout.
            active_started_at = self.state_started_at + self.cooldown_seconds
            self.state = GateState.ACTIVE
            self.state_started_at = active_started_at
            if timestamp - active_started_at >= self.command_window_seconds:
                self._set_state(GateState.IDLE, timestamp)
        return self.state

    def activation_progress(self, timestamp: float) -> float:
        if self.state is GateState.ACTIVE:
            return 1.0
        if self.state is not GateState.ACTIVATING:
            return 0.0
        return min(
            1.0,
            max(0.0, timestamp - self.state_started_at) / self.activation_hold_seconds,
        )

    def cooldown_remaining(self, timestamp: float) -> float:
        if self.state is not GateState.COOLDOWN:
            return 0.0
        elapsed = max(0.0, timestamp - self.state_started_at)
        return max(0.0, self.cooldown_seconds - elapsed)

    def reset(self, timestamp: float = 0.0) -> None:
        self._set_state(GateState.IDLE, timestamp)

    def _set_state(self, state: GateState, timestamp: float) -> None:
        self.state = state
        self.state_started_at = timestamp
