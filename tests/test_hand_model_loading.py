from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from vision.hand_detector import MediaPipeHandDetector


class ModelLoadingTest(unittest.TestCase):
    def test_tasks_backend_receives_model_bytes(self) -> None:
        model_bytes = b"fake-hand-model" * 100

        with tempfile.TemporaryDirectory() as tmp:
            model_path = Path(tmp) / "模型.task"
            model_path.write_bytes(model_bytes)
            detector = MediaPipeHandDetector(model_path=model_path, backend="tasks")

            captured: dict[str, object] = {}

            class FakeBaseOptions:
                def __init__(self, **kwargs):
                    captured["base_options"] = self
                    self.kwargs = kwargs

            class FakeHandLandmarkerOptions:
                def __init__(self, **kwargs):
                    captured["options"] = kwargs

            class FakeHandLandmarker:
                @staticmethod
                def create_from_options(options):
                    captured["created_with"] = options
                    return object()

            fake_mediapipe = ModuleType("mediapipe")
            fake_mediapipe.Image = object
            fake_mediapipe.ImageFormat = SimpleNamespace(SRGB="srgb")

            fake_tasks = ModuleType("mediapipe.tasks")
            fake_python = ModuleType("mediapipe.tasks.python")
            fake_vision = ModuleType("mediapipe.tasks.python.vision")
            fake_python.BaseOptions = FakeBaseOptions
            fake_python.vision = fake_vision
            fake_vision.HandLandmarkerOptions = FakeHandLandmarkerOptions
            fake_vision.HandLandmarker = FakeHandLandmarker
            fake_vision.RunningMode = SimpleNamespace(VIDEO="video")

            modules = {
                "mediapipe": fake_mediapipe,
                "mediapipe.tasks": fake_tasks,
                "mediapipe.tasks.python": fake_python,
                "mediapipe.tasks.python.vision": fake_vision,
            }

            with patch.dict(sys.modules, modules):
                detector._open_tasks_backend(object())

            base_options = captured["base_options"]
            self.assertEqual(base_options.kwargs["model_asset_buffer"], model_bytes)
            self.assertNotIn("model_asset_path", base_options.kwargs)
            self.assertEqual(detector.active_backend, "tasks")
            detector.close()


if __name__ == "__main__":
    unittest.main()
