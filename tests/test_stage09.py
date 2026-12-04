from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
import unittest

from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.history.memory import HistoryRepository, MemoryService, PoseMemoryRepository
from prompt_generator_under_test.nodes.prompt_nodes import PromptGeneratorNode
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests


class Stage09Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.items, _ = BasicGenerator(self.runtime.data_root, self.runtime.database).generate({"batch_size": 4, "master_seed": 202, "workflow_id": "wf_history", "node_id": "3", "instance_uuid": "instance_history"})
        self.memory = MemoryService(self.runtime.database)
        self.history = self.memory.history
        self.poses = self.memory.poses

    def tearDown(self):
        self.temporary.cleanup()

    def test_batch_record_search_and_filter(self):
        result = self.memory.record_batch(self.items, "project_a")
        self.assertEqual(result, {"history_count": 4, "pose_memory_count": 4})
        found = self.history.search(self.items[0]["scene"]["name"], limit=10)
        self.assertGreaterEqual(found["total"], 1)
        self.assertEqual(self.history.search(workflow_id="wf_history", target_model="Anima", content_level="L0")["total"], 4)
        self.assertEqual(self.history.search(workflow_id="other")["total"], 0)

    def test_reuse_has_new_stable_ids_and_preserves_source(self):
        self.history.record_batch(self.items)
        source = self.history.get(f"hist_{self.items[0]['item_id']}")
        reused = self.history.reuse(source["history_id"], "wf_new", "9", "instance_new")
        self.assertNotEqual(reused["item_id"], source["item_id"])
        self.assertNotEqual(reused["generation_id"], source["generation_id"])
        self.assertEqual(reused["reused_from_history_id"], source["history_id"])
        self.assertEqual(reused["seed"], source["seed"])

    def test_update_overwrites_single_record_and_checks_revision(self):
        self.history.record_batch(self.items)
        history_id = f"hist_{self.items[0]['item_id']}"
        current = self.history.get(history_id)
        current["positive_prompt_en"] = "manually updated history"
        updated = self.history.update(history_id, current, current["revision"])
        self.assertEqual(updated["revision"], current["revision"] + 1)
        self.assertEqual(self.history.search(workflow_id="wf_history")["total"], 4)
        with self.assertRaises(ValueError):
            self.history.update(history_id, updated, current["revision"])

    def test_delete_requires_confirmation(self):
        self.history.record_batch(self.items)
        history_id = f"hist_{self.items[0]['item_id']}"
        with self.assertRaises(ValueError):
            self.history.delete(history_id)
        self.history.delete(history_id, confirmed=True)
        self.assertEqual(self.history.search(workflow_id="wf_history")["total"], 3)

    def test_export_redaction_import_preview_and_commit(self):
        item = copy.deepcopy(self.items[0])
        item["generation_settings"]["api_key"] = "never_export"
        item["generation_settings"]["base_url"] = "http://192.168.1.8/internal"
        item["local_path"] = r"C:\Users\Private\file.json"
        exported = self.history.export([item], "json")
        self.assertNotIn("never_export", exported)
        self.assertNotIn("192.168.1.8", exported)
        self.assertNotIn("C:\\Users\\Private", exported)
        preview = self.history.import_preview(exported)
        committed = self.history.import_commit(preview, confirmed=True)
        self.assertEqual(committed["added"], 1)
        second = self.history.import_preview(exported)
        skipped = self.history.import_commit(second, confirmed=True)
        self.assertEqual(skipped["skipped"], 1)
        with self.assertRaises(ValueError):
            self.history.import_commit(second, confirmed=False)

    def test_pose_memory_isolated_and_used_by_planner(self):
        self.poses.record_batch(self.items, "project_a")
        recent = self.poses.recent("char_generic", "project_a", "wf_history", "Anima")
        self.assertEqual(len(recent), 4)
        self.assertEqual(self.poses.recent("char_generic", "project_b", "wf_history", "Anima"), [])
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        new_items, _ = generator.generate({"batch_size": 4, "master_seed": 202, "workflow_id": "wf_history", "node_id": "3", "use_pose_memory": True, "project_key": "project_a", "pose_history_limit": 100})
        old_signatures = {item["characters"][0]["pose_signature"] for item in self.items}
        self.assertTrue(all(item["characters"][0]["pose_signature"] not in old_signatures for item in new_items))

    def test_main_node_auto_saves_and_all_list_ports_align(self):
        result = PromptGeneratorNode().generate("Anima", "random", 3, "fixed", 9, "Medium", "High", "L0", "default", "", "", 0, "instance", project_key="project_node", unique_id="7")
        self.assertTrue(all(len(port) == 3 for port in result))
        history_count = self.history.search(workflow_id="unsaved")["total"]
        self.assertEqual(history_count, 3)
        memory_count = self.runtime.database.fetch_one("SELECT COUNT(*) AS count FROM pose_memory")["count"]
        self.assertEqual(memory_count, 3)


if __name__ == "__main__":
    unittest.main()
