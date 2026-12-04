"""无第三方依赖的版本化结构校验。"""

from __future__ import annotations

from typing import Any

from ..version import GENERATION_PLAN_SCHEMA_VERSION, PROMPT_DATA_SCHEMA_VERSION, PROMPT_METADATA_SCHEMA_VERSION


class SchemaValidationError(ValueError):
    """输入不符合稳定数据契约。"""


def require_object(value: Any, name: str) -> dict:
    if not isinstance(value, dict):
        raise SchemaValidationError(f"{name} 必须是对象")
    return value


def require_fields(value: dict, fields: tuple[str, ...], name: str) -> None:
    missing = [field for field in fields if field not in value]
    if missing:
        raise SchemaValidationError(f"{name} 缺少字段：{', '.join(missing)}")


def check_resource_limits(value: Any, max_depth: int = 16, max_items: int = 20000, max_string: int = 200000) -> None:
    counter = 0
    def visit(node: Any, depth: int) -> None:
        nonlocal counter
        if depth > max_depth:
            raise SchemaValidationError("JSON 嵌套深度超限")
        counter += 1
        if counter > max_items:
            raise SchemaValidationError("JSON 节点数量超限")
        if isinstance(node, str) and len(node) > max_string:
            raise SchemaValidationError("字符串长度超限")
        if isinstance(node, dict):
            for key, child in node.items():
                if not isinstance(key, str):
                    raise SchemaValidationError("JSON 对象键必须是字符串")
                visit(child, depth + 1)
        elif isinstance(node, list):
            for child in node:
                visit(child, depth + 1)
    visit(value, 0)


def validate_prompt_data(value: Any) -> dict:
    data = require_object(value, "prompt_data")
    require_fields(data, (
        "schema_version", "generation_id", "batch_id", "item_id", "item_index",
        "workflow_id", "node_id", "target_model", "characters", "positive_prompt_en",
        "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh", "seed",
    ), "prompt_data")
    if data["schema_version"] != PROMPT_DATA_SCHEMA_VERSION:
        raise SchemaValidationError(f"不支持的 prompt_data Schema：{data['schema_version']}")
    if not isinstance(data["characters"], list) or not data["characters"]:
        raise SchemaValidationError("characters 必须至少包含一个角色")
    if not isinstance(data["item_index"], int) or data["item_index"] < 0:
        raise SchemaValidationError("item_index 必须是非负整数")
    for field in ("generation_id", "batch_id", "item_id", "workflow_id", "node_id"):
        if not isinstance(data[field], str) or not data[field]:
            raise SchemaValidationError(f"{field} 必须是非空字符串")
    check_resource_limits(data)
    return data


def validate_generation_plan(value: Any) -> dict:
    plan = require_object(value, "generation_plan")
    require_fields(plan, ("schema_version", "generation_id", "batch_id", "planned_count", "items"), "generation_plan")
    if plan["schema_version"] != GENERATION_PLAN_SCHEMA_VERSION:
        raise SchemaValidationError(f"不支持的 generation_plan Schema：{plan['schema_version']}")
    if not isinstance(plan["items"], list) or len(plan["items"]) != plan["planned_count"]:
        raise SchemaValidationError("generation_plan 条目数量与 planned_count 不一致")
    check_resource_limits(plan)
    return plan


def validate_prompt_metadata(value: Any) -> dict:
    metadata = require_object(value, "prompt_metadata")
    require_fields(metadata, ("schema_version", "batch_id", "item_id", "item_index", "prompt_generator_data"), "prompt_metadata")
    if metadata["schema_version"] != PROMPT_METADATA_SCHEMA_VERSION:
        raise SchemaValidationError(f"不支持的 prompt_metadata Schema：{metadata['schema_version']}")
    validate_prompt_data(metadata["prompt_generator_data"])
    if metadata["item_id"] != metadata["prompt_generator_data"]["item_id"]:
        raise SchemaValidationError("元数据 item_id 与原始 prompt_data 不一致")
    check_resource_limits(metadata, max_string=20000)
    return metadata
