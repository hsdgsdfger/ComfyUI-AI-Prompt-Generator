"""配置驱动的目标模型格式转换。"""

from __future__ import annotations

import copy
import json
from pathlib import Path
import re
from typing import Any

from ..storage.paths import PLUGIN_ROOT


class AdapterConflictError(ValueError):
    """锁定内容无法无损转换到目标模型。"""


WEIGHT_PATTERN = re.compile(r"\(([^()]+?):\s*(\d+(?:\.\d+)?)\)")


class ModelAdapter:
    def __init__(self, config: dict[str, Any]):
        self.config = copy.deepcopy(config)
        self.target_model = config["target_model"]
        self.version = config["config_version"]

    def _emphasis(self, text: str, weight: float) -> str:
        if weight >= 1.35:
            return f"strongly emphasized {text}"
        if weight > 1.05:
            return f"prominently featured {text}"
        if weight < 0.8:
            return f"subtly suggested {text}"
        return text

    def _format_positive_segment(self, segment: dict[str, Any]) -> str:
        text = str(segment["text"]).strip()
        locked = bool(segment.get("locked", False))
        weight = float(segment.get("weight", 1.0))
        if self.config["supports_parenthesized_weights"]:
            if abs(weight - 1.0) > 0.001:
                return f"({text}:{weight:.2f})"
            return text
        if locked and WEIGHT_PATTERN.search(text):
            raise AdapterConflictError(f"{self.target_model} 无法无损保留锁定权重语法：{text}")
        matches = list(WEIGHT_PATTERN.finditer(text))
        if matches:
            def replace(match: re.Match) -> str:
                return self._emphasis(match.group(1).strip(), float(match.group(2)))
            text = WEIGHT_PATTERN.sub(replace, text)
        return self._emphasis(text, weight)

    def _format_negative_segment(self, segment: dict[str, Any]) -> str:
        text = str(segment["text"]).strip()
        if not self.config["supports_parenthesized_weights"]:
            if segment.get("locked") and WEIGHT_PATTERN.search(text):
                raise AdapterConflictError(f"{self.target_model} 无法无损保留负面锁定权重语法：{text}")
            text = WEIGHT_PATTERN.sub(lambda match: self._emphasis(match.group(1).strip(), float(match.group(2))), text)
        elif abs(float(segment.get("weight", 1.0)) - 1.0) > 0.001:
            text = f"({text}:{float(segment['weight']):.2f})"
        if self.config["negative_mode"] == "avoidance" and not text.casefold().startswith("avoid "):
            return f"avoid {text}"
        return text

    def adapt(self, positive: list[dict[str, Any]], negative: list[dict[str, Any]]) -> dict[str, Any]:
        separator = self.config["tag_separator"]
        positive_en = separator.join(filter(None, (self._format_positive_segment(segment) for segment in positive)))
        negative_en = separator.join(filter(None, (self._format_negative_segment(segment) for segment in negative)))
        positive_zh = "，".join(str(segment.get("zh", segment["text"])).strip() for segment in positive if segment.get("text"))
        negative_zh = "，".join(str(segment.get("zh", segment["text"])).strip() for segment in negative if segment.get("text"))
        warnings = []
        if not self.config["supports_parenthesized_weights"] and WEIGHT_PATTERN.search(positive_en + negative_en):
            raise AdapterConflictError("适配后仍残留不支持的括号权重")
        return {
            "positive_prompt_en": positive_en,
            "positive_prompt_zh": positive_zh,
            "negative_prompt_en": negative_en,
            "negative_prompt_zh": negative_zh,
            "warnings": warnings,
            "max_characters": int(self.config["max_characters"]),
            "adapter_version": self.version,
        }


class AdapterRegistry:
    def __init__(self, data_root: Path):
        self.data_root = Path(data_root)
        self._adapters: dict[str, ModelAdapter] = {}
        self._load_all()

    def _load_all(self) -> None:
        bundled = PLUGIN_ROOT / "config" / "adapters"
        user = self.data_root / "config" / "adapters"
        user.mkdir(parents=True, exist_ok=True)
        for source in bundled.glob("*.json"):
            target = user / source.name
            if not target.exists():
                target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        for path in user.glob("*.json"):
            with path.open("r", encoding="utf-8") as handle:
                config = json.load(handle)
            if config.get("config_version") != "1.0.0":
                raise ValueError(f"不支持的 Adapter 配置版本：{path.name}")
            adapter = ModelAdapter(config)
            self._adapters[adapter.target_model] = adapter

    def get(self, target_model: str) -> ModelAdapter:
        if target_model not in self._adapters:
            raise ValueError(f"不支持的目标模型：{target_model}")
        return self._adapters[target_model]

    def list_configs(self) -> list[dict[str, Any]]:
        return [adapter.config for adapter in self._adapters.values()]

    def config_fingerprint(self, target_model: str) -> str:
        return json.dumps(self._adapters[target_model].config, ensure_ascii=False, sort_keys=True)
