"""结构化/文本 Diff 与仅当前会话有效的压缩备份。"""

from __future__ import annotations

import copy
import difflib
import json
import threading


def structured_diff(before: dict, after: dict, path: str = "") -> list[dict]:
    changes = []
    if type(before) is not type(after):
        return [{"path": path or "$", "operation": "replace", "before": before, "after": after}]
    if isinstance(before, dict):
        for key in sorted(set(before) | set(after)):
            child = f"{path}.{key}" if path else key
            if key not in before:
                changes.append({"path": child, "operation": "add", "before": None, "after": after[key]})
            elif key not in after:
                changes.append({"path": child, "operation": "remove", "before": before[key], "after": None})
            else:
                changes.extend(structured_diff(before[key], after[key], child))
    elif isinstance(before, list):
        if before != after:
            changes.append({"path": path or "$", "operation": "replace_list", "before": before, "after": after})
    elif before != after:
        changes.append({"path": path or "$", "operation": "replace", "before": before, "after": after})
    return changes


def text_diff(before: str, after: str) -> str:
    return "\n".join(difflib.unified_diff(before.splitlines(), after.splitlines(), fromfile="before", tofile="after", lineterm=""))


def diff_report(before: dict, after: dict) -> dict:
    return {"schema_version": "1.0.0", "changes": structured_diff(before, after), "positive_text_diff": text_diff(before.get("positive_prompt_en", ""), after.get("positive_prompt_en", "")), "negative_text_diff": text_diff(before.get("negative_prompt_en", ""), after.get("negative_prompt_en", ""))}


class CompressionSessionStore:
    def __init__(self):
        self._values = {}
        self._lock = threading.RLock()

    @staticmethod
    def key(item: dict) -> tuple:
        return (item.get("workflow_id"), item.get("node_id"), item.get("item_id"), int(item.get("revision", 1)))

    def put(self, original: dict, compressed: dict) -> None:
        with self._lock:
            self._values[self.key(compressed)] = copy.deepcopy(original)

    def restore(self, compressed: dict) -> dict:
        with self._lock:
            key = self.key(compressed)
            if key not in self._values:
                raise KeyError("当前编辑会话没有该修订的压缩备份")
            restored = self._values.pop(key)
            restored["revision"] = int(compressed.get("revision", 1)) + 1
            restored["state"] = "edited"
            restored.setdefault("validation", {})["compressed"] = False
            restored["validation"]["restored_from_revision"] = compressed.get("revision", 1)
            return restored

    def clear(self, item: dict) -> None:
        with self._lock:
            self._values.pop(self.key(item), None)


compression_sessions = CompressionSessionStore()
