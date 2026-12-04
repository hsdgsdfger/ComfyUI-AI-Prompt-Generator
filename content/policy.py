"""内容等级比例分配、最终组合判级与可追踪修正。"""

from __future__ import annotations

from collections import Counter
import copy
import json
from pathlib import Path
import random
import re

from ..core.seeds import derive_seed
from ..storage.json_io import read_json


LEVELS = ("L0", "L1", "L2", "L3")


class ContentPolicy:
    def __init__(self, data_root: Path):
        resource_rules = Path(__file__).resolve().parents[1] / "config" / "content_rules.json"
        user_rules = Path(data_root) / "config" / "content_rules.json"
        self.rules = read_json(user_rules if user_rules.exists() else resource_rules)

    def allocate(self, batch_size: int, maximum: str, ratios: dict | str | None, master_seed: int) -> list[str | None]:
        if maximum not in LEVELS:
            raise ValueError("内容等级必须为 L0、L1、L2 或 L3")
        if not ratios:
            return [None] * batch_size
        if isinstance(ratios, str):
            try:
                ratios = json.loads(ratios)
            except json.JSONDecodeError as error:
                raise ValueError("level_ratios 必须是 JSON 对象") from error
        if not isinstance(ratios, dict):
            raise ValueError("level_ratios 必须是字典")
        allowed = set(LEVELS[: LEVELS.index(maximum) + 1])
        if any(level not in allowed for level in ratios):
            raise ValueError("比例中包含超过最高等级的档位")
        weights = {level: float(ratios.get(level, 0)) for level in LEVELS[: LEVELS.index(maximum) + 1]}
        if any(value < 0 for value in weights.values()) or sum(weights.values()) <= 0:
            raise ValueError("等级比例必须为非负数且总和大于零")
        total = sum(weights.values())
        exact = {level: batch_size * value / total for level, value in weights.items()}
        counts = {level: int(value) for level, value in exact.items()}
        remainder = batch_size - sum(counts.values())
        order = sorted(weights, key=lambda level: (-(exact[level] - counts[level]), LEVELS.index(level)))
        for level in order[:remainder]:
            counts[level] += 1
        allocation = [level for level in LEVELS if level in counts for _ in range(counts[level])]
        random.Random(derive_seed(master_seed, 0, "content_level_allocation")).shuffle(allocation)
        assert len(allocation) == batch_size
        return allocation

    def level_negative_terms(self, level: str) -> list[str]:
        return list(self.rules.get("level_negative_terms", {}).get(level, []))

    @staticmethod
    def _matched(patterns: list[str], text: str) -> list[str]:
        return [pattern for pattern in patterns if re.search(pattern, text, flags=re.IGNORECASE)]

    def judge(self, prompt_data: dict, maximum: str, stage: str = "final_adapter") -> dict:
        positive = prompt_data.get("positive_segments", [])
        negative = prompt_data.get("negative_segments", [])
        positive_text = "\n".join(str(segment.get("text", "")) for segment in positive)
        negative_text = "\n".join(str(segment.get("text", "")) for segment in negative)
        triggers = []
        detected = 0
        for segment in positive:
            own = segment.get("content_level", "L0")
            if own in LEVELS:
                detected = max(detected, LEVELS.index(own))
                if own != "L0":
                    triggers.append({"rule_id": "segment_declared_level", "level": own, "source": segment.get("id"), "segment_id": segment.get("id")})
        for level in LEVELS[1:]:
            for pattern in self._matched(self.rules["patterns"].get(level, []), positive_text):
                detected = max(detected, LEVELS.index(level))
                source = next((segment.get("id") for segment in positive if re.search(pattern, str(segment.get("text", "")), re.I)), None)
                triggers.append({"rule_id": f"pattern:{pattern}", "level": level, "source": source, "segment_id": source})
        for rule in self.rules.get("combination_rules", []):
            if all(re.search(re.escape(term), positive_text, re.I) for term in rule["all"]):
                detected = max(detected, LEVELS.index(rule["level"]))
                triggers.append({"rule_id": rule["rule_id"], "level": rule["level"], "source": "final_combination", "terms": rule["all"]})
        blocked = self._matched(self.rules.get("always_blocked_patterns", []), positive_text)
        minor_characters = [character.get("character_id") for character in prompt_data.get("characters", []) if character.get("adult_status") == "minor"]
        minor_text = self._matched(self.rules.get("minor_markers", []), positive_text)
        if minor_characters and detected > 0:
            blocked.append("minor_character_with_sensitive_content")
        if minor_text and detected > 0:
            blocked.append("minor_marker_with_sensitive_content")
        for pattern in self._matched(self.rules.get("always_blocked_patterns", []), negative_text):
            triggers.append({"rule_id": f"negative_exclusion:{pattern}", "level": "N/A", "source": "negative_prompt", "action": "kept_as_exclusion"})
        level = LEVELS[detected]
        passed = detected <= LEVELS.index(maximum) and not blocked
        action = "accept" if passed else "repair_or_block"
        return {"stage": stage, "passed": passed, "level": level, "maximum": maximum, "triggered_rules": triggers, "blocked_reasons": blocked, "action": action, "minor_characters": minor_characters}

    def repair_segments(self, prompt_data: dict, report: dict) -> tuple[list[dict], list[dict]]:
        """只删除可修正的非锁定高等级片段；锁定冲突保持失败，绝不静默改写。"""
        positive = copy.deepcopy(prompt_data.get("positive_segments", []))
        maximum_index = LEVELS.index(report["maximum"])
        actions = []
        remove_ids = set()
        minor_violation = any(str(reason).startswith("minor_") for reason in report["blocked_reasons"])
        for trigger in report["triggered_rules"]:
            if trigger.get("level") not in LEVELS:
                continue
            trigger_index = LEVELS.index(trigger["level"])
            if trigger_index <= maximum_index and not (minor_violation and trigger_index > 0):
                continue
            segment_id = trigger.get("segment_id")
            if segment_id:
                remove_ids.add(segment_id)
        for pattern in report["blocked_reasons"]:
            for segment in positive:
                if re.search(pattern, str(segment.get("text", "")), re.I):
                    remove_ids.add(segment.get("id"))
        # 组合规则没有单一片段 ID 时，确定性移除最后一个参与组合的非锁定片段。
        if report["level"] != "L0" and LEVELS.index(report["level"]) > maximum_index and not remove_ids:
            for segment in reversed(positive):
                if not segment.get("locked") and segment.get("category") not in {"character", "scene"}:
                    remove_ids.add(segment.get("id"))
                    break
        kept = []
        for segment in positive:
            if segment.get("id") in remove_ids:
                if segment.get("locked"):
                    actions.append({"action": "block_locked_conflict", "segment_id": segment.get("id")})
                    kept.append(segment)
                else:
                    actions.append({"action": "remove_nonlocked_high_level_segment", "segment_id": segment.get("id")})
            else:
                kept.append(segment)
        return kept, actions

    @staticmethod
    def counts(levels: list[str]) -> dict[str, int]:
        return dict(Counter(levels))
