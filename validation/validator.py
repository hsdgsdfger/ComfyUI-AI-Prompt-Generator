"""独立离线 Prompt Validator、确定性修正与长度压缩。"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import re

from ..adapters.registry import AdapterRegistry
from ..content.policy import ContentPolicy
from ..scenes.context import SceneContext, SceneLibrary
from ..storage.json_io import read_json
from .diff import compression_sessions, diff_report


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u4e00-\u9fff ]", " ", str(text).casefold())).strip()


def value_digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


class PromptValidator:
    def __init__(self, data_root: Path):
        self.data_root = Path(data_root)
        self.adapters = AdapterRegistry(self.data_root)
        self.content = ContentPolicy(self.data_root)
        resource = Path(__file__).resolve().parents[1] / "config" / "validation_rules.json"
        user = self.data_root / "config" / "validation_rules.json"
        self.rules = read_json(user if user.exists() else resource)
        self.scene_context = SceneContext(SceneLibrary(self.data_root))

    @staticmethod
    def _protected(segment: dict) -> bool:
        return bool(segment.get("locked")) or segment.get("source") in {"locked", "user_locked", "character_locked"}

    def _locked_value(self, item: dict, scope: str, target: str):
        segments = list(item.get("positive_segments", [])) + list(item.get("negative_segments", []))
        if scope == "item":
            return {key: value for key, value in item.items() if key not in {"revision", "state", "locks", "updated_at", "validation"}}
        if scope == "segment":
            return next((segment for segment in segments if segment.get("id") == target), None)
        if scope == "category":
            return sorted((segment for segment in segments if segment.get("category") == target), key=lambda segment: str(segment.get("id")))
        if scope == "character":
            return next((character for character in item.get("characters", []) if character.get("character_id") == target), None)
        return None

    def analyze(self, item: dict) -> dict:
        issues = []
        required = ("schema_version", "item_id", "generation_id", "batch_id", "item_index", "positive_segments", "negative_segments", "characters")
        for field in required:
            if field not in item:
                issues.append({"code": "structure_missing", "severity": "error", "field": field})
        positive = item.get("positive_segments", [])
        negative = item.get("negative_segments", [])
        seen = {}
        for segment in positive:
            key = (normalize(segment.get("text", "")), segment.get("character_id"))
            if not key[0]:
                issues.append({"code": "empty_segment", "severity": "error", "segment_id": segment.get("id")})
            elif key in seen:
                issues.append({"code": "duplicate_segment", "severity": "warning", "segment_id": segment.get("id"), "duplicate_of": seen[key]})
            else:
                seen[key] = segment.get("id")
        for slot in self.rules.get("unique_slots", []):
            groups = {}
            for segment in positive:
                if segment.get("slot") == slot:
                    groups.setdefault(segment.get("character_id"), []).append(segment)
            for character_id, segments in groups.items():
                if len(segments) > 1:
                    issues.append({"code": "slot_conflict", "severity": "warning", "slot": slot, "character_id": character_id, "segment_ids": [segment.get("id") for segment in segments]})
        for first, second in self.rules.get("semantic_conflicts", []):
            for segment in positive:
                text = normalize(segment.get("text", ""))
                if normalize(first) in text and normalize(second) in text:
                    issues.append({"code": "semantic_conflict", "severity": "warning", "segment_id": segment.get("id"), "terms": [first, second]})
        negative_terms = {normalize(segment.get("text", "")): segment for segment in negative}
        for segment in positive:
            term = normalize(segment.get("text", ""))
            if term in negative_terms:
                other = negative_terms[term]
                severity = "error" if self._protected(segment) and self._protected(other) else "warning"
                issues.append({"code": "positive_negative_conflict", "severity": severity, "segment_id": segment.get("id"), "negative_segment_id": other.get("id")})
        model = item.get("target_model", "Anima")
        adapter = self.adapters.get(model)
        if not adapter.config.get("supports_parenthesized_weights") and re.search(r"\([^\n()]+:\s*\d+(?:\.\d+)?\)", item.get("positive_prompt_en", "")):
            issues.append({"code": "unsupported_weight_syntax", "severity": "error", "model": model})
        if not adapter.config.get("supports_inline_lora") and "<lora:" in item.get("positive_prompt_en", ""):
            issues.append({"code": "unsupported_lora_syntax", "severity": "error", "model": model})
        for lock in item.get("locks", []):
            current = self._locked_value(item, lock["scope"], lock["target_id"])
            if current is None or value_digest(current) != lock.get("value_sha256"):
                issues.append({"code": "lock_violation", "severity": "error", "scope": lock["scope"], "target_id": lock["target_id"]})
        scene_id = item.get("scene", {}).get("id")
        scene = self.scene_context.library.get(scene_id) if scene_id else None
        if scene:
            for segment in positive:
                if segment.get("category") == "clothing":
                    check = self.scene_context.check(scene, clothing_subcategory=segment.get("slot"), context_flags=set(scene.get("required_context", [])))
                    if not check["passed"]:
                        issues.append({"code": "scene_clothing_conflict", "severity": "warning" if not self._protected(segment) else "error", "segment_id": segment.get("id"), "conflicts": check["hard_conflicts"]})
        maximum = item.get("generation_settings", {}).get("content_level", item.get("content_level", "L0"))
        content_report = self.content.judge(item, maximum, "validator_final")
        if not content_report["passed"]:
            issues.append({"code": "content_policy", "severity": "error", "report": content_report})
        passed = not any(issue["severity"] == "error" for issue in issues)
        return {"schema_version": "1.0.0", "passed": passed, "issues": issues, "content_report": content_report, "character_count": len(item.get("positive_prompt_en", "")), "segment_count": len(positive)}

    def _adapt(self, item: dict) -> None:
        adapted = self.adapters.get(item.get("target_model", "Anima")).adapt(item.get("positive_segments", []), item.get("negative_segments", []))
        item.update({key: adapted[key] for key in ("positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh")})

    def repair(self, original: dict, auto_correct: bool = True, max_characters: int | None = None) -> tuple[dict, dict, dict]:
        before = copy.deepcopy(original)
        item = copy.deepcopy(original)
        actions = []
        if auto_correct:
            # 去重：保护项优先，其次用户指定，保留稳定的首个片段。
            unique = []
            seen = set()
            for segment in item.get("positive_segments", []):
                key = (normalize(segment.get("text", "")), segment.get("character_id"))
                if key in seen and not self._protected(segment):
                    actions.append({"action": "remove_duplicate", "segment_id": segment.get("id")})
                    continue
                seen.add(key)
                unique.append(segment)
            item["positive_segments"] = unique
            # 同一角色同一唯一槽位只保留优先级最高的一个。
            for slot in self.rules.get("unique_slots", []):
                groups = {}
                for segment in item["positive_segments"]:
                    if segment.get("slot") == slot:
                        groups.setdefault(segment.get("character_id"), []).append(segment)
                for segments in groups.values():
                    if len(segments) > 1:
                        segments.sort(key=lambda value: (not self._protected(value), self.rules["source_priority"].index(value.get("source")) if value.get("source") in self.rules["source_priority"] else 0))
                        keep = segments[0]
                        for segment in segments[1:]:
                            if not self._protected(segment):
                                item["positive_segments"].remove(segment)
                                actions.append({"action": "resolve_slot_conflict", "removed": segment.get("id"), "kept": keep.get("id")})
            negative_terms = {normalize(segment.get("text", "")): segment for segment in item.get("negative_segments", [])}
            for segment in list(item["positive_segments"]):
                other = negative_terms.get(normalize(segment.get("text", "")))
                if other is not None:
                    if not self._protected(segment):
                        item["positive_segments"].remove(segment)
                        actions.append({"action": "remove_positive_negative_conflict", "segment_id": segment.get("id")})
                    elif not self._protected(other):
                        item["negative_segments"].remove(other)
                        actions.append({"action": "remove_negative_conflict_with_locked_positive", "segment_id": other.get("id")})
            scene = self.scene_context.library.get(item.get("scene", {}).get("id"))
            if scene:
                for segment in list(item["positive_segments"]):
                    if segment.get("category") == "clothing" and not self._protected(segment):
                        check = self.scene_context.check(scene, clothing_subcategory=segment.get("slot"), context_flags=set(scene.get("required_context", [])))
                        if not check["passed"]:
                            item["positive_segments"].remove(segment)
                            actions.append({"action": "remove_scene_incompatible_clothing", "segment_id": segment.get("id")})
            self._adapt(item)
        adapter = self.adapters.get(item.get("target_model", "Anima"))
        limit = max_characters or int(adapter.config.get("max_characters", 1200))
        removed_for_length = []
        if len(item.get("positive_prompt_en", "")) > limit:
            for category in adapter.config.get("compression_order", []):
                candidates = [segment for segment in item["positive_segments"] if segment.get("category") == category and not self._protected(segment)]
                candidates.sort(key=lambda value: (value.get("source") != "random", str(value.get("id"))))
                for segment in candidates:
                    item["positive_segments"].remove(segment)
                    removed_for_length.append(segment.get("id"))
                    self._adapt(item)
                    if len(item["positive_prompt_en"]) <= limit:
                        break
                if len(item["positive_prompt_en"]) <= limit:
                    break
        self._adapt(item)
        report = self.analyze(item)
        item.setdefault("validation", {})["passed"] = report["passed"]
        item["validation"]["validator"] = report
        item["validation"]["correction_actions"] = actions
        item["validation"]["compressed"] = bool(removed_for_length)
        item["validation"]["compression"] = {"before_characters": len(before.get("positive_prompt_en", "")), "after_characters": len(item.get("positive_prompt_en", "")), "limit": limit, "removed_segment_ids": removed_for_length}
        if not report["passed"] and report["content_report"]["blocked_reasons"]:
            item["state"] = "validation_failed"
            item["positive_prompt_en"] = ""
            item["positive_prompt_zh"] = ""
        diff = diff_report({key: before.get(key) for key in ("positive_segments", "negative_segments", "positive_prompt_en", "negative_prompt_en")}, {key: item.get(key) for key in ("positive_segments", "negative_segments", "positive_prompt_en", "negative_prompt_en")})
        if removed_for_length:
            compression_sessions.put(before, item)
        return item, report, {"actions": actions, "diff": diff, "restorable": bool(removed_for_length)}

    @staticmethod
    def restore(item: dict) -> dict:
        return compression_sessions.restore(item)
