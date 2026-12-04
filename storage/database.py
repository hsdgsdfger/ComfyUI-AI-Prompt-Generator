"""短事务、忙等待、显式迁移的 SQLite 存储。"""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import sqlite3
import threading
import time
from typing import Any, Iterable

from ..version import DATABASE_SCHEMA_VERSION


MIGRATIONS = {
    1: """
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY,
        applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS data_meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS prompt_history (
        history_id TEXT PRIMARY KEY,
        item_id TEXT NOT NULL,
        generation_id TEXT NOT NULL,
        batch_id TEXT NOT NULL,
        workflow_id TEXT NOT NULL,
        node_id TEXT NOT NULL,
        instance_uuid TEXT NOT NULL,
        item_index INTEGER NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1,
        state TEXT NOT NULL,
        target_model TEXT NOT NULL,
        content_level TEXT NOT NULL,
        seed INTEGER NOT NULL,
        prompt_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_history_context
        ON prompt_history(workflow_id, node_id, generation_id, item_index);
    CREATE INDEX IF NOT EXISTS idx_history_item ON prompt_history(item_id, revision);
    CREATE TABLE IF NOT EXISTS pose_memory (
        memory_id TEXT PRIMARY KEY,
        character_key TEXT NOT NULL,
        project_key TEXT NOT NULL,
        workflow_id TEXT NOT NULL,
        target_model TEXT NOT NULL,
        item_id TEXT NOT NULL,
        signature TEXT NOT NULL,
        features_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_pose_isolation
        ON pose_memory(character_key, project_key, workflow_id, target_model, created_at);
    CREATE TABLE IF NOT EXISTS drafts (
        workflow_id TEXT NOT NULL,
        node_id TEXT NOT NULL,
        instance_uuid TEXT NOT NULL,
        generation_id TEXT NOT NULL,
        item_id TEXT NOT NULL,
        revision INTEGER NOT NULL,
        state TEXT NOT NULL,
        draft_json TEXT NOT NULL,
        locks_json TEXT NOT NULL,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(workflow_id, node_id, instance_uuid, item_id)
    );
    CREATE TABLE IF NOT EXISTS item_transitions (
        transition_id TEXT PRIMARY KEY,
        item_id TEXT NOT NULL,
        generation_id TEXT NOT NULL,
        from_state TEXT,
        to_state TEXT NOT NULL,
        actor_type TEXT NOT NULL,
        reason TEXT NOT NULL,
        revision INTEGER NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS vocabulary_tombstones (
        vocabulary_id TEXT PRIMARY KEY,
        operation TEXT NOT NULL,
        reason TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
}


class Database:
    def __init__(self, path: str | Path, busy_timeout_ms: int = 5000):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.busy_timeout_ms = busy_timeout_ms
        self._write_lock = threading.RLock()
        self.migrate()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=self.busy_timeout_ms / 1000, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms}")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=NORMAL")
        return connection

    @contextmanager
    def transaction(self, immediate: bool = True):
        with self._write_lock:
            connection = self.connect()
            try:
                connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()

    def migrate(self) -> None:
        with self._write_lock:
            connection = self.connect()
            try:
                connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
                rows = connection.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
                applied = {int(row[0]) for row in rows}
                current = max(applied, default=0)
                if current > DATABASE_SCHEMA_VERSION:
                    raise RuntimeError(f"数据库版本 {current} 高于插件支持的 {DATABASE_SCHEMA_VERSION}")
                pending = [version for version in sorted(MIGRATIONS) if version not in applied]
                if current and pending:
                    self._backup_before_migration(connection)
                connection.execute("BEGIN IMMEDIATE")
                for version in pending:
                    connection.executescript(MIGRATIONS[version])
                    connection.execute("INSERT OR REPLACE INTO schema_migrations(version) VALUES (?)", (version,))
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()

    def _backup_before_migration(self, connection: sqlite3.Connection) -> Path:
        backup_path = self.path.with_suffix(f".pre_migration_{int(time.time())}.bak")
        destination = sqlite3.connect(backup_path)
        try:
            connection.backup(destination)
        finally:
            destination.close()
        return backup_path

    def fetch_all(self, sql: str, parameters: Iterable[Any] = ()) -> list[dict[str, Any]]:
        connection = self.connect()
        try:
            return [dict(row) for row in connection.execute(sql, tuple(parameters)).fetchall()]
        finally:
            connection.close()

    def fetch_one(self, sql: str, parameters: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, parameters)
        return rows[0] if rows else None

    def execute(self, sql: str, parameters: Iterable[Any] = ()) -> int:
        with self.transaction() as connection:
            cursor = connection.execute(sql, tuple(parameters))
            return cursor.rowcount

    def health_check(self) -> dict[str, Any]:
        connection = self.connect()
        try:
            result = connection.execute("PRAGMA quick_check").fetchone()[0]
            return {"healthy": result == "ok", "result": result, "journal_mode": connection.execute("PRAGMA journal_mode").fetchone()[0]}
        finally:
            connection.close()

    def set_meta(self, key: str, value: Any) -> None:
        self.execute("INSERT OR REPLACE INTO data_meta(key,value) VALUES (?,?)", (key, json.dumps(value, ensure_ascii=False)))

    def get_meta(self, key: str, default: Any = None) -> Any:
        row = self.fetch_one("SELECT value FROM data_meta WHERE key=?", (key,))
        return json.loads(row["value"]) if row else default
