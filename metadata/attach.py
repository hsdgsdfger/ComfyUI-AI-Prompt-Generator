"""图片张量无损传递与逐条脱敏元数据对齐。"""

from __future__ import annotations

import copy
import json

from ..security.redaction import redact


def flatten_prompt_data(value) -> list[dict]:
    while isinstance(value, list) and len(value) == 1 and isinstance(value[0], list):
        value = value[0]
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return list(value)
    raise ValueError("prompt_data 必须为结构对象或结构对象列表")


def build_metadata(item: dict) -> dict:
    clean = redact(copy.deepcopy(item))
    return {
        "schema_version": "1.0.0",
        "batch_id": item["batch_id"],
        "item_id": item["item_id"],
        "item_index": int(item["item_index"]),
        "prompt_generator_data": clean,
        "workflow_reference": {"workflow_id": item.get("workflow_id", "unsaved"), "node_id": item.get("node_id", "0"), "instance_uuid": item.get("instance_uuid", "")},
    }


def attach_metadata(images, prompt_data, extra_pnginfo=None, prompt=None):
    image_values = images if isinstance(images, list) else [images]
    if not image_values or any(image is None for image in image_values):
        raise ValueError("images 不能为空")
    items = flatten_prompt_data(prompt_data)
    if not items:
        raise ValueError("prompt_data 不能为空")
    required = ("batch_id", "item_id", "item_index")
    for item in items:
        if any(field not in item for field in required):
            raise ValueError("prompt_data 缺少 batch_id、item_id 或 item_index")
    batch_ids = {item["batch_id"] for item in items}
    if len(batch_ids) != 1:
        raise ValueError("同一图片流只能关联一个 batch_id，禁止跨批次错配")
    item_ids = [item["item_id"] for item in items]
    indices = [int(item["item_index"]) for item in items]
    if len(set(item_ids)) != len(item_ids) or len(set(indices)) != len(indices):
        raise ValueError("prompt_data 存在重复 item_id 或 item_index")
    items = sorted(items, key=lambda item: int(item["item_index"]))
    indices = [int(item["item_index"]) for item in items]
    if indices != list(range(indices[0], indices[0] + len(indices))):
        raise ValueError("item_index 存在缺失，无法与图片顺序可靠对齐")
    if len(image_values) == 1:
        shape = getattr(image_values[0], "shape", None)
        if shape is None or len(shape) != 4:
            raise ValueError("单批次 IMAGE 必须为 [B,H,W,C] 张量")
        if int(shape[0]) != len(items):
            raise ValueError(f"图片批次 {shape[0]} 与 prompt_data 数量 {len(items)} 不一致")
        expanded = False
    else:
        for image in image_values:
            shape = getattr(image, "shape", None)
            if shape is None or len(shape) != 4 or int(shape[0]) != 1:
                raise ValueError("展开 list[IMAGE] 的每项必须为 [1,H,W,C]，避免一对多歧义")
        if len(image_values) != len(items):
            raise ValueError(f"展开图片数量 {len(image_values)} 与 prompt_data 数量 {len(items)} 不一致")
        expanded = True
    metadata = [build_metadata(item) for item in items]
    if isinstance(extra_pnginfo, list):
        if not extra_pnginfo:
            extra = {}
        else:
            extra = extra_pnginfo[0]
            if any(value is not extra for value in extra_pnginfo[1:]):
                raise ValueError("extra_pnginfo 存在多个不同对象，无法安全关联")
    else:
        extra = extra_pnginfo
    if extra is None:
        extra = {}
    if not isinstance(extra, dict):
        raise ValueError("extra_pnginfo 必须为字典")
    # 原地追加独立字段，保留原生 prompt/workflow；同张量批次原生 SaveImage 写入数组。
    extra["prompt_generator_data"] = copy.deepcopy(metadata)
    if expanded or len(metadata) == 1:
        metadata_output = metadata
        json_output = [json.dumps(value, ensure_ascii=False) for value in metadata]
    else:
        metadata_output = [metadata]
        json_output = [json.dumps(metadata, ensure_ascii=False)]
    return image_values, metadata_output, json_output, extra
