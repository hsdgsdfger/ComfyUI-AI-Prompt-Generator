"""隔离运行状态与不阻断主流程的 UTF-8 日志。"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time

from ..security.redaction import redact
from ..storage.json_io import read_json


class LogService:
    def __init__(self, data_root: Path):
        self.directory = Path(data_root) / "logs"
        self.directory.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.last_error = None
        settings = read_json(Path(data_root) / "config" / "settings.json")
        self.max_bytes = min(64 * 1024 * 1024, max(65536, int(settings.get("log_max_bytes", 10485760))))
        self.retention_days = min(3650, max(1, int(settings.get("log_retention_days", 30))))
        self.cleanup()

    def cleanup(self) -> int:
        cutoff = time.time() - self.retention_days * 86400
        removed = 0
        for path in self.directory.glob("*.jsonl"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError:
                continue
        return removed

    def log(self, level: str, event: str, context: dict | None = None, details: dict | None = None) -> bool:
        level = level.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("日志级别无效")
        record = {"timestamp": datetime.now(timezone.utc).isoformat(), "level": level, "module": str((details or {}).get("module", "prompt_generator")), "event": event, "context": redact(context or {}), "details": redact(details or {})}
        if isinstance(details, dict) and details.get("error_type"):
            record["error_type"] = str(details["error_type"])[:120]
        try:
            with self._lock:
                path = self.directory / f"{datetime.now(timezone.utc).date().isoformat()}.jsonl"
                if path.exists() and path.stat().st_size > self.max_bytes:
                    path = self.directory / f"{datetime.now(timezone.utc).date().isoformat()}.{time.time_ns()}.jsonl"
                line = json.dumps(record, ensure_ascii=False) + "\n"
                for attempt in range(4):
                    try:
                        with path.open("a", encoding="utf-8", newline="\n") as handle:
                            handle.write(line)
                        break
                    except PermissionError:
                        if attempt == 3:
                            raise
                        time.sleep(0.03 * (2 ** attempt))
            return True
        except Exception as error:
            self.last_error = str(error)
            return False

    def query(self, level: str | None = None, event: str = "", text: str = "", limit: int = 200, offset: int = 0) -> dict:
        records = []
        for path in sorted(self.directory.glob("*.jsonl"), reverse=True):
            try:
                with path.open("r", encoding="utf-8") as handle:
                    for line in handle:
                        try:
                            record = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        haystack = json.dumps(record, ensure_ascii=False)
                        if level and record.get("level") != level.upper():
                            continue
                        if event and event not in record.get("event", ""):
                            continue
                        if text and text.casefold() not in haystack.casefold():
                            continue
                        records.append(record)
            except OSError:
                continue
        records.sort(key=lambda record: record["timestamp"], reverse=True)
        return {"total": len(records), "items": records[max(0, offset): max(0, offset) + min(1000, max(1, limit))]}

    def export(self, file_format: str = "json") -> str:
        records = self.query(limit=1000)["items"]
        if file_format == "json":
            return json.dumps({"schema_version": "1.0.0", "items": records}, ensure_ascii=False, indent=2)
        if file_format == "txt":
            return "\n".join(f"{record['timestamp']} [{record['level']}] {record['event']} {json.dumps(record['details'], ensure_ascii=False)}" for record in records)
        raise ValueError("日志导出仅支持 TXT 或 JSON")
