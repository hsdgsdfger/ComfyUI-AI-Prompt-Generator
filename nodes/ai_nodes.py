"""AI Prompt Assistant 节点。"""

from __future__ import annotations

import json

from ..ai.assistant import AIAssistantService
from ..server.runtime import get_runtime


class AIPromptAssistantNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "assist"
    RETURN_TYPES = ("PROMPT_DATA", "STRING", "STRING", "STRING", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("prompt_data", "positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh", "ai_report", "diff_json", "status")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"prompt_data": ("PROMPT_DATA",), "task": (["expand", "polish", "translate", "semantic_check"],), "instruction": ("STRING", {"default": "", "multiline": True}), "provider_id": ("STRING", {"default": "default"}), "required_success": ("BOOLEAN", {"default": False})}}

    def assist(self, prompt_data, task, instruction, provider_id, required_success):
        service = AIAssistantService(get_runtime().data_root)
        item = service.apply(prompt_data, task, instruction, provider_id, required_success)
        operation = item["ai_operations"][-1]
        status = "AI 成功并通过最终校验" if operation["success"] else "AI 失败，已安全回退到本地原始结果"
        return (item, item["positive_prompt_en"], item["positive_prompt_zh"], item["negative_prompt_en"], item["negative_prompt_zh"], json.dumps(operation, ensure_ascii=False), json.dumps(operation.get("diff") or {}, ensure_ascii=False), status)
