"""AI 结果锁定比对、最终校验、Diff 与安全回退。"""

from __future__ import annotations

import copy
from pathlib import Path

from ..validation.diff import diff_report
from ..validation.validator import PromptValidator
from .provider import OpenAICompatibleProvider, ProviderConfigStore


class AIAssistantService:
    def __init__(self, data_root: Path):
        self.data_root = Path(data_root)
        self.configs = ProviderConfigStore(self.data_root)
        self.validator = PromptValidator(self.data_root)

    @staticmethod
    def _protected_ids(item: dict) -> set[str]:
        protected = set()
        item_locks = item.get("locks", [])
        if any(lock.get("scope") == "item" for lock in item_locks):
            return {segment.get("id") for segment in item.get("positive_segments", []) + item.get("negative_segments", [])}
        locked_categories = {lock.get("target_id") for lock in item_locks if lock.get("scope") == "category"}
        locked_segments = {lock.get("target_id") for lock in item_locks if lock.get("scope") == "segment"}
        locked_characters = {lock.get("target_id") for lock in item_locks if lock.get("scope") == "character"}
        for segment in item.get("positive_segments", []) + item.get("negative_segments", []):
            if segment.get("locked") or segment.get("source") in {"character_locked", "locked", "user_locked"} or segment.get("id") in locked_segments or segment.get("category") in locked_categories or segment.get("character_id") in locked_characters or segment.get("boundary") in locked_characters:
                protected.add(segment.get("id"))
        return protected

    @staticmethod
    def _payload(item: dict, instruction: str) -> dict:
        keys = ("item_id", "item_index", "target_model", "content_level", "scene", "characters", "interactions", "positive_segments", "negative_segments")
        return {"task_input": {key: copy.deepcopy(item.get(key)) for key in keys}, "instruction": instruction, "rules": "只修改非锁定片段；保持所有 ID 稳定；返回结构化 segments。"}

    def _merge_segments(self, original: list[dict], returned: list[dict], protected: set[str], task: str) -> list[dict]:
        original_by_id = {segment.get("id"): segment for segment in original}
        returned_by_id = {}
        for segment in returned:
            if not isinstance(segment, dict) or not isinstance(segment.get("id"), str):
                raise ValueError("AI 片段缺少稳定 ID")
            if segment["id"] in returned_by_id:
                raise ValueError("AI 返回重复片段 ID")
            returned_by_id[segment["id"]] = segment
        missing = protected - set(returned_by_id)
        if missing:
            raise ValueError("AI 删除了锁定片段")
        merged = []
        for segment_id, candidate in returned_by_id.items():
            old = original_by_id.get(segment_id)
            if segment_id in protected:
                for field in ("text", "zh", "weight"):
                    if candidate.get(field, old.get(field)) != old.get(field):
                        raise ValueError(f"AI 修改了锁定片段字段 {field}")
                merged.append(copy.deepcopy(old))
                continue
            base = copy.deepcopy(old) if old else {"category": "custom", "slot": "ai", "source": "ai_generated", "locked": False, "content_level": "L0"}
            for field in ("text", "zh", "weight"):
                if field in candidate:
                    base[field] = candidate[field]
            if not isinstance(base.get("text"), str) or len(base["text"]) > 10000 or not isinstance(base.get("zh", ""), str):
                raise ValueError("AI 片段文本无效或过长")
            if not isinstance(base.get("weight", 1.0), (int, float)):
                raise ValueError("AI 片段权重必须为数值")
            base["source"] = "ai_generated" if old is None or base.get("source") != "user_specified" else base["source"]
            base["locked"] = False
            merged.append(base)
        return merged

    def apply(self, original: dict, task: str, instruction: str = "", provider_id: str | None = None, required: bool = False, provider=None, cancel_check=None) -> dict:
        provider_id = provider_id or self.configs.active_provider_id()
        item = copy.deepcopy(original)
        operation = {"task": task, "provider_id": provider_id, "model": None, "success": False, "fallback": False, "warnings": [], "diff": None}
        try:
            if task not in {"expand", "polish", "translate", "semantic_check"}:
                raise ValueError("该节点任务必须是 expand、polish、translate 或 semantic_check")
            if provider is None:
                config = self.configs.runtime(provider_id)
                operation["model"] = config.get("model")
                provider = OpenAICompatibleProvider(config)
            else:
                operation["model"] = provider.config.get("model")
            response = provider.complete(task, self._payload(item, instruction), cancel_check)
            operation["warnings"] = response.get("warnings", [])
            if task == "semantic_check":
                operation["semantic_report"] = {"issues": response.get("issues", []), "summary": response.get("summary", "")}
                operation["success"] = True
            else:
                protected = self._protected_ids(item)
                positive_ids = {segment.get("id") for segment in item.get("positive_segments", [])}
                negative_ids = {segment.get("id") for segment in item.get("negative_segments", [])}
                positive_protected = protected & positive_ids
                negative_protected = protected & negative_ids
                positive_returned = [segment for segment in response["segments"] if segment.get("category") != "negative"]
                negative_returned = [segment for segment in response["segments"] if segment.get("category") == "negative"]
                item["positive_segments"] = self._merge_segments(item.get("positive_segments", []), positive_returned, positive_protected, task)
                if negative_returned:
                    item["negative_segments"] = self._merge_segments(item.get("negative_segments", []), negative_returned, negative_protected, task)
                elif negative_protected:
                    raise ValueError("AI 未返回受保护的负面片段")
                item, report, correction = self.validator.repair(item, auto_correct=False)
                if not report["passed"]:
                    raise ValueError("AI 结果未通过最终 Validator 或内容等级检查")
                operation["diff"] = correction["diff"]
                operation["success"] = True
        except Exception as error:
            operation["fallback"] = True
            operation["error"] = str(error)[:500]
            item = copy.deepcopy(original)
            if required:
                raise RuntimeError(f"AI 任务必须成功，已终止：{operation['error']}") from error
        item.setdefault("ai_operations", []).append(operation)
        return item
