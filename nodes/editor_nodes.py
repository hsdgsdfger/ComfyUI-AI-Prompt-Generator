"""Prompt Editor 节点接口；重交互画布由 Web Extension 调用同一服务。"""

from __future__ import annotations

from ..editing.service import EditingService
from ..server.runtime import get_runtime


class PromptEditorNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "edit"
    RETURN_TYPES = ("PROMPT_DATA", "STRING", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("prompt_data", "positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh", "status")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "prompt_data": ("PROMPT_DATA",),
            "operation": (["save", "edit_text", "regenerate_item", "regenerate_category", "lock_item", "lock_category", "lock_segment", "unlock", "archive"],),
            "target_id": ("STRING", {"default": ""}),
            "expected_revision": ("INT", {"default": 0, "min": 0}),
            "positive_text": ("STRING", {"default": "", "multiline": True}),
            "negative_text": ("STRING", {"default": "", "multiline": True}),
        }}

    def edit(self, prompt_data, operation, target_id, expected_revision, positive_text, negative_text):
        runtime = get_runtime()
        service = EditingService(runtime.data_root, runtime.database)
        item = service.create(prompt_data)
        context = service.context(item)
        revision = expected_revision or item["revision"]
        if operation == "save":
            result = service.edit(context, item["item_id"], revision, prompt_data)
        elif operation == "edit_text":
            result = service.edit_text(context, item["item_id"], revision, positive_text or None, negative_text or None)
        elif operation == "regenerate_item":
            result = service.regenerate_item(context, item["item_id"], revision)
        elif operation == "regenerate_category":
            result = service.regenerate_category(context, item["item_id"], revision, target_id)
        elif operation == "lock_item":
            result = service.add_lock(context, item["item_id"], revision, "item")
        elif operation == "lock_category":
            result = service.add_lock(context, item["item_id"], revision, "category", target_id)
        elif operation == "lock_segment":
            result = service.add_lock(context, item["item_id"], revision, "segment", target_id)
        elif operation == "unlock":
            result = service.remove_lock(context, item["item_id"], revision, target_id)
        elif operation == "archive":
            result = service.archive(context, item["item_id"], revision)
        else:
            raise ValueError("未知编辑操作")
        status = f"{operation} 完成；item_id={result['item_id']}；revision={result['revision']}；state={result['state']}"
        return (result, result["positive_prompt_en"], result["positive_prompt_zh"], result["negative_prompt_en"], result["negative_prompt_zh"], status)
