from __future__ import annotations

import copy
from pathlib import Path
import tempfile
import unittest

from prompt_generator_under_test.characters.services import CharacterService, PresetService
from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.core.characters import MultiCharacterPlanner
from prompt_generator_under_test.core.priority import PriorityConflictError, PriorityResolver, make_lock
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
from prompt_generator_under_test.storage.resource_repository import RevisionConflictError


class Stage03Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.characters = CharacterService(self.runtime.data_root)
        self.presets = PresetService(self.runtime.data_root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_default_characters_and_unknown_age(self):
        generic = self.characters.repository.get("char_generic")
        self.assertEqual(self.characters.effective_age_status(generic), "unspecified")
        adult = self.characters.repository.get("char_lan_example")
        self.assertEqual(self.characters.effective_age_status(adult), "adult")
        minor = copy.deepcopy(generic)
        minor["age"] = 12
        self.assertEqual(self.characters.effective_age_status(minor), "minor")

    def test_character_optimistic_revision(self):
        character = self.characters.repository.get("char_generic")
        saved = self.characters.save(character, expected_revision=1)
        self.assertEqual(saved["revision"], 2)
        with self.assertRaises(RevisionConflictError):
            self.characters.save(character, expected_revision=1)

    def test_missing_preset_reference_is_explicit(self):
        preset = self.presets.repository.get("preset_cafe_portrait")
        self.assertEqual(self.presets.reference_warnings(preset), [])
        self.characters.repository.delete("char_generic", "测试删除引用")
        warnings = self.presets.reference_warnings(preset)
        self.assertTrue(any("已删除或不存在" in warning for warning in warnings))

    def test_priority_and_character_lock_conflict(self):
        resolver = PriorityResolver()
        candidates = [
            {"slot": "hair", "text": "black bob cut", "source": "character_locked"},
            {"slot": "hair", "text": "red long hair", "source": "ai_generated"},
            {"slot": "hair", "text": "silver pixie cut", "source": "user_specified"},
        ]
        resolved = resolver.resolve(candidates)
        self.assertEqual(resolved[0]["text"], "silver pixie cut")
        lock = make_lock("category", "hair", "green curly hair")
        with self.assertRaises(PriorityConflictError):
            resolver.resolve(candidates, [lock])

    def test_user_lock_beats_random_and_ai(self):
        resolver = PriorityResolver()
        lock = make_lock("category", "style", "watercolor illustration")
        resolved = resolver.resolve([
            {"slot": "style", "text": "oil painting", "source": "random"},
            {"slot": "style", "text": "pixel art", "source": "ai_generated"},
        ], [lock])
        self.assertEqual(resolved[0]["text"], "watercolor illustration")
        self.assertTrue(resolved[0]["locked"])

    def test_multi_character_spatial_and_attribute_boundaries(self):
        planner = MultiCharacterPlanner()
        first = self.characters.repository.get("char_lan_example")
        second = self.characters.repository.get("char_generic")
        first["relative_position"] = "left"
        second["relative_position"] = "right"
        result = planner.plan([first, second], [{"left_id": first["character_id"], "right_id": second["character_id"], "type": "holding_hands", "intensity": 0.4}])
        self.assertEqual(len(result["characters"]), 2)
        segments = planner.bounded_segments("char_lan_example", first["identity_locked_features"], [{"id": "coat", "text": "coat", "zh": "外套"}], {"id": "pose", "text": "walking", "zh": "行走"})
        self.assertTrue(all(segment["boundary"] == "char_lan_example" for segment in segments))
        first["relative_position"] = "far_left"
        second["relative_position"] = "far_right"
        with self.assertRaises(ValueError):
            planner.plan([first, second], [{"left_id": first["character_id"], "right_id": second["character_id"], "type": "holding_hands"}])

    def test_character_identity_and_lora_not_inline_by_default(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        items, _ = generator.generate({"batch_size": 1, "character_ids": ["char_lan_example"], "master_seed": 11, "target_model": "Krea 2"})
        item = items[0]
        self.assertIn("black bob cut", item["positive_prompt_en"])
        self.assertNotIn("lora:lan_character_reference", item["positive_prompt_en"])
        self.assertEqual(item["characters"][0]["lora"]["name"], "lan_character_reference")
        locked = [segment for segment in item["positive_segments"] if segment["source"] == "character_locked"]
        self.assertGreaterEqual(len(locked), 3)

    def test_multi_character_generation_keeps_independent_clothing(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        items, _ = generator.generate({"batch_size": 1, "character_ids": ["char_lan_example", "char_generic"], "master_seed": 5, "target_model": "Anima"})
        item = items[0]
        self.assertEqual(len(item["characters"]), 2)
        self.assertNotEqual(item["characters"][0]["character_id"], item["characters"][1]["character_id"])
        secondary_segments = [segment for segment in item["positive_segments"] if segment.get("character_id") == "char_generic"]
        self.assertTrue(secondary_segments)
        self.assertTrue(all(segment.get("boundary") == "char_generic" for segment in secondary_segments if segment["source"] == "random"))

    def test_inline_lora_requires_explicit_switch_and_adapter_support(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        settings = {"batch_size": 1, "character_ids": ["char_lan_example"], "target_model": "Krea 2", "inline_lora": True}
        with self.assertRaises(ValueError):
            generator.generate(settings)
        settings["target_model"] = "Anima"
        items, _ = generator.generate(settings)
        self.assertIn("<lora:lan_character_reference:0.8>", items[0]["positive_prompt_en"])


if __name__ == "__main__":
    unittest.main()
