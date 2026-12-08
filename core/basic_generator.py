"""完全离线的基础双语文本组合；后续流水线复用同一条目契约。"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import random
import re
import uuid

from ..adapters.registry import AdapterRegistry
from ..characters.services import CharacterService, PresetService
from ..content.policy import ContentPolicy
from ..history.memory import PoseMemoryRepository
from ..core.characters import MultiCharacterPlanner
from ..core.seeds import derive_seed, normalize_seed
from ..core.planner import BatchPlanner
from ..poses.signature import PoseLibrary, PoseSignature
from ..scenes.context import SceneContext, SceneLibrary
from ..version import CORE_ALGORITHM_VERSION, GENERATION_PLAN_SCHEMA_VERSION, PLUGIN_VERSION, PROMPT_DATA_SCHEMA_VERSION
from ..vocabulary.catalog import CatalogRepository
from ..vocabulary.repository import VocabularyRepository
from ..validation.validator import PromptValidator

_WILDCARD_GROUP = re.compile(r"\{([^{}]+)\}")
_WEIGHTED_OPTION = re.compile(r"^\s*(\d+(?:\.\d+)?)::(.*)$", re.DOTALL)


def expand_wildcards(text: str, rng: random.Random, max_passes: int = 32) -> str:
    """确定性展开 `{a|b|c}` 及 `{2::rare|common}` 嵌套通配语法。"""
    current = str(text)
    for _ in range(max_passes):
        changed = False

        def replace_group(match: re.Match) -> str:
            nonlocal changed
            body = match.group(1)
            if "|" not in body:
                return match.group(0)
            changed = True
            choices = body.split("|")
            weights: list[float] = []
            values: list[str] = []
            for option in choices:
                weighted = _WEIGHTED_OPTION.match(option)
                if weighted:
                    weights.append(max(0.0, float(weighted.group(1))))
                    values.append(weighted.group(2))
                else:
                    weights.append(1.0)
                    values.append(option)
            if sum(weights) <= 0:
                return rng.choice(values)
            return rng.choices(values, weights=weights, k=1)[0]

        updated = _WILDCARD_GROUP.sub(replace_group, current)
        current = updated
        if not changed:
            break
    return current


class BasicGenerator:
    def __init__(self, data_root: Path, database=None):
        self.data_root = Path(data_root)
        self.vocabulary = VocabularyRepository(self.data_root, database)
        self.adapters = AdapterRegistry(self.data_root)
        self.characters = CharacterService(self.data_root)
        self.presets = PresetService(self.data_root)
        self.scene_library = SceneLibrary(self.data_root)
        self.pose_library = PoseLibrary(self.data_root)
        self.batch_planner = BatchPlanner(SceneContext(self.scene_library), self.pose_library)
        self.content_policy = ContentPolicy(self.data_root)
        self.pose_memory = PoseMemoryRepository(database) if database is not None else None
        self.validator = PromptValidator(self.data_root)

    def _segment(self, entry: dict, category: str, weight: float = 1.0) -> dict:
        return {
            "id": entry["vocabulary_id"], "text": entry["en"], "zh": entry.get("zh") or entry["en"],
            "category": category, "slot": entry["subcategory"], "weight": weight, "locked": False, "source": "random",
            "translated": bool(entry.get("zh")), "content_level": entry.get("content_level", "L0"),
        }

    def _resolve_context(self, settings: dict) -> tuple[dict, list[dict], dict]:
        resolved = {key: (value if callable(value) else copy.deepcopy(value)) for key, value in settings.items()}
        preset = resolved.get("preset") or {}
        preset_id = resolved.get("preset_id", "")
        if not preset and preset_id:
            preset = self.presets.repository.get(preset_id) or {}
            if not preset:
                raise ValueError(f"预设 {preset_id} 不存在")
        if preset:
            resolved["preset_warnings"] = self.presets.reference_warnings(preset)
            for key in ("scene_preferences", "pose_preferences", "clothing_preferences", "style_preferences", "exclusions", "output_format"):
                if preset.get(key) and not resolved.get(key):
                    resolved[key] = copy.deepcopy(preset[key])
        character_ids = resolved.get("character_ids") or []
        if preset and (not character_ids or character_ids == ["char_generic"]):
            if preset.get("locked_character_id"):
                character_ids = [preset["locked_character_id"]]
            elif preset.get("character_references"):
                character_ids = [reference["character_id"] for reference in preset["character_references"]]
        if not character_ids:
            character_ids = ["char_generic"]
        templates = []
        for index, character_id in enumerate(character_ids):
            template = self.characters.repository.get(character_id)
            if template is None:
                raise ValueError(f"角色模板 {character_id} 不存在或已删除")
            template = copy.deepcopy(template)
            template["role_label"] = "main" if index == 0 else f"secondary_{index}"
            if character_id in resolved.get("character_positions", {}):
                template["relative_position"] = resolved["character_positions"][character_id]
            elif len(character_ids) == 1:
                template["relative_position"] = "center"
            templates.append(template)
        return resolved, templates, preset

    def generate(self, settings: dict) -> tuple[list[dict], dict]:
        self._partial_context = None
        try:
            return self._generate_impl(settings)
        except Exception as error:
            context = self._partial_context
            if not context or not context["results"]:
                raise
            results = context["results"]
            failed_index = context.get("current_item_index", len(results))
            failed_items = [{"item_index": failed_index, "error_type": type(error).__name__, "error": str(error)[:500], "unprocessed_count": max(0, context["batch_size"] - len(results))}]
            plan = {
                "schema_version": GENERATION_PLAN_SCHEMA_VERSION, "generation_id": context["generation_id"], "batch_id": context["batch_id"],
                "workflow_id": context["workflow_id"], "node_id": context["node_id"], "master_seed": context["master_seed"],
                "planned_count": context["batch_size"], "actual_count": len(results), "cancelled": False, "aborted": True,
                "blocked_count": sum(1 for item in results if item.get("blocked")), "failed_count": max(1, context["batch_size"] - len(results)),
                "failed_items": failed_items, "items": context["plan_items"],
                "planned_level_counts": self.content_policy.counts([level or f"up_to_{context['max_level']}" for level in context["level_allocation"]]),
                "actual_level_counts": self.content_policy.counts([item["content_level"] for item in results]),
                "diversity_statistics": context["spatial_plan"]["statistics"], "planning_warnings": context["spatial_plan"]["warnings"], "preview_digest": "",
            }
            plan["preview_digest"] = hashlib.sha256(json.dumps({"generation_id": plan["generation_id"], "batch_id": plan["batch_id"], "items": plan["items"], "failures": failed_items}, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
            for item in results:
                item["generation_plan_digest"] = plan["preview_digest"]
            return results, plan

    def _generate_impl(self, settings: dict) -> tuple[list[dict], dict]:
        settings, character_templates, preset = self._resolve_context(settings)
        batch_size = settings.get("batch_size", 1)
        if not isinstance(batch_size, int) or batch_size < 1 or batch_size > 2000:
            raise ValueError("batch_size 必须是 1～2000 的整数")
        target_model = settings.get("target_model", "Anima")
        max_level = settings.get("content_level", "L0")
        master_seed = normalize_seed(settings.get("seed_mode", "fixed"), int(settings.get("master_seed", 0)))
        level_allocation = self.content_policy.allocate(batch_size, max_level, settings.get("level_ratios"), master_seed)
        generation_id = str(settings.get("generation_id") or f"gen_{uuid.uuid4()}")
        batch_id = str(settings.get("batch_id") or f"batch_{uuid.uuid4()}")
        workflow_id = str(settings.get("workflow_id", "unsaved"))
        node_id = str(settings.get("node_id", "0"))
        instance_uuid = str(settings.get("instance_uuid") or f"node_{node_id}")
        plan_items = []
        results = []
        selections = (
            ("appearance_expression", "hair", "character"),
            ("appearance_expression", "hair_color", "character"),
            ("appearance_expression", "eyes", "character"),
            ("appearance_expression", "expression", "character"),
            ("clothing_accessories", "tops", "clothing"),
            ("clothing_accessories", "bottoms", "clothing"),
            ("clothing_accessories", "footwear", "clothing"),
            ("composition_lighting_weather", "lighting", "lighting"),
            ("style_quality", "style", "style"),
        )
        pose_history = []
        if settings.get("use_pose_memory") and self.pose_memory is not None:
            pose_history = self.pose_memory.recent(character_templates[0]["character_id"], str(settings.get("project_key", "default")), workflow_id, target_model, int(settings.get("pose_history_limit", 200)))
        spatial_plan = settings.get("spatial_plan") or self.batch_planner.plan(batch_size, master_seed, settings, history=pose_history, cancel_check=settings.get("cancel_check"))
        if len(spatial_plan.get("items", [])) < batch_size:
            raise ValueError("空间规划条目数量小于 batch_size，不能复用旧计划")
        cancelled = False
        self._partial_context = {"results": results, "plan_items": plan_items, "generation_id": generation_id, "batch_id": batch_id, "workflow_id": workflow_id, "node_id": node_id, "master_seed": master_seed, "batch_size": batch_size, "max_level": max_level, "level_allocation": level_allocation, "spatial_plan": spatial_plan, "current_item_index": 0}
        for item_index in range(batch_size):
            self._partial_context["current_item_index"] = item_index
            if settings.get("cancel_check") and settings["cancel_check"]():
                cancelled = True
                break
            target_level = level_allocation[item_index]
            item_level = target_level or max_level
            planned_item = spatial_plan["items"][item_index]
            seed = derive_seed(master_seed, item_index)
            rng = random.Random(seed)
            positive = []
            scene_value = planned_item["scene"]
            positive.append({"id": scene_value["scene_id"], "text": scene_value["name"], "zh": scene_value["name_zh"], "category": "scene", "slot": "scene", "weight": 1.0, "source": "random", "locked": False})
            pose_value = planned_item["pose"]
            selected = {
                "scene": {"vocabulary_id": scene_value["scene_id"], "en": scene_value["name"], "zh": scene_value["name_zh"]},
                "pose": {"vocabulary_id": pose_value["pose_id"], "en": pose_value["text_en"], "zh": pose_value["text_zh"], "subcategory": "structured_pose"},
                "composition": {"en": planned_item["shot_en"], "zh": planned_item["shot_zh"], "vocabulary_id": f"shot_{planned_item['shot']}"},
                "camera": {"en": planned_item["camera_en"], "zh": planned_item["camera_zh"], "vocabulary_id": f"camera_{planned_item['camera_angle']}"},
                "weather": {"en": planned_item["weather"], "zh": planned_item["weather"], "vocabulary_id": f"weather_{planned_item['weather'].replace(' ', '_')}"},
            }
            character_lock_ids = []
            primary = character_templates[0]
            locked_slots = {feature["slot"] for feature in primary.get("identity_locked_features", [])}
            for template in character_templates:
                for feature in template.get("identity_locked_features", []):
                    segment = {**copy.deepcopy(feature), "id": f"{template['character_id']}:{feature['slot']}", "weight": 1.0, "source": "character_locked", "locked": True, "character_id": template["character_id"], "boundary": template["character_id"]}
                    positive.append(segment)
                    character_lock_ids.append(segment["id"])
                lora = template.get("lora", {})
                if settings.get("inline_lora") and lora.get("name"):
                    if not self.adapters.get(target_model).config["supports_inline_lora"]:
                        raise ValueError(f"{target_model} 配置不允许内联 LoRA，已保留在结构化字段")
                    positive.append({"id": f"lora:{template['character_id']}", "text": f"<lora:{lora['name']}:{float(lora.get('suggested_weight', 1.0))}>", "zh": f"角色 LoRA：{lora['name']}", "category": "character", "slot": "lora", "weight": 1.0, "source": "user_specified", "locked": True, "character_id": template["character_id"]})
            primary_pose = self._segment(selected["pose"], "pose")
            primary_pose["character_id"] = primary["character_id"]
            primary_pose["boundary"] = primary["character_id"]
            positive.append(primary_pose)
            for spatial_category in ("composition", "camera", "weather"):
                value = selected[spatial_category]
                positive.append({"id": value["vocabulary_id"], "text": value["en"], "zh": value["zh"], "category": spatial_category, "slot": spatial_category, "weight": float(settings.get("category_weights", {}).get(spatial_category, 1.0)), "source": "random", "locked": False})
            prop_categories = scene_value.get("prop_subcategories", [])
            if prop_categories:
                prop = self.vocabulary.select(rng, category="scenes_props", subcategory=rng.choice(prop_categories), max_level=item_level)
                if prop:
                    positive.append(self._segment(prop, "scene"))
            for category, subcategory, output_category in selections:
                if subcategory in locked_slots or (subcategory == "hair_color" and "hair" in locked_slots):
                    continue
                entry = self.vocabulary.select(rng, category=category, subcategory=subcategory, max_level=item_level)
                if entry is not None:
                    segment = self._segment(entry, output_category, float(settings.get("category_weights", {}).get(output_category, 1.0)))
                    segment["character_id"] = primary["character_id"] if output_category in {"character", "clothing", "pose"} else None
                    positive.append(segment)
                    selected[output_category] = entry
            if settings.get("random_artist"):
                artist_item = CatalogRepository().random_item("artist", rng=rng)
                if artist_item:
                    positive.append({
                        "id": artist_item["id"],
                        "text": artist_item["tags"],
                        "zh": f"画师：{artist_item['name']}",
                        "category": "style",
                        "slot": "artist",
                        "weight": float(settings.get("category_weights", {}).get("style", 1.0)),
                        "source": "random",
                        "locked": False,
                        "content_level": "L0",
                    })
            if settings.get("custom_description"):
                custom_text = expand_wildcards(str(settings["custom_description"]), rng).strip()
                if custom_text:
                    custom_translated = not bool(re.search(r"[A-Za-z]", custom_text)) or bool(settings.get("ai_translation_completed"))
                    custom_zh = custom_text if custom_translated else f"未启用 AI，自定义文本未翻译：{custom_text}"
                    positive.append({"id": "user_custom_description", "text": custom_text, "zh": custom_zh, "category": "custom", "slot": "custom_description", "weight": 1.0, "source": "user_specified", "locked": False, "content_level": "L0", "translated": custom_translated, "translation_status": "translated" if custom_translated else "ai_disabled_untranslated"})
            if target_level and target_level != "L0" and not any(segment.get("content_level") == target_level for segment in positive):
                exact_candidates = [entry for entry in self.vocabulary.entries(include_disabled=False) if entry.get("content_level") == target_level and entry.get("category") != "negative" and entry.get("review_status") == "approved" and not entry.get("blacklisted")]
                if exact_candidates:
                    exact_entry = rng.choice(exact_candidates)
                    exact_segment = self._segment(exact_entry, exact_entry["category"])
                    exact_segment["character_id"] = primary["character_id"]
                    exact_segment["boundary"] = primary["character_id"]
                    positive.append(exact_segment)
            secondary_selections = {}
            for template in character_templates[1:]:
                own = []
                for subcategory in ("tops", "bottoms", "footwear"):
                    entry = self.vocabulary.select(rng, category="clothing_accessories", subcategory=subcategory, max_level=item_level)
                    if entry:
                        own.append(self._segment(entry, "clothing"))
                secondary_pose = self.pose_library.mirrored(pose_value)
                own.append(self._segment({"vocabulary_id": secondary_pose["pose_id"], "en": secondary_pose["text_en"], "zh": secondary_pose["text_zh"], "subcategory": "structured_pose"}, "pose"))
                for segment in own:
                    segment["character_id"] = template["character_id"]
                    segment["boundary"] = template["character_id"]
                positive.extend(own)
                secondary_selections[template["character_id"]] = own
            negative = [self._segment(entry, "negative") for entry in self.vocabulary.entries(include_disabled=False) if entry["category"] == "negative" and entry["subcategory"] in {"base_negative", "anatomy_negative", "face_negative", "artifact_negative", "safety_negative"}]
            for template in character_templates:
                for text in template.get("negative_terms", []):
                    negative.append({"id": f"character_negative:{template['character_id']}:{text}", "text": text, "zh": text, "category": "negative", "slot": "character_negative", "weight": 1.0, "source": "character_locked", "locked": True})
            raw_exclusions = settings.get("exclusions", [])
            if isinstance(raw_exclusions, str):
                raw_exclusions = [value.strip() for value in raw_exclusions.replace("\n", ",").split(",") if value.strip()]
            for text in raw_exclusions:
                negative.append({"id": f"user_exclusion:{text}", "text": str(text), "zh": f"排除：{text}", "category": "negative", "slot": "user_exclusion", "weight": 1.0, "source": "user_specified", "locked": False, "content_level": "L0"})
            existing_negative = {segment["text"].casefold() for segment in negative}
            for text in self.content_policy.level_negative_terms(item_level):
                if text.casefold() not in existing_negative:
                    negative.append({"id": f"level_negative:{item_level}:{text}", "text": text, "zh": f"排除：{text}", "category": "negative", "slot": "level_negative", "weight": 1.0, "source": "rule_engine", "locked": False, "content_level": "L0"})
            adapted = self.adapters.get(target_model).adapt(positive, negative)
            item_id = f"item_{uuid.uuid4()}"
            scene = selected.get("scene", {"vocabulary_id": "scene_unspecified", "en": "unspecified", "zh": "未指定"})
            planned_input = []
            for template in character_templates:
                value = copy.deepcopy(template)
                if template["character_id"] == primary["character_id"]:
                    value["clothing"] = [segment["id"] for segment in positive if segment["category"] == "clothing" and segment.get("character_id") == template["character_id"]]
                    value["pose_signature"] = planned_item["pose_signature"]
                else:
                    own = secondary_selections[template["character_id"]]
                    value["clothing"] = [segment["id"] for segment in own if segment["category"] == "clothing"]
                    value["pose_signature"] = PoseSignature.encode(self.pose_library.mirrored(pose_value), planned_item["shot"], planned_item["camera_angle"])
                planned_input.append(value)
            multi = MultiCharacterPlanner().plan(planned_input, settings.get("relationships", preset.get("relationships", []) if preset else []))
            for planned_character, template in zip(multi["characters"], character_templates):
                planned_character["adult_status"] = self.characters.effective_age_status(template)
                planned_character["lora"] = copy.deepcopy(template.get("lora", {}))
            prompt_data = {
                "schema_version": PROMPT_DATA_SCHEMA_VERSION,
                "plugin_version": PLUGIN_VERSION,
                "core_algorithm_version": CORE_ALGORITHM_VERSION,
                "model_adapter_version": adapted["adapter_version"],
                "generation_id": generation_id, "batch_id": batch_id, "item_id": item_id,
                "workflow_id": workflow_id, "node_id": node_id, "instance_uuid": instance_uuid,
                "item_index": item_index, "seed": seed, "master_seed": master_seed,
                "target_model": target_model, "content_level": item_level,
                "scene": {"id": scene["vocabulary_id"], "name": scene["en"], "name_zh": scene.get("zh", "")},
                "characters": multi["characters"], "interactions": multi["interactions"],
                "composition": selected.get("composition", {}).get("en", "unspecified"),
                "camera": selected.get("camera", {}).get("en", "unspecified"),
                "style": [selected["style"]["vocabulary_id"]] if "style" in selected else [],
                "positive_prompt_en": adapted["positive_prompt_en"], "positive_prompt_zh": adapted["positive_prompt_zh"],
                "negative_prompt_en": adapted["negative_prompt_en"], "negative_prompt_zh": adapted["negative_prompt_zh"],
                "positive_segments": positive, "negative_segments": negative,
                "source_breakdown": {"locked": [], "user_specified": [segment["id"] for segment in positive if segment["source"] == "user_specified"], "character_locked": character_lock_ids, "random": [segment["id"] for segment in positive if segment["source"] == "random"], "ai_generated": []},
                "validation": {"passed": True, "warnings": adapted["warnings"] + settings.get("preset_warnings", []), "compressed": False},
                "generation_settings": {"target_model": target_model, "content_level": max_level, "target_level": target_level, "level_ratios": settings.get("level_ratios"), "batch_size": batch_size, "randomness": settings.get("randomness", "Medium"), "pose_diversity": settings.get("pose_diversity", "High"), "output_format": settings.get("output_format", "default"), "inline_lora": bool(settings.get("inline_lora"))},
                "versions": {"plugin": PLUGIN_VERSION, "core": CORE_ALGORITHM_VERSION, "vocabulary": self.vocabulary.manifest(), "adapter": adapted["adapter_version"], "characters": {template["character_id"]: template.get("version", "1.0.0") for template in character_templates}, "preset": preset.get("version") if preset else None, "scene_library": self.scene_library.manifest(), "pose_library": self.pose_library.manifest()},
                "state": "generated", "revision": 1, "locks": [],
            }
            content_checks = []
            repair_actions = []
            final_report = None
            for attempt in range(4):
                if attempt:
                    adapted = self.adapters.get(target_model).adapt(positive, negative)
                    prompt_data["positive_prompt_en"] = adapted["positive_prompt_en"]
                    prompt_data["positive_prompt_zh"] = adapted["positive_prompt_zh"]
                    prompt_data["negative_prompt_en"] = adapted["negative_prompt_en"]
                    prompt_data["negative_prompt_zh"] = adapted["negative_prompt_zh"]
                    prompt_data["positive_segments"] = positive
                final_report = self.content_policy.judge(prompt_data, item_level, "final_adapter" if attempt == 0 else "post_correction_adapter")
                content_checks.append(final_report)
                if final_report["passed"]:
                    break
                corrected, actions = self.content_policy.repair_segments(prompt_data, final_report)
                repair_actions.extend(actions)
                if len(corrected) == len(positive):
                    break
                positive = corrected
            prompt_data["content_level"] = final_report["level"]
            prompt_data["validation"]["passed"] = final_report["passed"]
            prompt_data["validation"]["content_checks"] = content_checks
            prompt_data["validation"]["repair_actions"] = repair_actions
            if not final_report["passed"]:
                prompt_data["state"] = "validation_failed"
                prompt_data["blocked"] = True
                prompt_data["positive_prompt_en"] = ""
                prompt_data["positive_prompt_zh"] = ""
            if settings.get("quality_check", True):
                prompt_data, validator_report, correction = self.validator.repair(prompt_data, auto_correct=True, max_characters=settings.get("max_characters") or None)
                prompt_data["content_level"] = validator_report["content_report"]["level"]
            results.append(prompt_data)
            plan_items.append({"item_id": item_id, "item_index": item_index, "seed": seed, "content_level": target_level or max_level, "actual_content_level": prompt_data["content_level"], "scene_id": scene["vocabulary_id"], "pose_signature": [character["pose_signature"] for character in multi["characters"]], "state": prompt_data["state"]})
            if settings.get("item_success_callback"):
                settings["item_success_callback"](prompt_data)
            if settings.get("progress_callback"):
                settings["progress_callback"](len(results))
        plan = {
            "schema_version": GENERATION_PLAN_SCHEMA_VERSION, "generation_id": generation_id, "batch_id": batch_id,
            "workflow_id": workflow_id, "node_id": node_id, "master_seed": master_seed,
            "planned_count": batch_size, "actual_count": len(results), "cancelled": cancelled, "blocked_count": sum(1 for item in results if item.get("blocked")), "failed_count": sum(1 for item in results if item.get("state") == "validation_failed"), "items": plan_items,
            "planned_level_counts": self.content_policy.counts([level or f"up_to_{max_level}" for level in level_allocation]), "actual_level_counts": self.content_policy.counts([item["content_level"] for item in results]),
            "diversity_statistics": spatial_plan["statistics"], "planning_warnings": spatial_plan["warnings"],
            "preview_digest": "",
        }
        plan["preview_digest"] = hashlib.sha256(json.dumps({"generation_id": generation_id, "batch_id": batch_id, "master_seed": master_seed, "items": plan_items, "settings": results[0].get("generation_settings", {}) if results else {}, "spatial": spatial_plan["statistics"]}, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        for item in results:
            item["generation_plan_digest"] = plan["preview_digest"]
        return results, plan

    def changed_fingerprint(self, values: dict) -> str:
        if values.get("seed_mode") == "random":
            return f"random:{uuid.uuid4()}"
        stable = {key: value for key, value in values.items() if key not in {"prompt", "extra_pnginfo", "unique_id"}}
        stable["data_manifest"] = self.vocabulary.manifest()
        stable["characters"] = {item["character_id"]: item.get("revision", 1) for item in self.characters.repository.list()}
        stable["presets"] = {item["preset_id"]: item.get("revision", 1) for item in self.presets.repository.list()}
        if values.get("use_pose_memory") and self.pose_memory is not None:
            stable["pose_memory_version"] = self.pose_memory.version()
        return json.dumps(stable, ensure_ascii=False, sort_keys=True, default=str)
