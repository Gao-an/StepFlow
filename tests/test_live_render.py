from __future__ import annotations

import unittest

import numpy as np

from models.workflow import StepType, WorkflowDefinition, WorkflowStep
from ui.live_app import (
    CAMERA_BOX,
    cover_frame,
    display_size_for_work_area,
    render_window,
)
from ui.live_controller import LiveController
from workflow.timer_manager import TimerManager
from workflow.workflow_engine import WorkflowEngine


def make_controller() -> LiveController:
    workflow = WorkflowDefinition(
        id="render-test",
        name="渲染测试流程",
        description="验证实时界面绘制",
        steps=(
            WorkflowStep(
                id="step-1",
                title="准备",
                instruction="准备测试物品。",
                step_type=StepType.INSTRUCTION,
            ),
        ),
    )
    engine = WorkflowEngine(workflow, TimerManager(), auto_save=False)
    return LiveController(engine=engine)


class LiveRenderTest(unittest.TestCase):
    def test_camera_frame_is_visible_inside_preview_card(self) -> None:
        controller = make_controller()
        canvas = np.zeros((900, 1600, 3), dtype=np.uint8)
        x1, y1, x2, y2 = CAMERA_BOX
        frame = np.zeros((y2 - y1, x2 - x1, 3), dtype=np.uint8)
        frame[:, :] = (0, 255, 0)

        rendered = render_window(
            canvas,
            controller,
            camera_status="",
            fps=10.0,
            camera_frame=frame,
        )

        center_x = (x1 + x2) // 2
        center_y = (y1 + y2) // 2
        pixel = rendered[center_y, center_x]
        self.assertEqual((int(pixel[0]), int(pixel[1]), int(pixel[2])), (0, 255, 0))

    def test_cover_frame_fills_preview_dimensions(self) -> None:
        frame = np.zeros((480, 640, 3), dtype=np.uint8)

        covered = cover_frame(frame, 848, 428)

        self.assertEqual(covered.shape[:2], (428, 848))

    def test_high_dpi_work_area_uses_large_initial_window(self) -> None:
        width, height = display_size_for_work_area(2880, 1704)

        self.assertGreater(width, 2400)
        self.assertGreater(height, 1300)
        self.assertLessEqual(width, 2880)
        self.assertLessEqual(height, 1704)


if __name__ == "__main__":
    unittest.main()
