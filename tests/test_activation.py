import unittest

from interaction.activation import CommandGate, GateState


class CommandGateTests(unittest.TestCase):
    def test_requires_continuous_hold(self) -> None:
        gate = CommandGate(activation_hold_seconds=0.6)
        self.assertFalse(gate.observe_activation(True, 0.0))
        self.assertEqual(gate.state, GateState.ACTIVATING)
        self.assertFalse(gate.observe_activation(False, 0.3))
        self.assertEqual(gate.state, GateState.IDLE)

    def test_command_cooldown_returns_to_active_session(self) -> None:
        gate = CommandGate(
            activation_hold_seconds=0.6,
            command_window_seconds=3.0,
            cooldown_seconds=1.0,
        )
        gate.observe_activation(True, 0.0)
        self.assertTrue(gate.observe_activation(True, 0.6))
        self.assertEqual(gate.state, GateState.ACTIVE)
        gate.consume_command(0.8)
        self.assertEqual(gate.state, GateState.COOLDOWN)
        gate.update(1.81)
        self.assertEqual(gate.state, GateState.ACTIVE)

    def test_active_session_expires_after_inactivity(self) -> None:
        gate = CommandGate(
            activation_hold_seconds=0.6,
            command_window_seconds=3.0,
            cooldown_seconds=1.0,
        )
        gate.activate(0.0)
        gate.consume_command(0.5)
        gate.update(1.5)
        self.assertEqual(gate.state, GateState.ACTIVE)
        gate.update(4.51)
        self.assertEqual(gate.state, GateState.IDLE)

    def test_long_gap_after_command_expires_instead_of_reactivating(self) -> None:
        gate = CommandGate(command_window_seconds=3.0, cooldown_seconds=1.0)
        gate.activate(0.0)
        gate.consume_command(0.5)
        gate.update(10.0)
        self.assertEqual(gate.state, GateState.IDLE)


if __name__ == "__main__":
    unittest.main()
