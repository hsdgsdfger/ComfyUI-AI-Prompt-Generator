"""显式连线覆盖主节点 Widget 的统一配置契约。"""

from __future__ import annotations

import copy
from typing import Any


def merge_override(base: dict[str, Any] | None, addition: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base or {"schema_version": "1.0.0", "overrides": {}})
    if addition.get("schema_version") != "1.0.0":
        raise ValueError("OVERRIDE_CONFIG 版本不兼容")
    result.setdefault("overrides", {}).update(copy.deepcopy(addition.get("overrides", {})))
    result["connected"] = True
    return result


def settings_from_override(settings: dict[str, Any], override: dict[str, Any] | list | None) -> dict[str, Any]:
    if isinstance(override, list):
        override = override[0] if override else None
    if not override:
        return settings
    if override.get("schema_version") != "1.0.0":
        raise ValueError("OVERRIDE_CONFIG 版本不兼容")
    return {**settings, **copy.deepcopy(override.get("overrides", {}))}
