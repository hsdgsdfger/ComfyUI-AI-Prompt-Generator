"""场景库版本加载与硬/软/创意例外兼容检查。"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from ..storage.json_io import atomic_write_json, read_json
from ..storage.paths import PLUGIN_ROOT


class SceneConstraintError(ValueError):
    """场景硬约束冲突。"""


class SceneLibrary:
    def __init__(self, data_root: Path):
        self.data_root = Path(data_root)
        self.user_path = self.data_root / "vocabularies" / "scenes.json"
        if not self.user_path.exists():
            atomic_write_json(self.user_path, read_json(PLUGIN_ROOT / "resources" / "scenes" / "default.json"))
        self.payload = read_json(self.user_path)
        if self.payload.get("schema_version") != "1.0.0":
            raise ValueError("场景库 Schema 版本不兼容")
        self.scenes = self.payload["scenes"]

    def get(self, scene_id: str) -> dict[str, Any] | None:
        return next((scene for scene in self.scenes if scene["scene_id"] == scene_id), None)

    def manifest(self) -> dict[str, Any]:
        return {"library_version": self.payload["library_version"], "content_sha256": self.payload["content_sha256"], "scene_count": len(self.scenes)}


class SceneContext:
    def __init__(self, library: SceneLibrary):
        self.library = library

    def check(self, scene: dict[str, Any], weather: str | None = None, clothing_subcategory: str | None = None, action_group: str | None = None, context_flags: set[str] | None = None, other_scene_ids: set[str] | None = None, allow_creative_exception: bool = False) -> dict[str, Any]:
        context_flags = context_flags or set(scene["required_context"])
        other_scene_ids = other_scene_ids or set()
        hard = []
        soft = []
        exceptions = []
        creative_allowed = allow_creative_exception and "allow_creative_contrast" in scene["exception_conditions"]
        def conflict(kind: str, message: str) -> None:
            if creative_allowed:
                exceptions.append(f"Creative Exception：{message}")
            else:
                (hard if kind == "hard" else soft).append(message)
        if weather:
            if weather in scene["incompatible_weather"]:
                conflict("hard", f"天气 {weather} 与场景 {scene['scene_id']} 硬冲突")
            elif scene["compatible_weather"] and weather not in scene["compatible_weather"]:
                conflict("soft", f"天气 {weather} 不是场景常规天气，已降权")
        if clothing_subcategory and scene["compatible_clothing"] and clothing_subcategory not in scene["compatible_clothing"]:
            conflict("hard", f"服装类别 {clothing_subcategory} 与场景不兼容")
        if action_group and scene["compatible_actions"] and action_group not in scene["compatible_actions"]:
            conflict("hard", f"动作 {action_group} 与场景空间不兼容")
        missing = set(scene["required_context"]) - context_flags
        if missing:
            hard.append(f"缺少必要场景上下文：{sorted(missing)}")
        forbidden = set(scene["forbidden_context"]) & context_flags
        if forbidden:
            hard.append(f"出现禁止场景上下文：{sorted(forbidden)}")
        mixed = set(scene["incompatible_scenes"]) & other_scene_ids
        if mixed:
            hard.append(f"不能与共现场景组合：{sorted(mixed)}")
        return {"passed": not hard, "hard_conflicts": hard, "soft_warnings": soft, "creative_exceptions": exceptions}

    def choose(self, rng: random.Random, settings: dict[str, Any], action_group: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
        preferred = set(settings.get("scene_preferences", []))
        theme = settings.get("scene_theme")
        candidates = [scene for scene in self.library.scenes if (not preferred or scene["scene_id"] in preferred) and (not theme or scene["theme"] == theme)]
        if not candidates:
            raise SceneConstraintError("没有符合场景偏好的候选")
        weather = settings.get("weather")
        clothing = settings.get("clothing_subcategory")
        evaluations = [(scene, self.check(scene, weather, clothing, action_group, settings.get("context_flags"), settings.get("other_scene_ids"), bool(settings.get("allow_creative_exception")))) for scene in candidates]
        valid = [(scene, result) for scene, result in evaluations if result["passed"]]
        if not valid:
            reasons = [message for _, result in evaluations for message in result["hard_conflicts"]]
            raise SceneConstraintError("所有场景均触发硬冲突：" + "；".join(reasons[:5]))
        weights = [1.0 if not result["soft_warnings"] else 0.25 for _, result in valid]
        scene, result = rng.choices(valid, weights=weights, k=1)[0]
        return scene, result
