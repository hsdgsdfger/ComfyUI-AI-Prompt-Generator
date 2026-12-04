"""带修订号、默认合并和删除墓碑的 JSON 资源存储。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import uuid
import hashlib
import json
from typing import Any

from .json_io import atomic_write_json, read_json
from .paths import PLUGIN_ROOT, safe_resource_path


class RevisionConflictError(RuntimeError):
    """资源被其他客户端先行修改。"""


class JsonResourceRepository:
    def __init__(self, data_root: Path, resource_type: str, id_field: str):
        if resource_type not in {"characters", "presets"}:
            raise ValueError("不支持的资源类型")
        self.data_root = Path(data_root)
        self.resource_type = resource_type
        self.id_field = id_field
        self.directory = self.data_root / resource_type
        self.directory.mkdir(parents=True, exist_ok=True)
        self.bundle = PLUGIN_ROOT / "resources" / resource_type / "default.json"
        self.tombstone_path = self.directory / "_tombstones.json"
        self.initialize()

    def _tombstones(self) -> dict[str, Any]:
        return read_json(self.tombstone_path, {})

    def initialize(self) -> None:
        defaults = read_json(self.bundle, {self.resource_type: []}).get(self.resource_type, [])
        tombstones = self._tombstones()
        for resource in defaults:
            resource_id = resource[self.id_field]
            if resource_id in tombstones:
                continue
            path = safe_resource_path(self.directory, resource_id)
            if not path.exists():
                atomic_write_json(path, resource)

    def list(self) -> list[dict[str, Any]]:
        tombstones = self._tombstones()
        resources = []
        for path in self.directory.glob("*.json"):
            if path.name.startswith("_"):
                continue
            value = read_json(path)
            if value[self.id_field] not in tombstones:
                resources.append(value)
        return sorted(resources, key=lambda item: item[self.id_field])

    def get(self, resource_id: str) -> dict[str, Any] | None:
        if resource_id in self._tombstones():
            return None
        path = safe_resource_path(self.directory, resource_id)
        return read_json(path) if path.exists() else None

    def save(self, resource: dict[str, Any], expected_revision: int | None = None) -> dict[str, Any]:
        resource_id = resource.get(self.id_field, "")
        path = safe_resource_path(self.directory, resource_id)
        existing = self.get(resource_id)
        if expected_revision is not None and (existing is None or existing.get("revision") != expected_revision):
            raise RevisionConflictError("资源修订号不一致，请重新加载后合并修改")
        now = datetime.now(timezone.utc).isoformat()
        value = dict(resource)
        value["revision"] = 1 if existing is None else int(existing.get("revision", 1)) + 1
        value.setdefault("created_at", now)
        value["updated_at"] = now
        value.setdefault("version", "1.0.0")
        atomic_write_json(path, value)
        return value

    def copy(self, resource_id: str, new_id: str, new_name: str) -> dict[str, Any]:
        source = self.get(resource_id)
        if source is None:
            raise KeyError("要复制的资源不存在")
        if self.get(new_id) is not None:
            raise ValueError("新资源 ID 已存在")
        value = {**source, self.id_field: new_id, "name": new_name, "revision": 1}
        return self.save(value)

    def delete(self, resource_id: str, reason: str) -> dict[str, Any]:
        existing = self.get(resource_id)
        if existing is None:
            raise KeyError("资源不存在")
        tombstones = self._tombstones()
        tombstones[resource_id] = {"reason": reason, "deleted_at": datetime.now(timezone.utc).isoformat(), "resource": existing}
        atomic_write_json(self.tombstone_path, tombstones)
        safe_resource_path(self.directory, resource_id).unlink(missing_ok=True)
        return {"deleted": resource_id}

    def restore(self, resource_id: str) -> dict[str, Any]:
        tombstones = self._tombstones()
        if resource_id not in tombstones:
            raise KeyError("没有可恢复的资源")
        resource = tombstones.pop(resource_id)["resource"]
        atomic_write_json(self.tombstone_path, tombstones)
        return self.save(resource)

    def export_all(self) -> dict[str, Any]:
        return {"schema_version": "1.0.0", self.resource_type: self.list()}

    def import_preview(self, text: str, validator=None) -> dict[str, Any]:
        payload = json.loads(text)
        candidates = payload.get(self.resource_type, payload) if isinstance(payload, dict) else payload
        if not isinstance(candidates, list) or len(candidates) > 10000:
            raise ValueError("导入资源必须是数组且不超过 10000 条")
        preview = []
        for index, resource in enumerate(candidates):
            try:
                if not isinstance(resource, dict) or not resource.get(self.id_field):
                    raise ValueError("资源缺少稳定 ID")
                value = validator(dict(resource)) if validator else dict(resource)
                existing = self.get(value[self.id_field])
                preview.append({"index": index, "action": "conflict" if existing else "add", "resource_id": value[self.id_field], "resource": value})
            except Exception as error:
                preview.append({"index": index, "action": "invalid", "reason": str(error)})
        token = hashlib.sha256(json.dumps(preview, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        return {"preview_token": token, "requires_confirmation": True, "items": preview}

    def import_commit(self, preview: dict, validator=None, overwrite_ids: list[str] | None = None, confirmed: bool = False) -> dict[str, int]:
        expected = hashlib.sha256(json.dumps(preview.get("items"), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        if not confirmed or preview.get("preview_token") != expected or not preview.get("requires_confirmation"):
            raise ValueError("资源导入必须经过预览、令牌校验和显式确认")
        overwrite = set(overwrite_ids or [])
        stats = {"added": 0, "updated": 0, "skipped": 0, "invalid": 0}
        for entry in preview["items"]:
            if entry["action"] == "invalid":
                stats["invalid"] += 1
                continue
            if entry["action"] == "conflict" and entry["resource_id"] not in overwrite:
                stats["skipped"] += 1
                continue
            resource = validator(dict(entry["resource"])) if validator else dict(entry["resource"])
            existing = self.get(entry["resource_id"])
            self.save(resource, existing.get("revision") if existing else None)
            stats["updated" if existing else "added"] += 1
        return stats
