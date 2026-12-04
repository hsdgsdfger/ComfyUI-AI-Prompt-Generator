"""角色、预设、词库和 Adapter 独立模块节点。"""

from __future__ import annotations

import copy

from ..adapters.registry import AdapterRegistry
from ..characters.services import CharacterService, PresetService
from ..core.overrides import merge_override
from ..server.runtime import get_runtime
from ..vocabulary.repository import VocabularyRepository


def _single(value):
    return value[0] if isinstance(value, list) and value else value


class CharacterProfileNode:
    CATEGORY = "提示词生成器/模块"
    FUNCTION = "profile"
    RETURN_TYPES = ("OVERRIDE_CONFIG", "PIPELINE_CONTEXT", "STRING")
    RETURN_NAMES = ("override_config", "pipeline_context", "status")

    @classmethod
    def INPUT_TYPES(cls):
        runtime = get_runtime()
        ids = [item["character_id"] for item in CharacterService(runtime.data_root).repository.list()]
        return {"required": {"character_id": (ids or ["char_generic"],), "relative_position": (["center", "far_left", "left", "center_left", "center_right", "right", "far_right"], {"default": "center"})}, "optional": {"override_config": ("OVERRIDE_CONFIG",)}}

    def profile(self, character_id, relative_position, override_config=None):
        service = CharacterService(get_runtime().data_root)
        character = service.repository.get(character_id)
        if character is None:
            raise ValueError(f"角色模板 {character_id} 不存在")
        addition = {"schema_version": "1.0.0", "overrides": {"character_ids": [character_id], "character_positions": {character_id: relative_position}}}
        merged = merge_override(_single(override_config), addition)
        context = {"schema_version": "1.0.0", "kind": "character_profile", "connected": True, "character": character}
        return (merged, context, "已连接角色模板")


class PromptPresetNode:
    CATEGORY = "提示词生成器/模块"
    FUNCTION = "preset"
    RETURN_TYPES = ("OVERRIDE_CONFIG", "STRING")
    RETURN_NAMES = ("override_config", "status")

    @classmethod
    def INPUT_TYPES(cls):
        runtime = get_runtime()
        service = PresetService(runtime.data_root)
        ids = [item["preset_id"] for item in service.repository.list()]
        return {"required": {"preset_id": (ids or ["preset_cafe_portrait"],)}, "optional": {"override_config": ("OVERRIDE_CONFIG",)}}

    def preset(self, preset_id, override_config=None):
        service = PresetService(get_runtime().data_root)
        preset = service.repository.get(preset_id)
        if preset is None:
            raise ValueError(f"预设 {preset_id} 不存在")
        warnings = service.reference_warnings(preset)
        addition = {"schema_version": "1.0.0", "overrides": {"preset_id": preset_id, "preset": preset}}
        return (merge_override(_single(override_config), addition), "；".join(warnings) if warnings else "已加载预设")


class VocabularyLoaderNode:
    CATEGORY = "提示词生成器/模块"
    FUNCTION = "load_vocabulary"
    RETURN_TYPES = ("OVERRIDE_CONFIG", "STRING")
    RETURN_NAMES = ("override_config", "status")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"category": (["all", "appearance_expression", "clothing_accessories", "actions_interactions", "scenes_props", "composition_lighting_weather", "style_quality", "negative"], {"default": "all"}), "include_disabled": ("BOOLEAN", {"default": False})}, "optional": {"override_config": ("OVERRIDE_CONFIG",)}}

    def load_vocabulary(self, category, include_disabled, override_config=None):
        runtime = get_runtime()
        repository = VocabularyRepository(runtime.data_root, runtime.database)
        entries = [entry for entry in repository.entries(include_disabled=include_disabled) if category == "all" or entry["category"] == category]
        addition = {"schema_version": "1.0.0", "overrides": {"vocabulary_filter": {"category": category, "include_disabled": include_disabled}}}
        return (merge_override(_single(override_config), addition), f"已加载 {len(entries)} 条词条")


class ModelAdapterNode:
    CATEGORY = "提示词生成器/模块"
    FUNCTION = "adapt"
    INPUT_IS_LIST = True
    RETURN_TYPES = ("PROMPT_DATA", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("prompt_data", "positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh")
    OUTPUT_IS_LIST = (True, True, True, True, True)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"prompt_data": ("PROMPT_DATA",), "target_model": (["Anima", "Krea 2", "MOSS-Image"],)}}

    def adapt(self, prompt_data, target_model):
        items = prompt_data if isinstance(prompt_data, list) else [prompt_data]
        model = target_model[0] if isinstance(target_model, list) else target_model
        adapter = AdapterRegistry(get_runtime().data_root).get(model)
        output = []
        for source in items:
            item = copy.deepcopy(source)
            result = adapter.adapt(item.get("positive_segments", []), item.get("negative_segments", []))
            item.update({key: result[key] for key in ("positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh")})
            item["target_model"] = model
            item["model_adapter_version"] = adapter.version
            item["generation_settings"]["target_model"] = model
            output.append(item)
        return (output, [item["positive_prompt_en"] for item in output], [item["positive_prompt_zh"] for item in output], [item["negative_prompt_en"] for item in output], [item["negative_prompt_zh"] for item in output])
