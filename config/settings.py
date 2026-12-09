"""Centralized settings shared by every module."""

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class AppSettings:
    camera_id: int = 0
    mirror_preview: bool = True
    min_hand_confidence: float = 0.60
    landmark_smoothing_alpha: float = 0.35
    activation_hold_seconds: float = 0.60
    command_window_seconds: float = 8.0
    command_cooldown_seconds: float = 0.80
    pinch_threshold: float = 0.38
    swipe_min_distance: float = 0.14
    static_command_hold_seconds: float = 0.30
    pointer_smoothing: float = 0.35
    database_path: Path = PROJECT_ROOT / "data" / "stepflow.db"
    workflow_directory: Path = PROJECT_ROOT / "resources" / "workflows"
    hand_model_path: Path = PROJECT_ROOT / "resources" / "models" / "hand_landmarker.task"
    demo_workflow_path: Path = (
        PROJECT_ROOT / "resources" / "workflows" / "assembly_demo.json"
    )

