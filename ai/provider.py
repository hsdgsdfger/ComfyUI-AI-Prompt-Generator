"""OpenAI-compatible Provider、容错 JSON 解析与脱敏错误。"""

from __future__ import annotations

import json
from pathlib import Path
import re
import socket
import time
from typing import Callable
import urllib.error
import urllib.request

from ..security.secrets import environment_secret, protect_secret, unprotect_secret
from ..storage.json_io import atomic_write_json, read_json


TASK_SCHEMAS = {
    "expand": {"required": ["segments"], "optional": ["warnings"]},
    "polish": {"required": ["segments"], "optional": ["warnings"]},
    "translate": {"required": ["segments"], "optional": ["warnings"]},
    "structure": {"required": ["segments"], "optional": ["exclusions", "warnings"]},
    "semantic_check": {"required": [], "optional": ["issues", "summary", "warnings"]},
}


def parse_json_content(content: str, task: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        first_newline = text.find("\n")
        text = text[first_newline + 1:] if first_newline >= 0 else text
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3].strip()
    candidates = [text]
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character in "{[":
            try:
                value, _ = decoder.raw_decode(text[index:])
                candidates.append(json.dumps(value, ensure_ascii=False))
                break
            except json.JSONDecodeError:
                continue
    last_error = None
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError as error:
            last_error = error
            continue
        if not isinstance(value, dict):
            raise ValueError("AI JSON 顶层必须是对象")
        schema = TASK_SCHEMAS[task]
        if any(field not in value for field in schema["required"]):
            raise ValueError("AI 返回缺少任务必需字段")
        value.setdefault("warnings", [])
        if task == "semantic_check":
            value.setdefault("issues", [])
            value.setdefault("summary", "")
        if task == "structure":
            value.setdefault("exclusions", [])
        if task in {"expand", "polish", "translate", "structure"} and not isinstance(value["segments"], list):
            raise ValueError("AI segments 必须为数组")
        return value
    raise ValueError(f"AI 返回不是可解析 JSON：{last_error}")


class ProviderConfigStore:
    def __init__(self, data_root: Path):
        self.path = Path(data_root) / "config" / "providers.json"
        if not self.path.exists():
            atomic_write_json(self.path, {"schema_version": "1.0.0", "active_provider_id": "default", "providers": {}})

    def payload(self) -> dict:
        return read_json(self.path)

    def public(self) -> dict:
        payload = self.payload()
        result = {"schema_version": payload["schema_version"], "active_provider_id": payload.get("active_provider_id", "default"), "providers": {}}
        for provider_id, config in payload["providers"].items():
            result["providers"][provider_id] = {key: value for key, value in config.items() if key not in {"api_key", "api_key_dpapi", "token"}}
            result["providers"][provider_id]["api_key_configured"] = bool(config.get("api_key_dpapi") or environment_secret(provider_id))
        return result

    def save(self, provider_id: str, config: dict, api_key: str | None = None) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", provider_id) or not str(config.get("base_url", "")).startswith(("http://", "https://")):
            raise ValueError("Provider ID 仅限 64 位以内字母数字/._-，Base URL 必须为 HTTP(S)")
        payload = self.payload()
        previous = payload["providers"].get(provider_id, {})
        clean = {
            "enabled": bool(config.get("enabled", False)), "name": str(config.get("name", provider_id))[:80], "base_url": str(config["base_url"]),
            "model": str(config.get("model", "")), "timeout_seconds": min(120.0, max(0.1, float(config.get("timeout_seconds", 30)))),
            "max_tokens": min(32768, max(1, int(config.get("max_tokens", 2048)))),
            "retries": min(3, max(0, int(config.get("retries", 1)))),
        }
        if api_key:
            if len(api_key) > 4096:
                raise ValueError("API Key 长度超过 4096 字符限制")
            clean["api_key_dpapi"] = protect_secret(api_key)
        elif previous.get("api_key_dpapi"):
            clean["api_key_dpapi"] = previous["api_key_dpapi"]
        payload["providers"][provider_id] = clean
        atomic_write_json(self.path, payload)
        return self.public()["providers"][provider_id]

    def switch(self, provider_id: str) -> dict:
        payload = self.payload()
        if provider_id not in payload["providers"]:
            raise KeyError("AI Provider 档案不存在")
        payload["active_provider_id"] = provider_id
        atomic_write_json(self.path, payload)
        return self.public()

    def active_provider_id(self) -> str:
        return self.payload().get("active_provider_id", "default")

    def runtime(self, provider_id: str) -> dict:
        config = self.payload()["providers"].get(provider_id)
        if not config:
            raise KeyError("AI Provider 不存在")
        result = dict(config)
        result["api_key"] = environment_secret(provider_id) or unprotect_secret(config.get("api_key_dpapi", ""))
        return result


class OpenAICompatibleProvider:
    def __init__(self, config: dict, transport=None):
        self.config = config
        self.transport = transport

    def _http(self, request: urllib.request.Request, timeout: float) -> dict:
        if self.transport:
            return self.transport(request, timeout)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"AI HTTP 状态 {response.status}")
            raw = response.read(4 * 1024 * 1024 + 1)
            if len(raw) > 4 * 1024 * 1024:
                raise ValueError("AI 响应超过 4 MiB 限制")
            return json.loads(raw.decode("utf-8"))

    def complete(self, task: str, payload: dict, cancel_check: Callable[[], bool] | None = None) -> dict:
        if task not in TASK_SCHEMAS:
            raise ValueError("未知 AI 任务")
        if not self.config.get("enabled"):
            raise RuntimeError("AI Provider 未启用")
        base = self.config["base_url"].rstrip("/")
        url = base if base.endswith("/chat/completions") else base + "/chat/completions"
        system = (
            "你是提示词结构处理服务。只返回一个 JSON 对象，不要 Markdown。"
            "segments 数组每项包含 id,text,zh,category,slot,weight；不得新增或修改锁定 ID 的内容。"
            f"任务类型：{task}。非关键缺省 warnings 可为空数组。"
        )
        body = {"model": self.config["model"], "messages": [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}], "temperature": 0.2, "max_tokens": self.config["max_tokens"], "response_format": {"type": "json_object"}}
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        attempts = int(self.config.get("retries", 1)) + 1
        last_error = None
        for attempt in range(attempts):
            if cancel_check and cancel_check():
                raise InterruptedError("AI 请求已取消")
            request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "Accept": "application/json"}, method="POST")
            if self.config.get("api_key"):
                request.add_header("Authorization", f"Bearer {self.config['api_key']}")
            try:
                response = self._http(request, float(self.config.get("timeout_seconds", 30)))
                content = response["choices"][0]["message"]["content"]
                return parse_json_content(content, task)
            except urllib.error.HTTPError as error:
                last_error = RuntimeError(f"AI HTTP {error.code}")
                if 400 <= error.code < 500:
                    break
            except (urllib.error.URLError, socket.timeout, TimeoutError) as error:
                last_error = RuntimeError("AI 网络超时或连接失败")
            except (KeyError, IndexError, TypeError, ValueError, RuntimeError) as error:
                last_error = RuntimeError("AI 响应结构校验失败")
            if attempt + 1 < attempts:
                time.sleep(min(0.5, 0.1 * (2 ** attempt)))
        raise RuntimeError(f"AI 请求失败（已尝试 {attempt + 1} 次）：{last_error}")


def test_provider_connection(config: dict) -> dict:
    """仅在用户显式点击测试时访问真实 /models 端点。"""
    started = time.perf_counter()
    base = str(config.get("base_url", "")).rstrip("/")
    url = base if base.endswith("/models") else base + "/models"
    request = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
    if config.get("api_key"):
        request.add_header("Authorization", f"Bearer {config['api_key']}")
    try:
        provider = OpenAICompatibleProvider(config)
        payload = provider._http(request, min(30.0, max(0.1, float(config.get("timeout_seconds", 30)))))
        model_ids = [item.get("id") for item in payload.get("data", []) if isinstance(item, dict) and item.get("id")] if isinstance(payload, dict) else []
        return {"success": True, "status": "success", "elapsed_ms": round((time.perf_counter() - started) * 1000, 2), "model_count": len(model_ids), "configured_model_visible": not config.get("model") or config.get("model") in model_ids}
    except urllib.error.HTTPError as error:
        return {"success": False, "status": "authentication_error" if error.code in {401, 403} else "http_error", "http_status": error.code, "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}
    except (socket.timeout, TimeoutError):
        return {"success": False, "status": "timeout", "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}
    except (urllib.error.URLError, OSError):
        return {"success": False, "status": "connection_error", "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}
    except (ValueError, TypeError, RuntimeError):
        return {"success": False, "status": "invalid_response", "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}
