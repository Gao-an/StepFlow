"""Tunable parameters for gesture recognition and interaction filtering."""

from dataclasses import dataclass


@dataclass(frozen=True)
class InteractionConfig:
    """Interaction thresholds using normalized MediaPipe coordinates."""

    min_hand_confidence: float = 0.55
    min_command_confidence: float = 0.45

    finger_extended_angle_degrees: float = 140.0
    finger_curled_angle_degrees: float = 105.0
    thumb_extended_ratio: float = 0.95
    pinch_max_ratio: float = 0.38

    activation_hold_seconds: float = 0.60
    activation_position_tolerance: float = 0.05
    command_window_seconds: float = 3.0
    command_cooldown_seconds: float = 1.25
    pinch_click_cooldown_seconds: float = 0.35

    pointer_smoothing: float = 0.35
    pointer_min_delta: float = 0.003

    trajectory_max_points: int = 40
    swipe_min_distance: float = 0.18
    swipe_min_duration: float = 0.06
    swipe_max_duration: float = 1.20
    swipe_min_speed: float = 0.18
    swipe_min_direction_ratio: float = 1.40
    swipe_min_efficiency: float = 0.65
    swipe_min_direction_consistency: float = 0.65

    def __post_init__(self) -> None:
        for name in ("min_hand_confidence", "min_command_confidence"):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if not 0.0 < self.pointer_smoothing <= 1.0:
            raise ValueError("pointer_smoothing must be in (0, 1]")
        if self.trajectory_max_points < 2:
            raise ValueError("trajectory_max_points must be at least 2")
        for name in (
            "activation_hold_seconds",
            "activation_position_tolerance",
            "command_window_seconds",
            "command_cooldown_seconds",
            "swipe_min_distance",
            "swipe_min_duration",
            "swipe_max_duration",
            "swipe_min_speed",
        ):
            if getattr(self, name) <= 0.0:
                raise ValueError(f"{name} must be positive")
        if self.swipe_max_duration < self.swipe_min_duration:
            raise ValueError("swipe_max_duration must not be shorter than min duration")
