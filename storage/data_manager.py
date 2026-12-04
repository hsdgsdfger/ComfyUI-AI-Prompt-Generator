"""SQLite/用户数据完整备份、校验、恢复与健康修复。"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import tempfile
import time
import uuid
import zipfile

from ..storage.json_io import atomic_write_json


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def replace_with_retry(source: Path, destination: Path) -> None:
    for attempt in range(6):
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.05 * (2 ** attempt))


class DataManager:
    def __init__(self, data_root: Path, database):
        self.data_root = Path(data_root)
        self.database = database
        self.backups = self.data_root / "backups"
        self.backups.mkdir(parents=True, exist_ok=True)

    def _files(self, include_cache: bool) -> list[Path]:
        excluded_directories = {"backups", "__pycache__"}
        if not include_cache:
            excluded_directories |= {"cache", "previews", "logs"}
        files = []
        for path in self.data_root.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(self.data_root)
            if any(part in excluded_directories for part in relative.parts):
                continue
            if path == self.database.path or path.suffix in {".tmp", ".wal", ".shm"} or path.name.endswith("-wal") or path.name.endswith("-shm"):
                continue
            files.append(path)
        return files

    def backup(self, include_cache: bool = False) -> dict:
        backup_id = f"backup_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        destination = self.backups / f"{backup_id}.zip"
        with tempfile.TemporaryDirectory(prefix="prompt_gen_backup_", dir=self.backups) as temporary:
            temp = Path(temporary)
            database_copy = temp / "prompt_generator.db"
            connection = self.database.connect()
            try:
                connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                target = sqlite3.connect(database_copy)
                try:
                    connection.backup(target)
                finally:
                    target.close()
            finally:
                connection.close()
            manifest = {"schema_version": "1.0.0", "backup_id": backup_id, "created_at": datetime.now(timezone.utc).isoformat(), "include_cache": include_cache, "files": []}
            with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.write(database_copy, "memory/prompt_generator.db")
                manifest["files"].append({"path": "memory/prompt_generator.db", "sha256": sha256(database_copy), "size": database_copy.stat().st_size})
                for path in self._files(include_cache):
                    relative = path.relative_to(self.data_root).as_posix()
                    if relative == "config/providers.json":
                        from ..ai.provider import ProviderConfigStore
                        data = json.dumps(ProviderConfigStore(self.data_root).public(), ensure_ascii=False, indent=2).encode("utf-8")
                        archive.writestr(relative, data)
                        entry_sha256, entry_size = hashlib.sha256(data).hexdigest(), len(data)
                    else:
                        archive.write(path, relative)
                        entry_sha256, entry_size = sha256(path), path.stat().st_size
                    manifest["files"].append({"path": relative, "sha256": entry_sha256, "size": entry_size})
                archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        verification = self.verify(destination)
        return {"backup_id": backup_id, "path": str(destination), "file_count": len(manifest["files"]), "size": destination.stat().st_size, "verified": verification["passed"]}

    def verify(self, backup_path: Path) -> dict:
        backup_path = Path(backup_path)
        errors = []
        try:
            with zipfile.ZipFile(backup_path) as archive:
                if archive.testzip() is not None:
                    errors.append("ZIP CRC 校验失败")
                manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
                names = set(archive.namelist())
                for entry in manifest["files"]:
                    relative = PurePosixPath(entry["path"])
                    if relative.is_absolute() or ".." in relative.parts:
                        errors.append("备份包含非法路径")
                        continue
                    if entry["path"] not in names:
                        errors.append(f"缺失 {entry['path']}")
                        continue
                    data = archive.read(entry["path"])
                    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                        errors.append(f"摘要不匹配 {entry['path']}")
                database_data = archive.read("memory/prompt_generator.db")
                with tempfile.TemporaryDirectory(prefix="prompt_gen_verify_") as temporary:
                    path = Path(temporary) / "verify.db"
                    path.write_bytes(database_data)
                    connection = sqlite3.connect(path)
                    try:
                        if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                            errors.append("SQLite quick_check 失败")
                    finally:
                        connection.close()
        except Exception as error:
            errors.append(str(error))
        return {"passed": not errors, "errors": errors, "backup": str(backup_path)}

    def restore(self, backup_path: Path, confirmed: bool = False) -> dict:
        if not confirmed:
            raise ValueError("恢复数据需要 confirmed=true 二次确认")
        verification = self.verify(backup_path)
        if not verification["passed"]:
            raise ValueError(f"备份完整性校验失败：{verification['errors']}")
        safety = self.backup(include_cache=True)
        restored = []
        with tempfile.TemporaryDirectory(prefix="prompt_gen_restore_", dir=self.backups) as temporary:
            temp = Path(temporary)
            with zipfile.ZipFile(backup_path) as archive:
                manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
                for entry in manifest["files"]:
                    relative = PurePosixPath(entry["path"])
                    target = self.data_root.joinpath(*relative.parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    staged = temp / "payload"
                    payload = archive.read(entry["path"])
                    if entry["path"] == "config/providers.json":
                        provider_payload = json.loads(payload.decode("utf-8"))
                        for provider in provider_payload.get("providers", {}).values():
                            for sensitive in ("api_key", "api_key_dpapi", "token"):
                                provider.pop(sensitive, None)
                        payload = json.dumps(provider_payload, ensure_ascii=False, indent=2).encode("utf-8")
                    staged.write_bytes(payload)
                    replace_with_retry(staged, target)
                    restored.append(entry["path"])
        health = self.database.health_check()
        if not health["healthy"]:
            raise RuntimeError("恢复后数据库健康检查失败；恢复前安全备份仍保留")
        return {"restored_files": restored, "safety_backup": safety, "health": health}

    def list_backups(self) -> list[dict]:
        return [{"path": str(path), "name": path.name, "size": path.stat().st_size, "modified_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(), "verified": self.verify(path)["passed"]} for path in sorted(self.backups.glob("*.zip"), reverse=True)]

    def repair(self, confirmed: bool = False) -> dict:
        health = self.database.health_check()
        if health["healthy"]:
            return {"repaired": False, "health": health}
        if not confirmed:
            raise ValueError("数据库修复需要 confirmed=true，并会先创建安全备份")
        safety = self.backup(include_cache=True)
        replacement = self.database.path.with_suffix(".repair.db")
        connection = self.database.connect()
        try:
            connection.execute("VACUUM INTO ?", (str(replacement),))
        finally:
            connection.close()
        check = sqlite3.connect(replacement)
        try:
            result = check.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            check.close()
        if result != "ok":
            replacement.unlink(missing_ok=True)
            raise RuntimeError("修复后的数据库仍未通过 quick_check，原数据库未替换")
        replace_with_retry(replacement, self.database.path)
        return {"repaired": True, "safety_backup": safety, "health": self.database.health_check()}
