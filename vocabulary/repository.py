"""版本合并、墓碑保护、导入预览和离线加权选词。"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import random
import re
from typing import Any

from ..storage.database import Database
from ..storage.json_io import atomic_write_json, read_json
from ..storage.paths import PLUGIN_ROOT


def normalize_term(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def content_digest(entries: list[dict[str, Any]]) -> str:
    canonical = json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class VocabularyRepository:
    def __init__(self, data_root: Path, database: Database | None = None):
        self.data_root = Path(data_root)
        self.database = database
        self.user_path = self.data_root / "vocabularies" / "default.json"
        self.bundle_path = PLUGIN_ROOT / "resources" / "vocabularies" / "default.json"
        self._payload_cache: dict[str, Any] | None = None
        self._tombstone_cache: dict[str, str] | None = None
        self.initialize()

    def _tombstones(self) -> dict[str, str]:
        if self.database is None:
            return {}
        if self._tombstone_cache is None:
            self._tombstone_cache = {row["vocabulary_id"]: row["operation"] for row in self.database.fetch_all("SELECT vocabulary_id,operation FROM vocabulary_tombstones")}
        return self._tombstone_cache

    def initialize(self) -> None:
        bundle = read_json(self.bundle_path)
        if not self.user_path.exists():
            atomic_write_json(self.user_path, bundle)
            return
        current = read_json(self.user_path, {"entries": []})
        existing = {entry["vocabulary_id"]: entry for entry in current.get("entries", [])}
        tombstones = self._tombstones()
        merged = list(current.get("entries", []))
        changed = False
        for default_entry in bundle["entries"]:
            vocabulary_id = default_entry["vocabulary_id"]
            if vocabulary_id in tombstones:
                if vocabulary_id in existing:
                    merged = [entry for entry in merged if entry["vocabulary_id"] != vocabulary_id]
                    changed = True
                continue
            if vocabulary_id not in existing:
                merged.append(default_entry)
                existing[vocabulary_id] = default_entry
                changed = True
                continue
            user_entry = existing[vocabulary_id]
            if user_entry.get("source_type") == "builtin" and not user_entry.get("user_modified") and user_entry.get("version") != default_entry.get("version"):
                protected = {key: user_entry[key] for key in ("enabled", "blacklisted", "whitelisted", "relative_weight", "usage_count") if key in user_entry}
                updated = {**default_entry, **protected}
                merged[merged.index(user_entry)] = updated
                changed = True
        if changed:
            payload = {**current, "schema_version": "1.0.0", "vocabulary_version": bundle["vocabulary_version"], "entries": merged}
            payload["content_sha256"] = content_digest(merged)
            atomic_write_json(self.user_path, payload)

    def payload(self) -> dict[str, Any]:
        if self._payload_cache is None:
            self._payload_cache = read_json(self.user_path, {"entries": []})
        return self._payload_cache

    def entries(self, include_disabled: bool = True) -> list[dict[str, Any]]:
        tombstones = self._tombstones()
        return [entry for entry in self.payload()["entries"] if entry["vocabulary_id"] not in tombstones and (include_disabled or entry.get("enabled", True))]

    def manifest(self) -> dict[str, Any]:
        payload = self.payload()
        entries = payload.get("entries", [])
        return {"vocabulary_version": payload.get("vocabulary_version", "unknown"), "content_sha256": payload.get("content_sha256") or content_digest(entries), "entry_count": len(entries)}

    def get(self, vocabulary_id: str) -> dict[str, Any] | None:
        return next((entry for entry in self.entries() if entry["vocabulary_id"] == vocabulary_id), None)

    def upsert(self, entry: dict[str, Any], allow_ai_approved: bool = False) -> dict[str, Any]:
        required = ("vocabulary_id", "en", "category", "content_level", "source_type")
        if any(not entry.get(field) for field in required):
            raise ValueError("词条缺少必填字段")
        if entry["content_level"] not in {"L0", "L1", "L2", "L3"}:
            raise ValueError("词条内容等级无效")
        if entry.get("source_type") == "ai_candidate" and entry.get("review_status") != "approved" and not allow_ai_approved:
            entry["review_status"] = "pending"
        payload = self.payload()
        entries = payload["entries"]
        normalized = normalize_term(entry["en"])
        for other in entries:
            if other["vocabulary_id"] != entry["vocabulary_id"] and normalize_term(other["en"]) == normalized:
                raise ValueError(f"与现有词条 {other['vocabulary_id']} 重复")
        if entry["vocabulary_id"] in self._tombstones():
            raise ValueError("词条存在删除/禁用墓碑，必须显式恢复后才能新增")
        entry = {**entry, "updated_at": datetime.now(timezone.utc).isoformat(), "user_modified": True}
        for index, other in enumerate(entries):
            if other["vocabulary_id"] == entry["vocabulary_id"]:
                entries[index] = entry
                break
        else:
            entries.append(entry)
        payload["content_sha256"] = content_digest(entries)
        atomic_write_json(self.user_path, payload)
        return entry

    def set_enabled(self, vocabulary_id: str, enabled: bool) -> None:
        entry = self.get(vocabulary_id)
        if entry is None:
            raise KeyError("词条不存在或已删除")
        entry["enabled"] = enabled
        self.upsert(entry)
        if self.database is not None:
            if enabled:
                self.database.execute("DELETE FROM vocabulary_tombstones WHERE vocabulary_id=? AND operation='disabled'", (vocabulary_id,))
            else:
                self.database.execute("INSERT OR REPLACE INTO vocabulary_tombstones(vocabulary_id,operation,reason) VALUES (?,'disabled','用户显式禁用')", (vocabulary_id,))
            self._tombstone_cache = None

    def delete(self, vocabulary_id: str, reason: str = "用户显式删除") -> None:
        payload = self.payload()
        payload["entries"] = [entry for entry in payload["entries"] if entry["vocabulary_id"] != vocabulary_id]
        payload["content_sha256"] = content_digest(payload["entries"])
        atomic_write_json(self.user_path, payload)
        if self.database is not None:
            self.database.execute("INSERT OR REPLACE INTO vocabulary_tombstones(vocabulary_id,operation,reason) VALUES (?,'deleted',?)", (vocabulary_id, reason))
            self._tombstone_cache = None

    def restore(self, vocabulary_id: str) -> None:
        if self.database is not None:
            self.database.execute("DELETE FROM vocabulary_tombstones WHERE vocabulary_id=?", (vocabulary_id,))
        self._tombstone_cache = None
        self._payload_cache = None
        self.initialize()

    def select(self, rng: random.Random, category: str | None = None, subcategory: str | None = None, max_level: str = "L0", exclude_ids: set[str] | None = None, exact_level: str | None = None) -> dict[str, Any] | None:
        rank = {"L0": 0, "L1": 1, "L2": 2, "L3": 3}
        excluded = exclude_ids or set()
        candidates = [entry for entry in self.entries(include_disabled=False) if not entry.get("blacklisted") and entry.get("review_status") == "approved" and (category is None or entry["category"] == category) and (subcategory is None or entry["subcategory"] == subcategory) and rank[entry["content_level"]] <= rank[max_level] and (exact_level is None or entry["content_level"] == exact_level) and entry["vocabulary_id"] not in excluded and entry.get("relative_weight", 3) > 0]
        if not candidates:
            return None
        weights = [entry.get("relative_weight", 3) for entry in candidates]
        return rng.choices(candidates, weights=weights, k=1)[0]

    def import_preview(self, text: str, file_format: str) -> dict[str, Any]:
        if len(text.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValueError("导入内容超过 2 MiB 限制")
        candidates = []
        if file_format == "json":
            value = json.loads(text)
            candidates = value.get("entries", value) if isinstance(value, dict) else value
        elif file_format == "csv":
            candidates = list(csv.DictReader(io.StringIO(text)))
        elif file_format == "txt":
            for line in text.splitlines():
                if line.strip():
                    en, separator, zh = line.partition("|")
                    candidates.append({"en": en.strip(), "zh": zh.strip() if separator else "", "category": "imported", "content_level": "L0"})
        else:
            raise ValueError("仅支持 TXT、JSON、CSV")
        if not isinstance(candidates, list) or len(candidates) > 10000:
            raise ValueError("导入条目格式无效或超过 10000 条")
        existing = self.entries()
        by_id = {entry["vocabulary_id"]: entry for entry in existing}
        by_text = {normalize_term(entry["en"]): entry for entry in existing}
        preview = []
        for index, candidate in enumerate(candidates):
            if not isinstance(candidate, dict) or not str(candidate.get("en", "")).strip():
                preview.append({"index": index, "action": "invalid", "reason": "缺少英文词条"})
                continue
            entry = dict(candidate)
            entry["en"] = str(entry["en"]).strip()
            entry.setdefault("vocabulary_id", f"voc_imported_{normalize_term(entry['en']).replace(' ', '_')}")
            entry.setdefault("category", "imported")
            entry.setdefault("content_level", "L0")
            conflict = by_id.get(entry["vocabulary_id"]) or by_text.get(normalize_term(entry["en"]))
            preview.append({"index": index, "action": "conflict" if conflict else "add", "conflict_with": conflict["vocabulary_id"] if conflict else None, "entry": entry})
        digest = hashlib.sha256(json.dumps(preview, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        return {"preview_token": digest, "items": preview, "requires_confirmation": True}

    def import_commit(self, preview: dict[str, Any], overwrite_ids: list[str] | None = None) -> dict[str, int]:
        expected = hashlib.sha256(json.dumps(preview.get("items"), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        if preview.get("preview_token") != expected or not preview.get("requires_confirmation"):
            raise ValueError("导入预览令牌无效，必须重新预览并确认")
        overwrite = set(overwrite_ids or [])
        stats = {"added": 0, "updated": 0, "skipped": 0, "invalid": 0}
        for item in preview["items"]:
            action = item["action"]
            if action == "invalid":
                stats["invalid"] += 1
            elif action == "conflict" and item["conflict_with"] not in overwrite:
                stats["skipped"] += 1
            else:
                entry = {**item["entry"], "source_type": "import", "review_status": "approved", "version": "1.0.0", "relative_weight": 3, "enabled": True}
                self.upsert(entry)
                stats["updated" if action == "conflict" else "added"] += 1
        return stats
