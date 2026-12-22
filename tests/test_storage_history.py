"""SQLiteStepFlowRepository 持久化与 V1 JSON 导入导出测试。"""

import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from models.workflow import WorkflowStatus
from services.history import HistoryEntry, SQLiteHistoryRecorder
from services.storage import SQLiteStepFlowRepository
from workflow.workflow_loader import load_workflow

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def build_state(workflow):
    from models.workflow import WorkflowState

    return WorkflowState(
        workflow_id=workflow.id,
        workflow_name=workflow.name,
        current_step_index=1,
        total_steps=len(workflow.steps),
        current_step=workflow.steps[1],
        status=WorkflowStatus.PAUSED,
        completed_step_ids=frozenset({workflow.steps[0].id}),
        timer_remaining_seconds=12.5,
    )


class RepositoryWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "test.db"
        self.repository = SQLiteStepFlowRepository(self.db_path)
        self.repository.initialize()
        self.workflow = load_workflow(
            PROJECT_ROOT / "resources" / "workflows" / "assembly_demo.json"
        )

    def test_save_and_load_workflow_roundtrip(self) -> None:
        self.repository.save_workflow(self.workflow)
        loaded = self.repository.load_workflow(self.workflow.id)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.name, self.workflow.name)
        self.assertEqual(len(loaded.steps), len(self.workflow.steps))
        self.assertEqual(loaded.steps[2].duration_seconds, 30)
        self.assertEqual(
            loaded.steps[0].checklist_items, self.workflow.steps[0].checklist_items
        )

    def test_load_missing_returns_none(self) -> None:
        self.assertIsNone(self.repository.load_workflow("missing"))

    def test_list_and_delete_workflow(self) -> None:
        self.repository.save_workflow(self.workflow)
        self.repository.save_state(build_state(self.workflow))
        items = self.repository.list_workflows()
        self.assertEqual([item["id"] for item in items], [self.workflow.id])
        self.assertTrue(self.repository.delete_workflow(self.workflow.id))
        self.assertIsNone(self.repository.load_workflow(self.workflow.id))
        self.assertIsNone(self.repository.load_state(self.workflow.id))

    def test_state_roundtrip_and_corrupt_tolerance(self) -> None:
        self.assertIsNone(self.repository.load_state(self.workflow.id))
        state = build_state(self.workflow)
        self.repository.save_state(state)
        loaded = self.repository.load_state(self.workflow.id)
        self.assertEqual(loaded.current_step_index, 1)
        self.assertEqual(loaded.status, WorkflowStatus.PAUSED)
        self.assertAlmostEqual(loaded.timer_remaining_seconds, 12.5)
        self.assertEqual(loaded.completed_step_ids, frozenset({self.workflow.steps[0].id}))
        # 覆盖更新不产生重复行
        self.repository.save_state(state)
        self.assertEqual(len(self.repository.list_workflows()), 0)  # state 不写入定义表
        # 损坏数据返回 None
        with closing(self.repository._connect()) as connection:
            connection.execute(
                "INSERT OR REPLACE INTO session_state (workflow_id, state_json) VALUES (?, ?)",
                ("broken", "{not json"),
            )
            connection.commit()
        self.assertIsNone(self.repository.load_state("broken"))
        self.assertTrue(self.repository.delete_state(self.workflow.id))

    def test_import_export_roundtrip(self) -> None:
        source = PROJECT_ROOT / "resources" / "workflows" / "assembly_demo.json"
        imported = self.repository.import_workflow(source)
        self.assertEqual(imported.id, self.workflow.id)
        out_path = Path(self.tmp.name) / "exported.json"
        self.repository.export_workflow(self.workflow.id, out_path)
        with out_path.open("r", encoding="utf-8") as file:
            document = json.load(file)
        self.assertEqual(document["id"], self.workflow.id)
        # 导出文件可再次通过 workflow_loader 校验导入，且内容一致
        reloaded = load_workflow(out_path)
        self.assertEqual(reloaded, self.workflow)
        with self.assertRaises(KeyError):
            self.repository.export_workflow("missing", out_path)


class HistoryRecorderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "test.db"
        self.history = SQLiteHistoryRecorder(self.db_path)

    def test_record_and_query(self) -> None:
        self.history.record("wf-a", "next_step", step_index=0, step_title="第一步")
        self.history.record("wf-a", "timer_expired", step_index=2, step_title="计时")
        self.history.record("wf-b", "restart")
        entries = self.history.get_entries("wf-a")
        self.assertEqual([entry.action for entry in entries], ["timer_expired", "next_step"])
        self.assertEqual(entries[0].step_title, "计时")
        self.assertTrue(all(isinstance(entry, HistoryEntry) for entry in entries))
        self.assertEqual(len(self.history.get_entries()), 3)
        self.assertEqual(len(self.history.get_entries(limit=1)), 1)

    def test_clear(self) -> None:
        self.history.record("wf-a", "next_step")
        self.history.record("wf-b", "next_step")
        self.assertEqual(self.history.clear("wf-a"), 1)
        self.assertEqual(len(self.history.get_entries("wf-a")), 0)
        self.assertEqual(len(self.history.get_entries("wf-b")), 1)


if __name__ == "__main__":
    unittest.main()
