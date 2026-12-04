from __future__ import annotations

import copy
from pathlib import Path
import tempfile
import unittest

from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.editing.service import EditingService, digest
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests


class Stage06Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.items, self.plan = BasicGenerator(self.runtime.data_root, self.runtime.database).generate({"batch_size": 4, "master_seed": 123, "workflow_id": "workflow_a", "node_id": "7", "instance_uuid": "instance_a"})
        self.service = EditingService(self.runtime.data_root, self.runtime.database)
        for item in self.items:
            self.service.create(item)
        self.context = self.service.context(self.items[0])

    def tearDown(self):
        self.temporary.cleanup()

    def test_persist_restore_and_transition_audit(self):
        item_id = self.items[0]["item_id"]
        loaded = self.service.load(self.context, item_id)
        self.assertEqual(loaded["item_id"], item_id)
        updated = copy.deepcopy(loaded)
        updated["positive_segments"].append({"id": "manual_note", "text": "a quiet moment", "zh": "安静的一刻", "category": "custom", "slot": "note", "weight": 1.0, "source": "user_specified", "locked": False, "content_level": "L0"})
        saved = self.service.edit(self.context, item_id, loaded["revision"], updated)
        self.assertEqual(saved["state"], "edited")
        self.assertEqual(saved["revision"], loaded["revision"] + 1)
        self.assertEqual(self.service.load(self.context, item_id)["positive_segments"][-1]["id"], "manual_note")
        transitions = self.service.transitions(item_id)
        self.assertGreaterEqual(len(transitions), 2)
        self.assertEqual(transitions[-1]["actor_type"], "user")

    def test_stale_revision_never_silently_overwrites(self):
        item_id = self.items[0]["item_id"]
        current = self.service.load(self.context, item_id)
        self.service.edit_text(self.context, item_id, current["revision"], positive_text="first editor")
        with self.assertRaisesRegex(ValueError, "修订冲突"):
            self.service.edit_text(self.context, item_id, current["revision"], positive_text="stale editor")
        self.assertEqual(self.service.load(self.context, item_id)["positive_prompt_en"], "first editor")

    def test_category_lock_survives_other_category_regeneration(self):
        item_id = self.items[0]["item_id"]
        current = self.service.load(self.context, item_id)
        locked = self.service.add_lock(self.context, item_id, current["revision"], "category", "clothing")
        before = [segment for segment in locked["positive_segments"] if segment["category"] == "clothing"]
        with self.assertRaisesRegex(ValueError, "已锁定"):
            self.service.regenerate_category(self.context, item_id, locked["revision"], "clothing")
        changed = self.service.regenerate_category(self.context, item_id, locked["revision"], "style")
        after = [segment for segment in changed["positive_segments"] if segment["category"] == "clothing"]
        self.assertEqual(digest(sorted(before, key=lambda value: value["id"])), digest(sorted(after, key=lambda value: value["id"])))

    def test_segment_and_item_locks_are_enforced(self):
        item_id = self.items[0]["item_id"]
        current = self.service.load(self.context, item_id)
        target = next(segment for segment in current["positive_segments"] if segment["category"] == "style")
        locked = self.service.add_lock(self.context, item_id, current["revision"], "segment", target["id"])
        regenerated = self.service.regenerate_item(self.context, item_id, locked["revision"])
        self.assertIn(target["id"], [segment["id"] for segment in regenerated["positive_segments"]])
        locked_item = self.service.add_lock(self.context, item_id, regenerated["revision"], "item")
        with self.assertRaisesRegex(ValueError, "整条提示词已锁定"):
            self.service.regenerate_item(self.context, item_id, locked_item["revision"])

    def test_character_lock_rejects_attribute_change(self):
        item_id = self.items[0]["item_id"]
        current = self.service.load(self.context, item_id)
        character_id = current["characters"][0]["character_id"]
        locked = self.service.add_lock(self.context, item_id, current["revision"], "character", character_id)
        changed = copy.deepcopy(locked)
        changed["characters"][0]["pose_signature"] = "tampered"
        with self.assertRaisesRegex(ValueError, "锁定内容被修改"):
            self.service.edit(self.context, item_id, locked["revision"], changed)

    def test_single_item_regeneration_does_not_touch_siblings(self):
        target = self.items[1]
        sibling_before = self.service.load(self.context, self.items[2]["item_id"])
        changed = self.service.regenerate_item(self.context, target["item_id"], target["revision"])
        sibling_after = self.service.load(self.context, self.items[2]["item_id"])
        self.assertEqual(changed["item_id"], target["item_id"])
        self.assertEqual(changed["item_index"], target["item_index"])
        self.assertEqual(changed["generation_id"], target["generation_id"])
        self.assertEqual(digest(sibling_before), digest(sibling_after))

    def test_validation_failure_and_archive_rules(self):
        item_id = self.items[0]["item_id"]
        current = self.service.load(self.context, item_id)
        failed = self.service.edit_text(self.context, item_id, current["revision"], positive_text="portrait wearing lingerie")
        self.assertEqual(failed["state"], "validation_failed")
        self.assertEqual(failed["positive_prompt_en"], "")
        archived = self.service.archive(self.context, item_id, failed["revision"])
        with self.assertRaisesRegex(ValueError, "已归档"):
            self.service.regenerate_item(self.context, item_id, archived["revision"])

    def test_workflow_and_instance_isolation(self):
        foreign = dict(self.context)
        foreign["workflow_id"] = "workflow_b"
        with self.assertRaises(KeyError):
            self.service.load(foreign, self.items[0]["item_id"])
        foreign_instance = dict(self.context)
        foreign_instance["instance_uuid"] = "instance_b"
        with self.assertRaises(KeyError):
            self.service.load(foreign_instance, self.items[0]["item_id"])


if __name__ == "__main__":
    unittest.main()
