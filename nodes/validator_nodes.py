"""Prompt Validator 独立节点。"""

from __future__ import annotations

import json

from ..server.runtime import get_runtime
from ..validation.validator import PromptValidator


class PromptValidatorNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "validate"
    RETURN_TYPES = ("PROMPT_DATA", "STRING", "STRING", "STRING", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("prompt_data", "positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh", "validation_json", "diff_json", "status")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"prompt_data": ("PROMPT_DATA",), "operation": (["validate", "repair", "restore_compression"],), "auto_correct": ("BOOLEAN", {"default": True}), "max_characters": ("INT", {"default": 0, "min": 0, "max": 100000})}}

    def validate(self, prompt_data, operation, auto_correct, max_characters):
        validator = PromptValidator(get_runtime().data_root)
        if operation == "restore_compression":
            item = validator.restore(prompt_data)
            report = validator.analyze(item)
            correction = {"actions": [{"action": "restore_compression_backup"}], "diff": {}, "restorable": False}
        elif operation == "repair":
            item, report, correction = validator.repair(prompt_data, auto_correct, max_characters or None)
        else:
            item = prompt_data
            report = validator.analyze(item)
            correction = {"actions": [], "diff": {}, "restorable": False}
        status = "通过" if report["passed"] else "校验失败"
        status += f"；问题 {len(report['issues'])}；压缩={item.get('validation', {}).get('compressed', False)}；可恢复={correction['restorable']}"
        return (item, item["positive_prompt_en"], item["positive_prompt_zh"], item["negative_prompt_en"], item["negative_prompt_zh"], json.dumps(report, ensure_ascii=False), json.dumps(correction, ensure_ascii=False), status)
