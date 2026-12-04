"""Attach Prompt Metadata：不保存图片、不修改像素。"""

from __future__ import annotations

from ..metadata.attach import attach_metadata


class AttachPromptMetadataNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "attach"
    INPUT_IS_LIST = True
    RETURN_TYPES = ("IMAGE", "PROMPT_METADATA", "STRING", "EXTRA_PNGINFO")
    RETURN_NAMES = ("images", "prompt_metadata", "metadata_json", "extra_pnginfo")
    OUTPUT_IS_LIST = (True, True, True, False)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",), "prompt_data": ("PROMPT_DATA",)}, "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO", "unique_id": "UNIQUE_ID"}}

    def attach(self, images, prompt_data, extra_pnginfo=None, prompt=None, unique_id="0"):
        return attach_metadata(images, prompt_data, extra_pnginfo, prompt)
