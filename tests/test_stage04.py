from __future__ import annotations

import random
from pathlib import Path
import tempfile
import unittest

from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.core.planner import BatchPlanner
from prompt_generator_under_test.poses.signature import PoseLibrary, PoseSignature
from prompt_generator_under_test.scenes.context import SceneContext, SceneLibrary
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
from prompt_generator_under_test.storage.json_io import read_json
from tests import ROOT


class Stage04Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.scene_library = SceneLibrary(self.runtime.data_root)
        self.pose_library = PoseLibrary(self.runtime.data_root)
        self.scenes = SceneContext(self.scene_library)

    def tearDown(self):
        self.temporary.cleanup()

    def planner(self):
        return BatchPlanner(self.scenes, self.pose_library)

    def test_resource_counts_and_unique_pose_structures(self):
        report = read_json(ROOT / "resources" / "reports" / "spatial_validation.json")
        self.assertTrue(report["passed"])
        self.assertGreaterEqual(report["scene_count"], 50)
        self.assertGreaterEqual(report["pose_count"], 200)
        self.assertEqual(report["pose_count"], report["unique_pose_structures"])

    def test_scene_hard_soft_and_creative_exception(self):
        pool = self.scene_library.get("indoor_pool")
        hard = self.scenes.check(pool, clothing_subcategory="tops")
        self.assertFalse(hard["passed"])
        creative = self.scenes.check(pool, clothing_subcategory="tops", allow_creative_exception=True)
        self.assertTrue(creative["passed"])
        self.assertTrue(creative["creative_exceptions"])
        cafe = self.scene_library.get("rainy_cafe_window")
        soft = self.scenes.check(cafe, weather="blizzard")
        self.assertTrue(soft["passed"])
        self.assertTrue(soft["soft_warnings"])
        forbidden = self.scenes.check(cafe, context_flags={"indoor", "underwater"})
        self.assertFalse(forbidden["passed"])

    def test_one_thousand_scene_compatibility_cases(self):
        rng = random.Random(1000)
        for index in range(1000):
            scene = rng.choice(self.scene_library.scenes)
            if index % 2 == 0:
                weather = rng.choice(scene["compatible_weather"]) if scene["compatible_weather"] else None
                clothing = rng.choice(scene["compatible_clothing"]) if scene["compatible_clothing"] else None
                action = rng.choice(scene["compatible_actions"]) if scene["compatible_actions"] else None
                result = self.scenes.check(scene, weather, clothing, action, set(scene["required_context"]))
                self.assertTrue(result["passed"], (scene["scene_id"], result))
            else:
                forbidden = scene["forbidden_context"][0] if scene["forbidden_context"] else "invalid_forbidden_context"
                result = self.scenes.check(scene, context_flags=set(scene["required_context"]) | {forbidden})
                if scene["forbidden_context"]:
                    self.assertFalse(result["passed"])
                else:
                    self.assertTrue(result["passed"])

    def test_na_dimensions_do_not_count_as_matches(self):
        left = {key: "same" for key in ("body_orientation", "torso", "arm_action", "head_direction", "gaze_direction", "dynamic_level", "camera_angle")}
        left.update({"support": "N/A", "weight_distribution": "N/A", "leg_action": "N/A"})
        right = dict(left)
        self.assertEqual(PoseSignature.similarity(left, right), 1.0)
        different = {key: "different" for key in left}
        different.update({"support": "N/A", "weight_distribution": "N/A", "leg_action": "N/A"})
        self.assertEqual(PoseSignature.similarity(left, different), 0.0)
        partial = dict(different)
        partial["support"] = "both_feet"
        self.assertEqual(PoseSignature.similarity(left, partial), 0.0)

    def test_batch_diversity_for_required_sizes(self):
        for size in (8, 16, 32, 50, 100):
            with self.subTest(size=size):
                planned = self.planner().plan(size, 2026, {"pose_diversity": "High"})
                self.assertEqual(len(planned["items"]), size)
                self.assertEqual(planned["statistics"]["unique_pose_signatures"], size)
                self.assertEqual(len(planned["statistics"]["shot_distribution"]), 5)
                self.assertTrue(all("body_orientation=" in item["pose_signature"] for item in planned["items"]))

    def test_planning_is_deterministic_and_history_aware(self):
        first = self.planner().plan(8, 77, {})
        second = self.planner().plan(8, 77, {})
        self.assertEqual([item["pose_signature"] for item in first["items"]], [item["pose_signature"] for item in second["items"]])
        history = [{"signature": item["pose_signature"], "features": item["pose_features"]} for item in first["items"]]
        third = self.planner().plan(8, 77, {}, history=history)
        original = {item["pose_signature"] for item in first["items"]}
        self.assertTrue(all(item["pose_signature"] not in original for item in third["items"]))

    def test_cancellation_checkpoint(self):
        progress = []
        with self.assertRaises(InterruptedError):
            self.planner().plan(20, 3, {}, cancel_check=lambda: len(progress) >= 3, progress=progress.append)
        self.assertEqual(len(progress), 3)

    def test_generator_consumes_structured_spatial_plan(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        items, plan = generator.generate({"batch_size": 8, "master_seed": 88, "pose_diversity": "High"})
        self.assertEqual(plan["diversity_statistics"]["unique_pose_signatures"], 8)
        self.assertTrue(all(item["scene"]["id"] in {scene["scene_id"] for scene in self.scene_library.scenes} for item in items))
        self.assertTrue(all("camera_angle=" in item["characters"][0]["pose_signature"] for item in items))
        self.assertTrue(all(item["composition"] and item["camera"] for item in items))


if __name__ == "__main__":
    unittest.main()
