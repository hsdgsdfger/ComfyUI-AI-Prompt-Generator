"""场景与姿势独立模块节点。"""

from __future__ import annotations

import random

from ..core.overrides import merge_override
from ..core.planner import BatchPlanner
from ..poses.signature import PoseLibrary, PoseSignature
from ..scenes.context import SceneContext, SceneLibrary
from ..server.runtime import get_runtime
from ..version import GENERATION_PLAN_SCHEMA_VERSION


def _one(value, default=None):
    if isinstance(value, list):
        return value[0] if value else default
    return value if value is not None else default


class SceneContextNode:
    CATEGORY = "提示词生成器/模块"
    FUNCTION = "build_context"
    RETURN_TYPES = ("OVERRIDE_CONFIG", "PIPELINE_CONTEXT", "STRING")
    RETURN_NAMES = ("override_config", "pipeline_context", "status")

    @classmethod
    def INPUT_TYPES(cls):
        library = SceneLibrary(get_runtime().data_root)
        ids = ["auto"] + [scene["scene_id"] for scene in library.scenes]
        return {"required": {"scene_id": (ids,), "weather": ("STRING", {"default": ""}), "seed": ("INT", {"default": 0, "min": 0})}, "optional": {"override_config": ("OVERRIDE_CONFIG",)}}

    def build_context(self, scene_id, weather, seed, override_config=None):
        library = SceneLibrary(get_runtime().data_root)
        context = SceneContext(library)
        if scene_id == "auto":
            scene, check = context.choose(random.Random(seed), {"weather": weather or None})
        else:
            scene = library.get(scene_id)
            if scene is None:
                raise ValueError("场景不存在")
            check = context.check(scene, weather or None)
            if not check["passed"]:
                raise ValueError("；".join(check["hard_conflicts"]))
        addition = {"schema_version": "1.0.0", "overrides": {"scene_preferences": [scene["scene_id"]], "weather": weather or None}}
        pipeline = {"schema_version": "1.0.0", "kind": "scene_context", "connected": True, "scene": scene, "check": check}
        return (merge_override(_one(override_config), addition), pipeline, "场景上下文与兼容检查已完成")


class PoseRandomizerNode:
    CATEGORY = "提示词生成器/模块"
    FUNCTION = "randomize"
    RETURN_TYPES = ("OVERRIDE_CONFIG", "PIPELINE_CONTEXT", "STRING")
    RETURN_NAMES = ("override_config", "pipeline_context", "status")

    @classmethod
    def INPUT_TYPES(cls):
        library = PoseLibrary(get_runtime().data_root)
        return {"required": {"seed": ("INT", {"default": 0, "min": 0}), "shot": (["wide_shot", "full_body", "medium_shot", "upper_body", "close_up"], {"default": "full_body"}), "camera_angle": (["eye_level", "high_angle", "low_angle", "side_view", "back_view"],)}, "optional": {"override_config": ("OVERRIDE_CONFIG",)}}

    def randomize(self, seed, shot, camera_angle, override_config=None):
        library = PoseLibrary(get_runtime().data_root)
        pose = random.Random(seed).choice(library.poses)
        signature = PoseSignature.encode(pose, shot, camera_angle)
        addition = {"schema_version": "1.0.0", "overrides": {"pose_preferences": [pose["pose_id"]]}}
        pipeline = {"schema_version": "1.0.0", "kind": "pose", "connected": True, "pose": pose, "signature": signature}
        return (merge_override(_one(override_config), addition), pipeline, signature)


class PoseDiversityPlannerNode:
    CATEGORY = "提示词生成器/模块"
    FUNCTION = "plan"
    RETURN_TYPES = ("GENERATION_PLAN", "OVERRIDE_CONFIG", "STRING")
    RETURN_NAMES = ("generation_plan", "override_config", "status")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"batch_size": ("INT", {"default": 8, "min": 1, "max": 1000000}), "master_seed": ("INT", {"default": 0, "min": 0, "max": 0x7FFFFFFFFFFFFFFF}), "pose_diversity": (["Low", "Medium", "High"], {"default": "High"}), "similarity_threshold": ("FLOAT", {"default": 0.75, "min": 0.0, "max": 1.0, "step": 0.01})}, "optional": {"override_config": ("OVERRIDE_CONFIG",)}}

    def plan(self, batch_size, master_seed, pose_diversity, similarity_threshold, override_config=None):
        runtime = get_runtime()
        settings = {"pose_diversity": pose_diversity, "pose_similarity_threshold": similarity_threshold}
        planner = BatchPlanner(SceneContext(SceneLibrary(runtime.data_root)), PoseLibrary(runtime.data_root))
        planned = planner.plan(batch_size, master_seed, settings)
        generation_id = f"preview_{master_seed}_{batch_size}"
        plan = {"schema_version": GENERATION_PLAN_SCHEMA_VERSION, "generation_id": generation_id, "batch_id": f"batch_{generation_id}", "workflow_id": "preview", "node_id": "planner", "master_seed": master_seed, "planned_count": batch_size, "actual_count": 0, "items": planned["items"], "diversity_statistics": planned["statistics"], "planning_warnings": planned["warnings"], "planned_level_counts": {}, "actual_level_counts": {}}
        addition = {"schema_version": "1.0.0", "overrides": {"spatial_plan": planned, "pose_diversity": pose_diversity, "pose_similarity_threshold": similarity_threshold}}
        status = f"已整体规划 {batch_size} 条；唯一姿势签名 {planned['statistics']['unique_pose_signatures']}"
        return (plan, merge_override(_one(override_config), addition), status)
