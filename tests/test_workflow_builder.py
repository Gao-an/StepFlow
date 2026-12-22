from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from workflow.workflow_builder import (
    build_step,
    build_workflow_document,
    save_workflow_document,
)
from workflow.workflow_loader import load_workflow


class WorkflowBuilderTest(unittest.TestCase):
    def test_build_and_save_valid_mixed_workflow(self) -> None:
        document = build_workflow_document(
            workflow_id="builder-test",
            name="构建器测试",
            description="包含三种步骤",
            steps=[
                build_step("intro", "说明", "先阅读说明。"),
                build_step("wait", "等待", "等待 10 秒。", "timed", duration_seconds=10),
                build_step(
                    "check",
                    "检查",
                    "确认材料。",
                    "checklist",
                    checklist_items=["材料 A", "材料 B"],
                ),
            ],
        )

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "flow.json"
            saved = save_workflow_document(document, path)
            loaded = load_workflow(saved)

            self.assertTrue(saved.exists())
            self.assertEqual(loaded.id, "builder-test")
            self.assertEqual(len(loaded.steps), 3)
            self.assertEqual(loaded.steps[1].duration_seconds, 10)
            self.assertEqual(loaded.steps[2].checklist_items, ("材料 A", "材料 B"))

            raw = json.loads(saved.read_text(encoding="utf-8"))
            self.assertEqual(raw["steps"][0]["type"], "instruction")

    def test_reject_invalid_timed_duration(self) -> None:
        with self.assertRaises(ValueError):
            build_step("bad", "错误计时", "", "timed", duration_seconds=0)

    def test_reject_checklist_items_on_plain_step(self) -> None:
        with self.assertRaises(ValueError):
            build_step(
                "bad",
                "错误清单",
                "",
                "instruction",
                checklist_items=["不应存在"],
            )

    def test_reject_empty_workflow(self) -> None:
        with self.assertRaises(ValueError):
            build_workflow_document("id", "名称", "", [])


if __name__ == "__main__":
    unittest.main()
