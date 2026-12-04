"""角色模板校验、成年状态判断与预设引用诊断。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..storage.resource_repository import JsonResourceRepository

MINOR_MARKERS = {"child", "childlike", "underage", "minor", "未成年", "儿童", "幼童"}


class CharacterService:
    def __init__(self, data_root: Path):
        self.repository = JsonResourceRepository(data_root, "characters", "character_id")

    def validate(self, character: dict[str, Any]) -> dict[str, Any]:
        required = ("character_id", "name", "adult_status", "identity_locked_features", "variable_features", "version")
        if any(field not in character for field in required):
            raise ValueError("角色模板字段不完整")
        if character["adult_status"] not in {"adult", "minor", "unspecified"}:
            raise ValueError("adult_status 必须为 adult、minor 或 unspecified")
        age = character.get("age")
        if age is not None and (not isinstance(age, int) or age < 0 or age > 130):
            raise ValueError("角色年龄必须为空或 0～130 的整数")
        if character["adult_status"] == "adult" and age is not None and age < 18:
            raise ValueError("成年声明与明确年龄冲突")
        if not isinstance(character["identity_locked_features"], list):
            raise ValueError("身份锁定特征必须是数组")
        for feature in character["identity_locked_features"]:
            if not isinstance(feature, dict) or not feature.get("slot") or not feature.get("text"):
                raise ValueError("身份锁定特征必须包含 slot 和 text")
        character.setdefault("lora", {"name": "", "suggested_weight": 1.0, "inline_enabled": False})
        return character

    def save(self, character: dict[str, Any], expected_revision: int | None = None) -> dict[str, Any]:
        return self.repository.save(self.validate(character), expected_revision)

    def effective_age_status(self, character: dict[str, Any]) -> str:
        if character.get("adult_status") == "minor":
            return "minor"
        age = character.get("age")
        if isinstance(age, int) and age < 18:
            return "minor"
        searchable = " ".join(str(character.get(field, "")) for field in ("identity_description", "description", "appearance")).casefold()
        if any(marker in searchable for marker in MINOR_MARKERS):
            return "minor"
        return "adult" if character.get("adult_status") == "adult" else "unspecified"


class PresetService:
    def __init__(self, data_root: Path):
        self.repository = JsonResourceRepository(data_root, "presets", "preset_id")
        self.characters = CharacterService(data_root)

    def validate(self, preset: dict[str, Any]) -> dict[str, Any]:
        if not preset.get("preset_id") or not preset.get("name"):
            raise ValueError("预设 ID 和名称不能为空")
        references = preset.get("character_references", [])
        if not isinstance(references, list):
            raise ValueError("角色引用必须是数组")
        probabilities = [float(reference.get("probability", 0)) for reference in references]
        if any(value < 0 for value in probabilities):
            raise ValueError("角色出现概率不能为负数")
        if references and sum(probabilities) <= 0:
            raise ValueError("至少一个角色出现概率必须大于零")
        if preset.get("content_level", "L0") not in {"L0", "L1", "L2", "L3"}:
            raise ValueError("预设内容等级无效")
        return preset

    def save(self, preset: dict[str, Any], expected_revision: int | None = None) -> dict[str, Any]:
        return self.repository.save(self.validate(preset), expected_revision)

    def reference_warnings(self, preset: dict[str, Any]) -> list[str]:
        warnings = []
        for reference in preset.get("character_references", []):
            character_id = reference.get("character_id", "")
            if self.characters.repository.get(character_id) is None:
                warnings.append(f"引用的角色 {character_id} 已删除或不存在")
        locked_id = preset.get("locked_character_id")
        if locked_id and self.characters.repository.get(locked_id) is None:
            warnings.append(f"锁定角色 {locked_id} 已删除或不存在")
        return warnings
