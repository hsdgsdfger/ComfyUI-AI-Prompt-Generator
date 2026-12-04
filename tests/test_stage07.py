from __future__ import annotations

import copy
from pathlib import Path
import tempfile
import unittest

from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
from prompt_generator_under_test.validation.validator import PromptValidator


class Stage07Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.validator = PromptValidator(self.runtime.data_root)
        self.item = BasicGenerator(self.runtime.data_root, self.runtime.database).generate({"batch_size": 1, "master_seed": 19, "quality_check": False})[0][0]

    def tearDown(self):
        self.temporary.cleanup()

    def test_duplicate_cleanup_and_second_validation(self):
        item = copy.deepcopy(self.item)
        duplicate = copy.deepcopy(next(segment for segment in item["positive_segments"] if not segment.get("locked")))
        duplicate["id"] = "duplicate_test"
        item["positive_segments"].append(duplicate)
        repaired, report, correction = self.validator.repair(item, True)
        self.assertTrue(report["passed"])
        self.assertNotIn("duplicate_test", [segment["id"] for segment in repaired["positive_segments"]])
        self.assertTrue(any(action["action"] == "remove_duplicate" for action in correction["actions"]))
        self.assertTrue(correction["diff"]["changes"])

    def test_positive_negative_conflict_resolution_and_double_lock(self):
        item = copy.deepcopy(self.item)
        target = next(segment for segment in item["positive_segments"] if not segment.get("locked"))
        item["negative_segments"].append({"id": "negative_conflict", "text": target["text"], "zh": target["text"], "category": "negative", "locked": False, "source": "user_specified"})
        repaired, report, _ = self.validator.repair(item, True)
        self.assertNotIn(target["id"], [segment["id"] for segment in repaired["positive_segments"]])
        locked_item = copy.deepcopy(self.item)
        positive = copy.deepcopy(target)
        positive.update(id="locked_positive", locked=True, source="locked")
        negative = {"id": "locked_negative", "text": positive["text"], "zh": positive["text"], "category": "negative", "locked": True, "source": "locked"}
        locked_item["positive_segments"] = [positive]
        locked_item["negative_segments"] = [negative]
        _, locked_report, _ = self.validator.repair(locked_item, True)
        self.assertFalse(locked_report["passed"])
        self.assertTrue(any(issue["code"] == "positive_negative_conflict" and issue["severity"] == "error" for issue in locked_report["issues"]))

    def test_model_format_is_repaired_by_adapter(self):
        item = copy.deepcopy(self.item)
        item["target_model"] = "Krea 2"
        item["positive_prompt_en"] = "portrait (blue eyes:1.5)"
        self.assertFalse(self.validator.analyze(item)["passed"])
        repaired, report, _ = self.validator.repair(item, True)
        self.assertNotRegex(repaired["positive_prompt_en"], r"\([^\n()]+:\s*\d")
        self.assertTrue(report["passed"])

    def test_compression_preserves_locks_diff_and_restore(self):
        item = copy.deepcopy(self.item)
        protected = item["positive_segments"][0]
        protected["locked"] = True
        protected_id = protected["id"]
        for index in range(20):
            item["positive_segments"].append({"id": f"filler_{index}", "text": f"ornate atmospheric descriptive filler variation {index}", "zh": f"装饰性冗长描述 {index}", "category": "style", "slot": "style", "weight": 1.0, "source": "random", "locked": False, "content_level": "L0"})
        self.validator._adapt(item)
        original_text = item["positive_prompt_en"]
        compressed, report, correction = self.validator.repair(item, True, max_characters=120)
        self.assertTrue(compressed["validation"]["compressed"])
        self.assertIn(protected_id, [segment["id"] for segment in compressed["positive_segments"]])
        self.assertTrue(all(segment.get("locked") or segment.get("source") != "character_locked" or segment["id"] == protected_id for segment in compressed["positive_segments"]))
        self.assertTrue(correction["restorable"])
        self.assertTrue(correction["diff"]["changes"])
        restored = self.validator.restore(compressed)
        self.assertEqual(restored["positive_prompt_en"], original_text)
        self.assertEqual(restored["revision"], compressed["revision"] + 1)

    def test_scene_incompatible_clothing_is_removed(self):
        item = copy.deepcopy(self.item)
        item["scene"] = {"id": "indoor_pool", "name": "indoor pool", "name_zh": "室内泳池"}
        item["positive_segments"].append({"id": "conflicting_tops", "text": "wool coat", "zh": "羊毛大衣", "category": "clothing", "slot": "tops", "weight": 1.0, "source": "random", "locked": False, "content_level": "L0"})
        repaired, _, correction = self.validator.repair(item, True)
        self.assertNotIn("conflicting_tops", [segment["id"] for segment in repaired["positive_segments"]])
        self.assertTrue(any(action["action"] == "remove_scene_incompatible_clothing" for action in correction["actions"]))

    def test_main_pipeline_runs_validator(self):
        item = BasicGenerator(self.runtime.data_root, self.runtime.database).generate({"batch_size": 1, "master_seed": 22, "quality_check": True})[0][0]
        self.assertIn("validator", item["validation"])
        self.assertTrue(item["validation"]["validator"]["passed"])

    def test_offline_free_english_is_explicitly_untranslated(self):
        item = BasicGenerator(self.runtime.data_root, self.runtime.database).generate({"batch_size": 1, "master_seed": 25, "custom_description": "a custom quiet portrait beside the old window", "quality_check": True})[0][0]
        segment = next(segment for segment in item["positive_segments"] if segment["id"] == "user_custom_description")
        self.assertFalse(segment["translated"])
        self.assertEqual(segment["translation_status"], "ai_disabled_untranslated")
        self.assertIn("未启用 AI，自定义文本未翻译", item["positive_prompt_zh"])


if __name__ == "__main__":
    unittest.main()
