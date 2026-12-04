"""提示词历史、姿势长期记忆、搜索复用与导入导出。"""

from __future__ import annotations

import copy
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import uuid

from ..poses.signature import PoseSignature
from ..security.redaction import redact
from ..storage.json_io import atomic_write_json, atomic_write_text


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class HistoryRepository:
    def __init__(self, database):
        self.database = database

    def save(self, item: dict, connection=None) -> str:
        history_id = f"hist_{item['item_id']}"
        payload = json.dumps(redact(item), ensure_ascii=False)
        values = (history_id, item["item_id"], item["generation_id"], item["batch_id"], item.get("workflow_id", "unsaved"), item.get("node_id", "0"), item.get("instance_uuid", ""), item["item_index"], int(item.get("revision", 1)), item.get("state", "generated"), item.get("target_model", "Anima"), item.get("content_level", "L0"), item["seed"], payload, now())
        sql = """
        INSERT INTO prompt_history(history_id,item_id,generation_id,batch_id,workflow_id,node_id,instance_uuid,item_index,revision,state,target_model,content_level,seed,prompt_json,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(history_id) DO UPDATE SET generation_id=excluded.generation_id,batch_id=excluded.batch_id,workflow_id=excluded.workflow_id,node_id=excluded.node_id,instance_uuid=excluded.instance_uuid,item_index=excluded.item_index,revision=excluded.revision,state=excluded.state,target_model=excluded.target_model,content_level=excluded.content_level,seed=excluded.seed,prompt_json=excluded.prompt_json,updated_at=excluded.updated_at
        WHERE excluded.revision >= prompt_history.revision
        """
        if connection is not None:
            connection.execute(sql, values)
        else:
            self.database.execute(sql, values)
        return history_id

    def record_batch(self, items: list[dict]) -> int:
        with self.database.transaction() as connection:
            for item in items:
                self.save(item, connection)
        return len(items)

    @staticmethod
    def _item(row: dict) -> dict:
        item = json.loads(row["prompt_json"])
        item["history_id"] = row["history_id"]
        item["revision"] = row["revision"]
        item["state"] = row["state"]
        item["history_created_at"] = row["created_at"]
        item["history_updated_at"] = row["updated_at"]
        return item

    def get(self, history_id: str) -> dict:
        row = self.database.fetch_one("SELECT * FROM prompt_history WHERE history_id=?", (history_id,))
        if not row:
            raise KeyError("历史记录不存在")
        return self._item(row)

    def search(self, query: str = "", workflow_id: str | None = None, target_model: str | None = None, content_level: str | None = None, state: str | None = None, limit: int = 100, offset: int = 0) -> dict:
        conditions, parameters = [], []
        if query:
            conditions.append("prompt_json LIKE ? ESCAPE '\\'")
            escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            parameters.append(f"%{escaped}%")
        for field, value in (("workflow_id", workflow_id), ("target_model", target_model), ("content_level", content_level), ("state", state)):
            if value:
                conditions.append(f"{field}=?")
                parameters.append(value)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        total = self.database.fetch_one(f"SELECT COUNT(*) AS count FROM prompt_history{where}", parameters)["count"]
        rows = self.database.fetch_all(f"SELECT * FROM prompt_history{where} ORDER BY updated_at DESC LIMIT ? OFFSET ?", (*parameters, min(1000, max(1, limit)), max(0, offset)))
        return {"total": total, "items": [self._item(row) for row in rows], "limit": limit, "offset": offset}

    def update(self, history_id: str, item: dict, expected_revision: int) -> dict:
        with self.database.transaction() as connection:
            row = connection.execute("SELECT * FROM prompt_history WHERE history_id=?", (history_id,)).fetchone()
            if row is None:
                raise KeyError("历史记录不存在")
            current = self._item(dict(row))
            if current["revision"] != expected_revision:
                raise ValueError("历史记录修订冲突，请重新加载")
            if item.get("item_id") != current["item_id"]:
                raise ValueError("历史修改不允许替换 item_id")
            updated = copy.deepcopy(item)
            updated["revision"] = expected_revision + 1
            self.save(updated, connection)
        return self.get(history_id)

    def delete(self, history_id: str, confirmed: bool = False) -> None:
        if not confirmed:
            raise ValueError("删除历史需要 confirmed=true 二次确认")
        if self.database.execute("DELETE FROM prompt_history WHERE history_id=?", (history_id,)) != 1:
            raise KeyError("历史记录不存在")

    def reuse(self, history_id: str, workflow_id: str, node_id: str, instance_uuid: str) -> dict:
        source = self.get(history_id)
        item = copy.deepcopy(source)
        for key in ("history_id", "history_created_at", "history_updated_at"):
            item.pop(key, None)
        item.update({"item_id": f"item_{uuid.uuid4()}", "generation_id": f"gen_{uuid.uuid4()}", "batch_id": f"batch_{uuid.uuid4()}", "workflow_id": workflow_id, "node_id": node_id, "instance_uuid": instance_uuid, "revision": 1, "state": "generated", "reused_from_history_id": history_id})
        return item

    def export(self, items: list[dict], file_format: str = "json", path: Path | None = None) -> str:
        clean = redact(items)
        if file_format == "json":
            content = json.dumps({"schema_version": "1.0.0", "items": clean}, ensure_ascii=False, indent=2)
            if path:
                atomic_write_json(path, {"schema_version": "1.0.0", "items": clean})
        elif file_format == "csv":
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(("history_id", "item_id", "workflow_id", "target_model", "content_level", "seed", "positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh", "prompt_json"))
            for item in clean:
                writer.writerow([item.get(key, "") for key in ("history_id", "item_id", "workflow_id", "target_model", "content_level", "seed", "positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh")] + [json.dumps(item, ensure_ascii=False)])
            content = output.getvalue()
            if path:
                atomic_write_text(path, content)
        else:
            raise ValueError("历史导出仅支持 JSON 或 CSV")
        return content

    def import_preview(self, text: str) -> dict:
        payload = json.loads(text)
        candidates = payload.get("items", payload) if isinstance(payload, dict) else payload
        if not isinstance(candidates, list) or len(candidates) > 10000:
            raise ValueError("历史导入必须是数组且不超过 10000 条")
        preview = []
        for index, item in enumerate(candidates):
            if not isinstance(item, dict) or not item.get("item_id") or not item.get("positive_prompt_en"):
                preview.append({"index": index, "action": "invalid"})
                continue
            history_id = f"hist_{item['item_id']}"
            exists = self.database.fetch_one("SELECT history_id FROM prompt_history WHERE history_id=?", (history_id,))
            preview.append({"index": index, "action": "conflict" if exists else "add", "history_id": history_id, "item": redact(item)})
        token = hashlib.sha256(json.dumps(preview, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        return {"preview_token": token, "requires_confirmation": True, "items": preview}

    def import_commit(self, preview: dict, overwrite_ids: list[str] | None = None, confirmed: bool = False) -> dict:
        expected = hashlib.sha256(json.dumps(preview.get("items"), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        if not confirmed or preview.get("preview_token") != expected or not preview.get("requires_confirmation"):
            raise ValueError("历史导入必须经过预览、令牌校验和显式确认")
        overwrite = set(overwrite_ids or [])
        stats = {"added": 0, "updated": 0, "skipped": 0, "invalid": 0}
        with self.database.transaction() as connection:
            for entry in preview["items"]:
                if entry["action"] == "invalid":
                    stats["invalid"] += 1
                elif entry["action"] == "conflict" and entry["history_id"] not in overwrite:
                    stats["skipped"] += 1
                else:
                    self.save(entry["item"], connection)
                    stats["updated" if entry["action"] == "conflict" else "added"] += 1
        return stats


class PoseMemoryRepository:
    def __init__(self, database):
        self.database = database

    def recent(self, character_key: str, project_key: str, workflow_id: str, target_model: str, limit: int = 200) -> list[dict]:
        rows = self.database.fetch_all("SELECT signature,features_json FROM pose_memory WHERE character_key=? AND project_key=? AND workflow_id=? AND target_model=? ORDER BY created_at DESC LIMIT ?", (character_key, project_key, workflow_id, target_model, min(5000, max(1, limit))))
        return [{"signature": row["signature"], "features": json.loads(row["features_json"])} for row in rows]

    def record_batch(self, items: list[dict], project_key: str = "default") -> int:
        count = 0
        with self.database.transaction() as connection:
            for item in items:
                for character in item.get("characters", []):
                    signature = character.get("pose_signature", "")
                    if not signature:
                        continue
                    features = PoseSignature.from_signature(signature)
                    connection.execute("INSERT INTO pose_memory(memory_id,character_key,project_key,workflow_id,target_model,item_id,signature,features_json,created_at) VALUES (?,?,?,?,?,?,?,?,?)", (f"mem_{uuid.uuid4()}", character["character_id"], project_key, item.get("workflow_id", "unsaved"), item.get("target_model", "Anima"), item["item_id"], signature, json.dumps(features, ensure_ascii=False), now()))
                    count += 1
        return count

    def version(self) -> dict:
        row = self.database.fetch_one("SELECT COUNT(*) AS count,MAX(created_at) AS latest FROM pose_memory")
        return {"count": row["count"], "latest": row["latest"]}


class MemoryService:
    def __init__(self, database):
        self.history = HistoryRepository(database)
        self.poses = PoseMemoryRepository(database)

    def record_batch(self, items: list[dict], project_key: str = "default") -> dict:
        # 两个短事务，避免千级历史记录与姿势记录互相放大锁持有时间。
        return {"history_count": self.history.record_batch(items), "pose_memory_count": self.poses.record_batch(items, project_key)}
