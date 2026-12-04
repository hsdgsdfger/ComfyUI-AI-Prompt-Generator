"""先整体规划批次，再供单条提示词组装复用。"""

from __future__ import annotations

import copy
import random
from collections import Counter
from typing import Any, Callable

from ..poses.signature import PoseLibrary, PoseSignature
from ..scenes.context import SceneContext, SceneConstraintError

SHOT_TEXT = {
    "wide_shot": ("wide shot", "远景"), "full_body": ("full body shot", "全身构图"),
    "medium_shot": ("medium shot", "中景构图"), "upper_body": ("upper body shot", "半身构图"),
    "close_up": ("close up", "近景特写"),
}
CAMERA_TEXT = {
    "eye_level": ("eye level view", "平视视角"), "high_angle": ("high angle view", "俯拍视角"),
    "low_angle": ("low angle view", "仰拍视角"), "side_view": ("side view", "侧面视角"),
    "back_view": ("back view", "背面视角"),
}


class BatchPlanner:
    def __init__(self, scene_context: SceneContext, pose_library: PoseLibrary):
        self.scene_context = scene_context
        self.pose_library = pose_library

    def plan(self, batch_size: int, master_seed: int, settings: dict[str, Any], history: list[dict[str, Any]] | None = None, cancel_check: Callable[[], bool] | None = None, progress: Callable[[int], None] | None = None) -> dict[str, Any]:
        if not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError("批次数量必须是正整数")
        rng = random.Random(master_seed ^ 0x50E5)
        threshold = float(settings.get("pose_similarity_threshold", 0.75))
        diversity = settings.get("pose_diversity", "High")
        if diversity == "Low":
            threshold = max(threshold, 0.92)
        elif diversity == "Medium":
            threshold = max(threshold, 0.84)
        history = history or []
        history_features = [entry.get("features") or PoseSignature.from_signature(entry["signature"]) for entry in history]
        selected_features: list[dict[str, str]] = []
        selected_signatures = set()
        items = []
        warnings = []
        structural_reuse = 0
        shots = list(SHOT_TEXT)
        cameras = list(CAMERA_TEXT)
        base_candidates = list(self.pose_library.poses)
        large_batch = batch_size > 100
        if large_batch:
            warnings.append({"type": "large_batch_bounded_search", "candidate_limit": 64, "similarity_reference_limit": 48, "reason": "千级批次使用确定性候选轮换和有界参考集，避免平方级比较"})
        for item_index in range(batch_size):
            if cancel_check and cancel_check():
                raise InterruptedError("批次规划已取消；已完成的规划项保留在会话中")
            shot = shots[item_index % len(shots)] if diversity != "Low" else rng.choice(shots)
            camera = cameras[(item_index * 2 + master_seed) % len(cameras)] if diversity == "High" else rng.choice(cameras)
            scene, scene_check = self.scene_context.choose(rng, settings)
            preferred_poses = set(settings.get("pose_preferences", []))
            candidates = [pose for pose in base_candidates if (not scene["compatible_actions"] or pose["action_group"] in scene["compatible_actions"]) and (not preferred_poses or pose["pose_id"] in preferred_poses)]
            if item_index >= len(base_candidates):
                candidates += [self.pose_library.mirrored(pose) for pose in candidates]
            if not candidates:
                raise SceneConstraintError(f"场景 {scene['scene_id']} 没有可用姿势结构")
            evaluation_candidates = candidates
            if large_batch and len(candidates) > 64:
                offset = (item_index * 17 + master_seed) % len(candidates)
                rotated = candidates[offset:] + candidates[:offset]
                evaluation_candidates = rotated[:64]
            batch_references = selected_features
            history_references = history_features
            if large_batch:
                if len(selected_features) > 48:
                    recent = selected_features[-32:]
                    earlier = selected_features[:-32]
                    sampled = [earlier[min(len(earlier) - 1, index * len(earlier) // 16)] for index in range(16)] if earlier else []
                    batch_references = recent + sampled
                history_references = history_features[:64]
            evaluated = []
            for pose in evaluation_candidates:
                features = PoseSignature.features(pose, shot, camera)
                signature = PoseSignature.encode(pose, shot, camera)
                batch_similarity = max((PoseSignature.similarity(features, other) for other in batch_references), default=0.0)
                history_similarity = max((PoseSignature.similarity(features, other) for other in history_references), default=0.0)
                similarity = max(batch_similarity, history_similarity)
                reuse_penalty = 0.35 if signature in selected_signatures else 0.0
                score = similarity + reuse_penalty + rng.random() * 0.025
                evaluated.append((score, similarity, signature, features, pose))
            below = [entry for entry in evaluated if entry[1] < threshold and entry[2] not in selected_signatures]
            pool = below or [entry for entry in evaluated if entry[2] not in selected_signatures] or evaluated
            score, similarity, signature, features, pose = min(pool, key=lambda entry: entry[0])
            if similarity >= threshold:
                warnings.append({"item_index": item_index, "type": "similarity_downgrade", "similarity": round(similarity, 4), "reason": "候选池耗尽，选择结构距离最大的姿势"})
            if signature in selected_signatures:
                structural_reuse += 1
            selected_features.append(features)
            selected_signatures.add(signature)
            weather_options = scene["compatible_weather"] or ["clear sky"]
            weather = settings.get("weather") or rng.choice(weather_options)
            position = ["center", "left", "right", "center_left", "center_right"][item_index % 5]
            items.append({
                "item_index": item_index, "scene": copy.deepcopy(scene), "scene_check": scene_check,
                "pose": copy.deepcopy(pose), "pose_signature": signature, "pose_features": features,
                "pose_similarity": round(similarity, 4), "shot": shot, "shot_en": SHOT_TEXT[shot][0], "shot_zh": SHOT_TEXT[shot][1],
                "camera_angle": camera, "camera_en": CAMERA_TEXT[camera][0], "camera_zh": CAMERA_TEXT[camera][1],
                "weather": weather, "subject_position": position,
            })
            if progress:
                progress(item_index + 1)
        return {
            "items": items,
            "statistics": {
                "planned_count": batch_size, "unique_pose_signatures": len(selected_signatures),
                "structural_reuse_count": structural_reuse,
                "shot_distribution": dict(Counter(item["shot"] for item in items)),
                "camera_distribution": dict(Counter(item["camera_angle"] for item in items)),
                "scene_distribution": dict(Counter(item["scene"]["scene_id"] for item in items)),
                "similarity_threshold": threshold,
            },
            "warnings": warnings,
            "resource_hint": f"批次 {batch_size} 条；规划会保留 {batch_size} 个轻量结构项，单条失败不清空其他结果",
        }
