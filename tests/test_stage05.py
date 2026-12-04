from __future__ import annotations

from collections import Counter
import copy
from pathlib import Path
import tempfile
import unittest

from prompt_generator_under_test.content.policy import ContentPolicy
from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests


class Stage05Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.policy = ContentPolicy(self.runtime.data_root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_largest_remainder_allocation_is_exact_and_deterministic(self):
        ratios = {"L0": 70, "L1": 20, "L2": 10}
        first = self.policy.allocate(100, "L2", ratios, 99)
        second = self.policy.allocate(100, "L2", ratios, 99)
        self.assertEqual(Counter(first), {"L0": 70, "L1": 20, "L2": 10})
        self.assertEqual(first, second)
        remainder = self.policy.allocate(8, "L2", {"L0": 1, "L1": 1, "L2": 1}, 3)
        self.assertEqual(len(remainder), 8)
        self.assertEqual(sum(Counter(remainder).values()), 8)
        self.assertEqual(Counter(remainder), {"L0": 3, "L1": 3, "L2": 2})

    def test_invalid_ratio_is_rejected(self):
        with self.assertRaises(ValueError):
            self.policy.allocate(10, "L1", {"L0": 5, "L2": 5}, 1)
        with self.assertRaises(ValueError):
            self.policy.allocate(10, "L2", {"L0": -1}, 1)
        with self.assertRaises(ValueError):
            self.policy.allocate(10, "L2", "{bad json", 1)

    def test_batch_ratio_and_fixed_seed_reproduce_final_levels(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        settings = {"batch_size": 10, "master_seed": 31415, "content_level": "L2", "level_ratios": {"L0": 5, "L1": 3, "L2": 2}}
        first, first_plan = generator.generate(settings)
        second, second_plan = generator.generate(settings)
        self.assertEqual(first_plan["planned_level_counts"], {"L0": 5, "L1": 3, "L2": 2})
        self.assertEqual(Counter(item["content_level"] for item in first), {"L0": 5, "L1": 3, "L2": 2})
        self.assertEqual([item["positive_prompt_en"] for item in first], [item["positive_prompt_en"] for item in second])
        self.assertEqual(first_plan["actual_level_counts"], second_plan["actual_level_counts"])
        self.assertTrue(all(item["validation"]["passed"] for item in first))

    def test_user_text_is_checked_after_adapter_and_repaired(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        items, _ = generator.generate({"batch_size": 1, "master_seed": 5, "content_level": "L0", "custom_description": "elegant portrait wearing lingerie"})
        item = items[0]
        self.assertTrue(item["validation"]["passed"])
        self.assertNotIn("lingerie", item["positive_prompt_en"].casefold())
        self.assertTrue(item["validation"]["repair_actions"])
        self.assertGreaterEqual(len(item["validation"]["content_checks"]), 2)

    def test_locked_high_level_conflict_is_blocked_not_rewritten(self):
        data = {"characters": [{"character_id": "adult", "adult_status": "adult"}], "positive_segments": [{"id": "locked", "text": "lingerie", "locked": True, "content_level": "L2"}], "negative_segments": []}
        report = self.policy.judge(data, "L0")
        repaired, actions = self.policy.repair_segments(data, report)
        self.assertFalse(report["passed"])
        self.assertEqual(len(repaired), 1)
        self.assertEqual(actions[0]["action"], "block_locked_conflict")

    def test_minor_and_unspecified_age_rules(self):
        sensitive = [{"id": "s", "text": "mini skirt", "locked": False, "content_level": "L1"}]
        minor = {"characters": [{"character_id": "c", "adult_status": "minor"}], "positive_segments": sensitive, "negative_segments": []}
        self.assertFalse(self.policy.judge(minor, "L3")["passed"])
        unspecified = {"characters": [{"character_id": "c", "adult_status": "unspecified"}], "positive_segments": [{"id": "n", "text": "adult artistic nude figure", "content_level": "L3"}], "negative_segments": []}
        self.assertTrue(self.policy.judge(unspecified, "L3")["passed"])

    def test_l3_nonexplicit_candidates_and_minor_downgrade(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        adult_items, plan = generator.generate({"batch_size": 2, "master_seed": 81, "content_level": "L3", "level_ratios": {"L3": 1}, "character_ids": ["char_lan_example"]})
        self.assertEqual(Counter(item["content_level"] for item in adult_items), {"L3": 2})
        self.assertTrue(all(item["validation"]["passed"] for item in adult_items))
        minor = copy.deepcopy(generator.characters.repository.get("char_lan_example"))
        minor["character_id"] = "char_minor_test"
        minor["adult_status"] = "minor"
        minor["age"] = 16
        generator.characters.save(minor)
        minor_items, _ = generator.generate({"batch_size": 1, "master_seed": 81, "content_level": "L3", "level_ratios": {"L3": 1}, "character_ids": ["char_minor_test"]})
        self.assertTrue(minor_items[0]["validation"]["passed"])
        self.assertEqual(minor_items[0]["content_level"], "L0")
        self.assertNotIn("artistic nude", minor_items[0]["positive_prompt_en"])

    def test_negative_exclusion_does_not_raise_positive_level(self):
        data = {"characters": [], "positive_segments": [{"id": "p", "text": "a peaceful garden", "content_level": "L0"}], "negative_segments": [{"id": "n", "text": "explicit sexual activity", "content_level": "L3"}]}
        report = self.policy.judge(data, "L0")
        self.assertTrue(report["passed"])
        self.assertEqual(report["level"], "L0")
        self.assertTrue(any(rule["rule_id"].startswith("negative_exclusion") for rule in report["triggered_rules"]))

    def test_custom_exclusions_reach_negative_output(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        items, _ = generator.generate({"batch_size": 1, "master_seed": 9, "exclusions": "monochrome, extra watermark"})
        self.assertIn("monochrome", items[0]["negative_prompt_en"])
        self.assertIn("extra watermark", items[0]["negative_prompt_en"])


if __name__ == "__main__":
    unittest.main()
