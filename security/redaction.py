"""递归脱敏，供历史、导出和图片元数据共同使用。"""

from __future__ import annotations

import copy
import re


SENSITIVE_KEYS = {"api_key", "api_key_dpapi", "authorization", "token", "access_token", "refresh_token", "password", "secret", "base_url", "local_path", "absolute_path"}
PATH_PATTERN = re.compile(r"^(?:[A-Za-z]:\\|\\\\|/Users/|/home/)")


def redact(value, *, in_generation_settings: bool = False):
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            normalized = str(key).casefold()
            if normalized in SENSITIVE_KEYS or normalized.endswith("_api_key") or normalized.endswith("_token"):
                continue
            if in_generation_settings and key not in {"target_model", "model_adapter_version", "content_level", "target_level", "level_ratios", "batch_size", "randomness", "pose_diversity", "output_format", "inline_lora", "seed_mode", "master_seed", "quality_check"}:
                continue
            if isinstance(child, str) and PATH_PATTERN.match(child):
                continue
            result[key] = redact(child, in_generation_settings=(key == "generation_settings"))
        return result
    if isinstance(value, list):
        return [redact(child, in_generation_settings=False) for child in value]
    if isinstance(value, str) and PATH_PATTERN.match(value):
        return "[redacted-local-path]"
    return copy.deepcopy(value)
