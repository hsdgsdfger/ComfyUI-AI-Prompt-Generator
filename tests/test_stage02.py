from __future__ import annotations

import copy
import json
from pathlib import Path
import random
import tempfile
import unittest

from tests import ROOT, TEST_DATA_ROOT
from prompt_generator_under_test.adapters.registry import AdapterConflictError, AdapterRegistry, ModelAdapter
from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.core.seeds import derive_seed
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
from prompt_generator_under_test.storage.json_io import read_json
from prompt_generator_under_test.vocabulary.repository import VocabularyRepository


class Stage02Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.repository = VocabularyRepository(self.runtime.data_root, self.runtime.database)

    def tearDown(self):
        self.temporary.cleanup()

    def test_default_vocabulary_quality_and_minima(self):
        report = read_json(ROOT / "resources" / "reports" / "vocabulary_validation.json")
        self.assertTrue(report["passed"])
        self.assertEqual(report["total_valid"], 918)
        self.assertEqual(report["exact_duplicate_count"], 0)
        entries = self.repository.entries()
        self.assertEqual(len(entries), 918)
        self.assertEqual(len({entry["vocabulary_id"] for entry in entries}), 918)
        self.assertTrue(all(entry["definition"] and entry["review_status"] == "approved" for entry in entries))

    def test_anima_parenthesized_weights(self):
        adapter = AdapterRegistry(self.runtime.data_root).get("Anima")
        result = adapter.adapt([{"text": "cinematic lighting", "zh": "电影光", "weight": 1.2}], [{"text": "blurry", "zh": "模糊"}])
        self.assertEqual(result["positive_prompt_en"], "(cinematic lighting:1.20)")
        self.assertEqual(result["negative_prompt_en"], "blurry")

    def test_krea_natural_weights_and_negative_avoidance(self):
        adapter = AdapterRegistry(self.runtime.data_root).get("Krea 2")
        result = adapter.adapt([{"text": "(soft light:1.4)", "zh": "柔光", "weight": 1.0}], [{"text": "blurry", "zh": "模糊"}])
        self.assertEqual(result["positive_prompt_en"], "strongly emphasized soft light")
        self.assertEqual(result["negative_prompt_en"], "avoid blurry")
        self.assertNotRegex(result["positive_prompt_en"], r"\([^)]+:\d")

    def test_moss_structured_separator_and_lock_conflict(self):
        adapter = AdapterRegistry(self.runtime.data_root).get("MOSS-Image")
        result = adapter.adapt([{"text": "red coat", "zh": "红衣", "weight": 1.2}, {"text": "rain", "zh": "雨"}], [])
        self.assertIn("; ", result["positive_prompt_en"])
        self.assertIn("prominently featured", result["positive_prompt_en"])
        with self.assertRaises(AdapterConflictError):
            adapter.adapt([{"text": "(red coat:1.2)", "zh": "红衣", "locked": True}], [])

    def test_external_adapter_configuration_is_used(self):
        registry = AdapterRegistry(self.runtime.data_root)
        path = self.runtime.data_root / "config" / "adapters" / "anima.json"
        config = read_json(path)
        config["max_characters"] = 777
        path.write_text(json.dumps(config), encoding="utf-8")
        updated = AdapterRegistry(self.runtime.data_root).get("Anima")
        self.assertEqual(updated.config["max_characters"], 777)

    def test_deleted_default_term_does_not_resurrect(self):
        vocabulary_id = self.repository.entries()[0]["vocabulary_id"]
        self.repository.delete(vocabulary_id)
        self.repository.initialize()
        self.assertIsNone(self.repository.get(vocabulary_id))
        self.assertIsNotNone(self.runtime.database.fetch_one("SELECT * FROM vocabulary_tombstones WHERE vocabulary_id=?", (vocabulary_id,)))
        self.repository.restore(vocabulary_id)
        self.assertIsNotNone(self.repository.get(vocabulary_id))

    def test_import_preview_then_explicit_commit(self):
        preview = self.repository.import_preview("new prop|新道具\nshort hair|短发", "txt")
        self.assertEqual([item["action"] for item in preview["items"]], ["add", "conflict"])
        skipped = self.repository.import_commit(preview)
        self.assertEqual(skipped, {"added": 1, "updated": 0, "skipped": 1, "invalid": 0})
        preview["preview_token"] = "invalid"
        with self.assertRaises(ValueError):
            self.repository.import_commit(preview)

    def test_seed_derivation_stable_and_distinct(self):
        self.assertEqual(derive_seed(123, 4), derive_seed(123, 4))
        self.assertNotEqual(derive_seed(123, 4), derive_seed(123, 5))

    def test_offline_batch_generation_and_reproducibility(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        settings = {"batch_size": 8, "target_model": "Krea 2", "master_seed": 42, "content_level": "L0", "workflow_id": "w", "node_id": "n"}
        first, plan = generator.generate(settings)
        second, _ = generator.generate(settings)
        self.assertEqual(len(first), 8)
        self.assertEqual(plan["planned_count"], 8)
        self.assertEqual(plan["actual_count"], 8)
        self.assertEqual([item["positive_prompt_en"] for item in first], [item["positive_prompt_en"] for item in second])
        self.assertTrue(all(item["positive_prompt_zh"] and item["negative_prompt_zh"] for item in first))
        self.assertTrue(all(item["characters"][0]["adult_status"] == "unspecified" for item in first))

    def test_node_list_and_index_outputs(self):
        from prompt_generator_under_test.nodes.prompt_nodes import PromptBatchItemNode, PromptGeneratorNode, PromptOutputNode
        node = PromptGeneratorNode()
        result = node.generate("Anima", "random", 3, "fixed", 9, "Medium", "High", "L0", "default", "", "", 0, "instance", unique_id="7")
        self.assertTrue(all(len(port) == 3 for port in result[:5]))
        split = PromptOutputNode().split(result[4], result[5])
        self.assertEqual(len(split[0]), 3)
        selected = PromptBatchItemNode().select(result[4], [2])
        self.assertEqual(selected[0]["item_index"], 2)


if __name__ == "__main__":
    unittest.main()
