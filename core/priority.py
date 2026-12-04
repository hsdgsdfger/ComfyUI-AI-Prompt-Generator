"""锁定、指定、角色、预设、随机和 AI 的确定性优先级。"""

from __future__ import annotations

import copy
import hashlib
from typing import Any


SOURCE_PRIORITY = {"locked": 60, "user_specified": 50, "character_locked": 40, "preset": 30, "random": 20, "ai_generated": 10}


class PriorityConflictError(ValueError):
    """高优先级约束之间发生不可静默解决的冲突。"""


def make_lock(scope: str, object_id: str, value: Any, source: str = "user") -> dict[str, Any]:
    if scope not in {"whole_item", "character", "category", "term"}:
        raise ValueError("锁定粒度无效")
    serialized = str(value)
    return {
        "lock_id": f"lock_{scope}_{object_id}", "scope": scope, "object_id": object_id,
        "value": copy.deepcopy(value), "value_sha256": hashlib.sha256(serialized.encode("utf-8")).hexdigest(),
        "source": source,
    }


class PriorityResolver:
    def resolve(self, candidates: list[dict[str, Any]], locks: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        locks = locks or []
        by_slot: dict[str, list[dict[str, Any]]] = {}
        for candidate in candidates:
            if candidate.get("source") not in SOURCE_PRIORITY:
                raise ValueError(f"未知候选来源：{candidate.get('source')}")
            by_slot.setdefault(candidate["slot"], []).append(candidate)
        user_locks = {lock["object_id"]: lock for lock in locks if lock["scope"] in {"category", "term"}}
        for slot, lock in user_locks.items():
            character_candidate = next((item for item in by_slot.get(slot, []) if item["source"] == "character_locked"), None)
            if character_candidate and str(character_candidate["text"]) != str(lock["value"]):
                raise PriorityConflictError(f"用户锁定与角色身份锁定在 {slot} 上冲突，请调整锁定内容")
        resolved = []
        for slot, values in by_slot.items():
            selected = sorted(values, key=lambda item: SOURCE_PRIORITY[item["source"]], reverse=True)[0]
            if slot in user_locks:
                selected = {**selected, "text": user_locks[slot]["value"], "zh": user_locks[slot]["value"], "source": "locked", "locked": True}
            resolved.append(copy.deepcopy(selected))
        for slot, lock in user_locks.items():
            if slot not in by_slot:
                resolved.append({"slot": slot, "text": lock["value"], "zh": lock["value"], "category": slot, "source": "locked", "locked": True, "weight": 1.0})
        return resolved

    def assert_preserved(self, before: list[dict[str, Any]], after: list[dict[str, Any]]) -> None:
        locked = {(item["slot"], str(item["text"])) for item in before if item.get("locked") or item.get("source") == "character_locked"}
        remaining = {(item["slot"], str(item["text"])) for item in after}
        missing = locked - remaining
        if missing:
            raise PriorityConflictError(f"锁定内容被修改：{sorted(missing)}")
