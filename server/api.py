"""本机优先、版本协商、完整管理功能 aiohttp API。"""

from __future__ import annotations

import csv
import asyncio
import functools
import io
import json
from pathlib import Path
import threading
import time
from typing import Any

from aiohttp import web

from ..adapters.registry import AdapterRegistry
from ..ai.assistant import AIAssistantService
from ..ai.provider import ProviderConfigStore, test_provider_connection
from ..characters.services import CharacterService, PresetService
from ..core.basic_generator import BasicGenerator
from ..editing.service import EditingService
from ..history.memory import HistoryRepository, MemoryService
from ..monitoring.logging_service import LogService
from ..storage.data_manager import DataManager
from ..storage.json_io import atomic_write_json, read_json
from ..storage.resource_repository import RevisionConflictError
from ..validation.validator import PromptValidator
from ..version import API_VERSION, PLUGIN_VERSION, SUPPORTED_API_MAJOR
from ..vocabulary.catalog import CatalogRepository
from ..vocabulary.repository import VocabularyRepository
from .runtime import get_runtime

API_PREFIX = "/api/prompt_gen"
MAX_REQUEST_BYTES = 4 * 1024 * 1024
_RATE_LOCK = threading.Lock()
_RATE_REQUESTS: dict[str, list[float]] = {}


def _rate_allowed(request: web.Request) -> bool:
    now = time.monotonic()
    key = request.remote or "local"
    with _RATE_LOCK:
        recent = [stamp for stamp in _RATE_REQUESTS.get(key, []) if now - stamp < 60.0]
        if len(recent) >= 240:
            _RATE_REQUESTS[key] = recent
            return False
        recent.append(now)
        _RATE_REQUESTS[key] = recent
        if len(_RATE_REQUESTS) > 128:
            oldest = min(_RATE_REQUESTS, key=lambda item: _RATE_REQUESTS[item][-1] if _RATE_REQUESTS[item] else 0)
            _RATE_REQUESTS.pop(oldest, None)
        return True


def _validate_json_shape(value: Any, depth: int = 0) -> None:
    if depth > 24:
        raise ValueError("JSON 嵌套深度超过 24 层")
    if isinstance(value, str) and len(value) > 200000:
        raise ValueError("JSON 单个字符串超过 200000 字符限制")
    if isinstance(value, list):
        if len(value) > 10000:
            raise ValueError("JSON 数组超过 10000 项限制")
        for child in value:
            _validate_json_shape(child, depth + 1)
    elif isinstance(value, dict):
        if len(value) > 2000:
            raise ValueError("JSON 对象字段超过 2000 项限制")
        for key, child in value.items():
            if len(str(key)) > 256:
                raise ValueError("JSON 字段名过长")
            _validate_json_shape(child, depth + 1)


def _local_or_enabled(request: web.Request) -> bool:
    settings_path = get_runtime().data_root / "config" / "settings.json"
    try:
        allow_remote = bool(read_json(settings_path).get("allow_remote_api", False))
    except (OSError, ValueError, AttributeError):
        allow_remote = False
    return allow_remote or request.remote in {"127.0.0.1", "::1", None, "testclient"}


def _check_request(request: web.Request, body: bool = False) -> web.Response | None:
    if not body and not _rate_allowed(request):
        return web.json_response({"error": "请求频率超过本机 240 次/分钟限制，请稍后重试"}, status=429)
    if not _local_or_enabled(request):
        return web.json_response({"error": "远程 API 默认禁用，仅允许本机访问"}, status=403)
    requested_version = request.headers.get("X-Prompt-Gen-Version")
    try:
        if requested_version and int(requested_version.split(".", 1)[0]) != SUPPORTED_API_MAJOR:
            return web.json_response({"error": "前后端 API 主版本不兼容", "api_version": API_VERSION}, status=409)
    except (ValueError, TypeError):
        return web.json_response({"error": "API 版本头格式无效"}, status=400)
    if body:
        length = request.content_length or 0
        if length <= 0 or length > MAX_REQUEST_BYTES:
            return web.json_response({"error": "请求体为空或超过 4 MiB 限制"}, status=413)
    return None


async def read_json_body(request: web.Request) -> dict[str, Any]:
    rejection = _check_request(request, body=True)
    if rejection is not None:
        raise web.HTTPException(response=rejection)
    try:
        value = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise web.HTTPBadRequest(text="请求必须是 UTF-8 JSON 对象") from exc
    if not isinstance(value, dict):
        raise web.HTTPBadRequest(text="请求必须是 JSON 对象")
    _validate_json_shape(value)
    return value


def endpoint(handler):
    @functools.wraps(handler)
    async def wrapped(request: web.Request):
        rejection = _check_request(request)
        if rejection is not None:
            return rejection
        try:
            return await handler(request)
        except (RevisionConflictError,) as error:
            return web.json_response({"error": str(error), "type": "revision_conflict"}, status=409)
        except (KeyError, IndexError) as error:
            return web.json_response({"error": str(error), "type": "not_found"}, status=404)
        except (ValueError, TypeError, InterruptedError) as error:
            return web.json_response({"error": str(error), "type": "invalid_request"}, status=400)
        except web.HTTPException:
            raise
        except Exception as error:
            runtime = get_runtime()
            LogService(runtime.data_root).log("ERROR", "api_error", {"path": request.path}, {"error": str(error)[:500]})
            return web.json_response({"error": "服务器处理失败，详见本机状态日志", "type": "internal_error"}, status=500)
    return wrapped


@endpoint
async def version_handler(request: web.Request) -> web.Response:
    return web.json_response({"api_version": API_VERSION, "plugin_version": PLUGIN_VERSION, "service": "ComfyUI AI Prompt Generator"})


@endpoint
async def health_handler(request: web.Request) -> web.Response:
    runtime = get_runtime()
    return web.json_response({"healthy": runtime.database.health_check()["healthy"], "database": runtime.database.health_check(), "api_version": API_VERSION})


@endpoint
async def generate_handler(request: web.Request) -> web.Response:
    runtime = get_runtime()
    body = await read_json_body(request)
    settings = body.get("settings") or {}
    def operation():
        if body.get("record_history", True):
            settings["item_success_callback"] = HistoryRepository(runtime.database).save
        generated_items, generation_plan = BasicGenerator(runtime.data_root, runtime.database).generate(settings)
        if body.get("record_history", True):
            MemoryService(runtime.database).poses.record_batch(generated_items, str(settings.get("project_key", "default")))
        return generated_items, generation_plan
    items, plan = await asyncio.to_thread(operation)
    return web.json_response({"items": items, "generation_plan": plan})


@endpoint
async def validator_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    validator = PromptValidator(get_runtime().data_root)
    operation = body.get("operation", "validate")
    if operation == "restore_compression":
        item = validator.restore(body["prompt_data"])
        report = validator.analyze(item)
        correction = {"restorable": False, "diff": {}}
    elif operation == "repair":
        item, report, correction = validator.repair(body["prompt_data"], body.get("auto_correct", True), body.get("max_characters"))
    else:
        item, report, correction = body["prompt_data"], validator.analyze(body["prompt_data"]), {"restorable": False, "diff": {}}
    return web.json_response({"prompt_data": item, "validation": report, "correction": correction})


@endpoint
async def ai_assist_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    item = AIAssistantService(get_runtime().data_root).apply(body["prompt_data"], body["task"], body.get("instruction", ""), body.get("provider_id"), body.get("required_success", False))
    return web.json_response({"prompt_data": item, "operation": item["ai_operations"][-1]})


@endpoint
async def vocabulary_list_handler(request: web.Request) -> web.Response:
    repository = VocabularyRepository(get_runtime().data_root, get_runtime().database)
    query = request.query.get("query", "").casefold()
    category = request.query.get("category")
    enabled = request.query.get("enabled")
    entries = [entry for entry in repository.entries() if (not query or query in f"{entry['en']} {entry.get('zh', '')}".casefold()) and (not category or entry["category"] == category) and (enabled is None or entry.get("enabled", True) == (enabled == "true"))]
    limit, offset = min(1000, max(1, int(request.query.get("limit", 200)))), max(0, int(request.query.get("offset", 0)))
    return web.json_response({"total": len(entries), "items": entries[offset:offset + limit], "manifest": repository.manifest()})


@endpoint
async def vocabulary_save_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    repository = VocabularyRepository(get_runtime().data_root, get_runtime().database)
    return web.json_response({"item": repository.upsert(body["entry"])})


@endpoint
async def vocabulary_enabled_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    repository = VocabularyRepository(get_runtime().data_root, get_runtime().database)
    repository.set_enabled(body["vocabulary_id"], bool(body["enabled"]))
    return web.json_response({"enabled": bool(body["enabled"])})


@endpoint
async def vocabulary_delete_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    if not body.get("confirmed"):
        raise ValueError("删除词条需要 confirmed=true")
    VocabularyRepository(get_runtime().data_root, get_runtime().database).delete(body["vocabulary_id"], body.get("reason", "用户通过管理面板删除"))
    return web.json_response({"deleted": body["vocabulary_id"]})


@endpoint
async def vocabulary_restore_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    VocabularyRepository(get_runtime().data_root, get_runtime().database).restore(body["vocabulary_id"])
    return web.json_response({"restored": body["vocabulary_id"]})


@endpoint
async def vocabulary_export_handler(request: web.Request) -> web.Response:
    repository = VocabularyRepository(get_runtime().data_root, get_runtime().database)
    entries = repository.entries()
    file_format = request.query.get("format", "json")
    if file_format == "json":
        return web.json_response({"schema_version": "1.0.0", "entries": entries})
    if file_format == "txt":
        content = "\n".join(f"{entry['en']}|{entry.get('zh', '')}" for entry in entries)
    elif file_format == "csv":
        output = io.StringIO()
        fields = ("vocabulary_id", "en", "zh", "category", "subcategory", "content_level", "relative_weight", "enabled", "blacklisted", "whitelisted")
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(entries)
        content = output.getvalue()
    else:
        raise ValueError("词库导出仅支持 JSON、CSV、TXT")
    return web.Response(text=content, content_type="text/plain", charset="utf-8")


@endpoint
async def vocabulary_import_preview_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    preview = VocabularyRepository(get_runtime().data_root, get_runtime().database).import_preview(body["text"], body["format"])
    return web.json_response(preview)


@endpoint
async def vocabulary_import_commit_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    if not body.get("confirmed"):
        raise ValueError("词库导入需要 confirmed=true")
    result = VocabularyRepository(get_runtime().data_root, get_runtime().database).import_commit(body["preview"], body.get("overwrite_ids"))
    return web.json_response(result)


def _resource(resource_type: str):
    runtime = get_runtime()
    if resource_type == "characters":
        service = CharacterService(runtime.data_root)
    else:
        service = PresetService(runtime.data_root)
    return service


@endpoint
async def resource_list_handler(request: web.Request) -> web.Response:
    resource_type = request.path[len(API_PREFIX) + 1:].split("/", 1)[0]
    service = _resource(resource_type)
    return web.json_response({"items": service.repository.list()})


@endpoint
async def resource_save_handler(request: web.Request) -> web.Response:
    resource_type = request.path[len(API_PREFIX) + 1:].split("/", 1)[0]
    body = await read_json_body(request)
    service = _resource(resource_type)
    item = service.save(body["item"], body.get("expected_revision"))
    return web.json_response({"item": item})


@endpoint
async def resource_copy_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    item = _resource(request.path[len(API_PREFIX) + 1:].split("/", 1)[0]).repository.copy(body["resource_id"], body["new_id"], body["new_name"])
    return web.json_response({"item": item})


@endpoint
async def resource_delete_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    if not body.get("confirmed"):
        raise ValueError("删除资源需要 confirmed=true")
    result = _resource(request.path[len(API_PREFIX) + 1:].split("/", 1)[0]).repository.delete(body["resource_id"], body.get("reason", "用户通过管理面板删除"))
    return web.json_response(result)


@endpoint
async def resource_restore_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    item = _resource(request.path[len(API_PREFIX) + 1:].split("/", 1)[0]).repository.restore(body["resource_id"])
    return web.json_response({"item": item})


@endpoint
async def resource_export_handler(request: web.Request) -> web.Response:
    return web.json_response(_resource(request.path[len(API_PREFIX) + 1:].split("/", 1)[0]).repository.export_all())


@endpoint
async def resource_import_preview_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service = _resource(request.path[len(API_PREFIX) + 1:].split("/", 1)[0])
    return web.json_response(service.repository.import_preview(body["text"], service.validate))


@endpoint
async def resource_import_commit_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service = _resource(request.path[len(API_PREFIX) + 1:].split("/", 1)[0])
    return web.json_response(service.repository.import_commit(body["preview"], service.validate, body.get("overwrite_ids"), body.get("confirmed", False)))


def _editor(body: dict) -> tuple[EditingService, dict, str, int]:
    service = EditingService(get_runtime().data_root, get_runtime().database)
    context = body.get("context") or {}
    if any(not context.get(key) for key in ("workflow_id", "node_id", "generation_id")) or "instance_uuid" not in context:
        raise ValueError("编辑请求必须携带完整 workflow/node/instance/generation 隔离键")
    return service, context, body["item_id"], int(body.get("expected_revision", 0))


@endpoint
async def editor_create_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    item = EditingService(get_runtime().data_root, get_runtime().database).create(body["prompt_data"])
    return web.json_response({"prompt_data": item})


@endpoint
async def editor_load_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service, context, item_id, _ = _editor(body)
    return web.json_response({"prompt_data": service.load(context, item_id)})


@endpoint
async def editor_list_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service = EditingService(get_runtime().data_root, get_runtime().database)
    context = body.get("context") or {}
    return web.json_response({"items": service.list(context)})


@endpoint
async def editor_edit_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service, context, item_id, revision = _editor(body)
    item = service.edit(context, item_id, revision, body["prompt_data"])
    return web.json_response({"prompt_data": item})


@endpoint
async def editor_edit_text_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service, context, item_id, revision = _editor(body)
    item = service.edit_text(context, item_id, revision, body.get("positive_text"), body.get("negative_text"))
    return web.json_response({"prompt_data": item})


@endpoint
async def editor_lock_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service, context, item_id, revision = _editor(body)
    item = service.add_lock(context, item_id, revision, body["scope"], body.get("target_id", "item"))
    return web.json_response({"prompt_data": item})


@endpoint
async def editor_unlock_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service, context, item_id, revision = _editor(body)
    item = service.remove_lock(context, item_id, revision, body["lock_id"])
    return web.json_response({"prompt_data": item})


@endpoint
async def editor_regenerate_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service, context, item_id, revision = _editor(body)
    item = service.regenerate_category(context, item_id, revision, body["category"]) if body.get("mode") == "category" else service.regenerate_item(context, item_id, revision)
    return web.json_response({"prompt_data": item})


@endpoint
async def editor_archive_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    service, context, item_id, revision = _editor(body)
    return web.json_response({"prompt_data": service.archive(context, item_id, revision)})


@endpoint
async def history_search_handler(request: web.Request) -> web.Response:
    repository = HistoryRepository(get_runtime().database)
    result = repository.search(request.query.get("query", ""), request.query.get("workflow_id"), request.query.get("target_model"), request.query.get("content_level"), request.query.get("state"), int(request.query.get("limit", 100)), int(request.query.get("offset", 0)))
    return web.json_response(result)


@endpoint
async def history_update_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    item = HistoryRepository(get_runtime().database).update(body["history_id"], body["prompt_data"], int(body["expected_revision"]))
    return web.json_response({"prompt_data": item})


@endpoint
async def history_delete_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    HistoryRepository(get_runtime().database).delete(body["history_id"], body.get("confirmed", False))
    return web.json_response({"deleted": body["history_id"]})


@endpoint
async def history_reuse_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    item = HistoryRepository(get_runtime().database).reuse(body["history_id"], body["workflow_id"], body["node_id"], body.get("instance_uuid", ""))
    return web.json_response({"prompt_data": item})


@endpoint
async def history_export_handler(request: web.Request) -> web.Response:
    repository = HistoryRepository(get_runtime().database)
    items = repository.search(request.query.get("query", ""), limit=1000)["items"]
    file_format = request.query.get("format", "json")
    content = repository.export(items, file_format)
    return web.Response(text=content, content_type="application/json" if file_format == "json" else "text/csv", charset="utf-8")


@endpoint
async def history_import_preview_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    return web.json_response(HistoryRepository(get_runtime().database).import_preview(body["text"]))


@endpoint
async def history_import_commit_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    return web.json_response(HistoryRepository(get_runtime().database).import_commit(body["preview"], body.get("overwrite_ids"), body.get("confirmed", False)))


@endpoint
async def providers_get_handler(request: web.Request) -> web.Response:
    return web.json_response(ProviderConfigStore(get_runtime().data_root).public())


@endpoint
async def providers_save_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    result = ProviderConfigStore(get_runtime().data_root).save(body["provider_id"], body["config"], body.get("api_key"))
    return web.json_response({"provider": result})


@endpoint
async def providers_switch_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    return web.json_response(ProviderConfigStore(get_runtime().data_root).switch(body["provider_id"]))


@endpoint
async def providers_test_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    config = ProviderConfigStore(get_runtime().data_root).runtime(body["provider_id"])
    result = await asyncio.to_thread(test_provider_connection, config)
    return web.json_response(result)


@endpoint
async def adapters_handler(request: web.Request) -> web.Response:
    registry = AdapterRegistry(get_runtime().data_root)
    return web.json_response({"items": registry.list_configs()})


@endpoint
async def status_sessions_handler(request: web.Request) -> web.Response:
    return web.json_response({"items": get_runtime().list_sessions()})


@endpoint
async def status_cancel_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    runtime = get_runtime()
    if not runtime.cancel_session(body["workflow_id"], body["node_id"], body["generation_id"]):
        raise KeyError("运行会话不存在")
    return web.json_response({"cancelled": True})


@endpoint
async def logs_query_handler(request: web.Request) -> web.Response:
    service = LogService(get_runtime().data_root)
    result = service.query(request.query.get("level"), request.query.get("event", ""), request.query.get("query", ""), int(request.query.get("limit", 200)), int(request.query.get("offset", 0)))
    result["write_error"] = service.last_error
    return web.json_response(result)


@endpoint
async def logs_export_handler(request: web.Request) -> web.Response:
    file_format = request.query.get("format", "json")
    content = LogService(get_runtime().data_root).export(file_format)
    return web.Response(text=content, content_type="application/json" if file_format == "json" else "text/plain", charset="utf-8")


@endpoint
async def settings_get_handler(request: web.Request) -> web.Response:
    return web.json_response(read_json(get_runtime().data_root / "config" / "settings.json"))


@endpoint
async def settings_save_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    path = get_runtime().data_root / "config" / "settings.json"
    current = read_json(path)
    allowed = {"allow_remote_api", "randomness", "pose_diversity", "pose_similarity_threshold", "resource_warning_batch_size", "log_retention_days", "log_max_bytes"}
    for key, value in body.items():
        if key in allowed:
            current[key] = value
    if current.get("randomness") not in {"Low", "Medium", "High"} or current.get("pose_diversity") not in {"Low", "Medium", "High"}:
        raise ValueError("随机程度或姿势多样性设置无效")
    current["pose_similarity_threshold"] = float(current.get("pose_similarity_threshold", 0.75))
    if not 0.0 <= current["pose_similarity_threshold"] <= 1.0:
        raise ValueError("姿势相似度阈值必须位于 0～1")
    current["resource_warning_batch_size"] = min(2000, max(1, int(current.get("resource_warning_batch_size", 100))))
    current["log_retention_days"] = min(3650, max(1, int(current.get("log_retention_days", 30))))
    current["log_max_bytes"] = min(64 * 1024 * 1024, max(65536, int(current.get("log_max_bytes", 10485760))))
    current["allow_remote_api"] = bool(current.get("allow_remote_api", False))
    atomic_write_json(path, current)
    return web.json_response(current)


def _backup_path(body: dict) -> Path:
    runtime = get_runtime()
    path = Path(body["path"]).resolve()
    backups = (runtime.data_root / "backups").resolve()
    if path.parent != backups or path.suffix != ".zip":
        raise ValueError("备份路径必须位于用户数据 backups 目录")
    return path


@endpoint
async def data_health_handler(request: web.Request) -> web.Response:
    return web.json_response(get_runtime().database.health_check())


@endpoint
async def data_backups_handler(request: web.Request) -> web.Response:
    return web.json_response({"items": DataManager(get_runtime().data_root, get_runtime().database).list_backups()})


@endpoint
async def data_backup_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    result = DataManager(get_runtime().data_root, get_runtime().database).backup(body.get("include_cache", False))
    return web.json_response(result)


@endpoint
async def data_verify_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    return web.json_response(DataManager(get_runtime().data_root, get_runtime().database).verify(_backup_path(body)))


@endpoint
async def data_restore_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    result = DataManager(get_runtime().data_root, get_runtime().database).restore(_backup_path(body), body.get("confirmed", False))
    return web.json_response(result)


@endpoint
async def data_repair_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    return web.json_response(DataManager(get_runtime().data_root, get_runtime().database).repair(body.get("confirmed", False)))


@endpoint
async def catalog_meta_handler(request: web.Request) -> web.Response:
    return web.json_response(await asyncio.to_thread(CatalogRepository().meta))


@endpoint
async def catalog_query_handler(request: web.Request) -> web.Response:
    category = request.query.get("category", "")
    query = request.query.get("query", "")
    limit = int(request.query.get("limit", 60))
    offset = int(request.query.get("offset", 0))
    result = await asyncio.to_thread(CatalogRepository().query, category, query, limit, offset)
    return web.json_response(result)


@endpoint
async def catalog_random_handler(request: web.Request) -> web.Response:
    category = request.query.get("category", "")
    query = request.query.get("query", "")
    item = await asyncio.to_thread(CatalogRepository().random_item, category, query)
    if item is None:
        raise KeyError("当前筛选条件下没有可抽取的素材")
    return web.json_response({"item": item})


@endpoint
async def catalog_import_character_handler(request: web.Request) -> web.Response:
    body = await read_json_body(request)
    item_id = body.get("item_id", "")
    if not item_id:
        raise ValueError("缺少 item_id")
    template = await asyncio.to_thread(CatalogRepository().build_character_template, item_id)
    service = CharacterService(get_runtime().data_root)
    existing = service.repository.get(template["character_id"])
    saved = service.save(template, expected_revision=existing.get("revision") if existing else None)
    return web.json_response({"item": saved})


def add_routes(router) -> None:
    def bind(method: str, path: str, handler) -> None:
        if hasattr(router, "add_route"):
            router.add_route(method, API_PREFIX + path, handler)
        else:
            router.route(method, API_PREFIX + path)(handler)

    routes = {
        ("GET", "/version"): version_handler, ("GET", "/health"): health_handler,
        ("POST", "/generate"): generate_handler, ("POST", "/validator"): validator_handler, ("POST", "/ai/assist"): ai_assist_handler,
        ("GET", "/vocabulary"): vocabulary_list_handler, ("POST", "/vocabulary"): vocabulary_save_handler,
        ("POST", "/vocabulary/enabled"): vocabulary_enabled_handler, ("POST", "/vocabulary/delete"): vocabulary_delete_handler,
        ("POST", "/vocabulary/restore"): vocabulary_restore_handler, ("GET", "/vocabulary/export"): vocabulary_export_handler,
        ("POST", "/vocabulary/import_preview"): vocabulary_import_preview_handler, ("POST", "/vocabulary/import_commit"): vocabulary_import_commit_handler,
        ("POST", "/editor/list"): editor_list_handler, ("POST", "/editor/create"): editor_create_handler,
        ("POST", "/editor/load"): editor_load_handler, ("POST", "/editor/edit"): editor_edit_handler,
        ("POST", "/editor/edit_text"): editor_edit_text_handler, ("POST", "/editor/lock"): editor_lock_handler,
        ("POST", "/editor/unlock"): editor_unlock_handler, ("POST", "/editor/regenerate"): editor_regenerate_handler,
        ("POST", "/editor/archive"): editor_archive_handler,
        ("GET", "/history"): history_search_handler, ("POST", "/history/update"): history_update_handler,
        ("POST", "/history/delete"): history_delete_handler, ("POST", "/history/reuse"): history_reuse_handler,
        ("GET", "/history/export"): history_export_handler, ("POST", "/history/import_preview"): history_import_preview_handler,
        ("POST", "/history/import_commit"): history_import_commit_handler,
        ("GET", "/providers"): providers_get_handler, ("POST", "/providers"): providers_save_handler,
        ("POST", "/providers/switch"): providers_switch_handler, ("POST", "/providers/test"): providers_test_handler,
        ("GET", "/adapters"): adapters_handler, ("GET", "/status/sessions"): status_sessions_handler,
        ("POST", "/status/cancel"): status_cancel_handler, ("GET", "/logs"): logs_query_handler,
        ("GET", "/logs/export"): logs_export_handler, ("GET", "/settings"): settings_get_handler,
        ("POST", "/settings"): settings_save_handler, ("GET", "/data/health"): data_health_handler,
        ("GET", "/data/backups"): data_backups_handler, ("POST", "/data/backup"): data_backup_handler,
        ("POST", "/data/verify"): data_verify_handler, ("POST", "/data/restore"): data_restore_handler,
        ("POST", "/data/repair"): data_repair_handler,
        ("GET", "/catalog/meta"): catalog_meta_handler, ("GET", "/catalog"): catalog_query_handler,
        ("GET", "/catalog/random"): catalog_random_handler, ("POST", "/catalog/import_character"): catalog_import_character_handler,
    }
    for (method, path), handler in routes.items():
        bind(method, path, handler)
    for resource_type in ("characters", "presets"):
        bind("GET", f"/{resource_type}", resource_list_handler)
        bind("POST", f"/{resource_type}", resource_save_handler)
        bind("POST", f"/{resource_type}/copy", resource_copy_handler)
        bind("POST", f"/{resource_type}/delete", resource_delete_handler)
        bind("POST", f"/{resource_type}/restore", resource_restore_handler)
        bind("GET", f"/{resource_type}/export", resource_export_handler)
        bind("POST", f"/{resource_type}/import_preview", resource_import_preview_handler)
        bind("POST", f"/{resource_type}/import_commit", resource_import_commit_handler)


def register_routes() -> bool:
    try:
        from server import PromptServer  # type: ignore
        add_routes(PromptServer.instance.routes)
        return True
    except (ImportError, AttributeError, RuntimeError):
        return False
