"""构建不含用户数据的可安装 ComfyUI 插件 ZIP、清单和 SHA-256。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from version import PLUGIN_VERSION

RELEASE = ROOT / "release"
PACKAGE_NAME = f"ComfyUI-AI-Prompt-Generator-{PLUGIN_VERSION}"
EXCLUDED_DIRECTORIES = {"release", ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", "backup", "backups"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".db", ".sqlite", ".sqlite3", ".key", ".token", ".pem"}
EXCLUDED_FILES = {".env", "providers.json", "secrets.json", "credentials.json"}
REQUIRED_PATHS = {
    "__init__.py", "version.py", "web/prompt_generator.js", "server/api.py",
    "resources/vocabularies/default.json", "resources/scenes/default.json", "resources/poses/default.json",
    "locales/zh/main.json", "locales/zh/nodeDefs.json", "README.md", "FINAL_ACCEPTANCE.md",
}


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def allowed(relative: Path) -> bool:
    if any(part in EXCLUDED_DIRECTORIES for part in relative.parts):
        return False
    if relative.name in EXCLUDED_FILES or relative.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    return relative.is_file()


def main() -> None:
    files = sorted(path for path in ROOT.rglob("*") if path.is_file() and allowed(path.relative_to(ROOT)))
    relative_files = [path.relative_to(ROOT) for path in files]
    missing = sorted(REQUIRED_PATHS - {path.as_posix() for path in relative_files})
    if missing:
        raise RuntimeError(f"交付包缺少必要文件：{missing}")
    entries = [{"path": path.as_posix(), "bytes": (ROOT / path).stat().st_size, "sha256": digest(ROOT / path)} for path in relative_files]
    manifest = {
        "schema_version": "1.0.0",
        "plugin_id": "comfyui-ai-prompt-generator",
        "plugin_version": PLUGIN_VERSION,
        "package_root": "ComfyUI-AI-Prompt-Generator",
        "source_file_count": len(entries),
        "excludes": ["用户数据库", "备份", "密钥/凭据", "缓存", "虚拟环境", "release 旧包"],
        "files": entries,
    }
    RELEASE.mkdir(parents=True, exist_ok=True)
    zip_path = RELEASE / f"{PACKAGE_NAME}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for relative in relative_files:
            archive.write(ROOT / relative, f"ComfyUI-AI-Prompt-Generator/{relative.as_posix()}")
        archive.writestr("ComfyUI-AI-Prompt-Generator/MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    with zipfile.ZipFile(zip_path) as archive:
        damaged = archive.testzip()
        if damaged:
            raise RuntimeError(f"ZIP CRC 校验失败：{damaged}")
        names = set(archive.namelist())
        for required in REQUIRED_PATHS:
            if f"ComfyUI-AI-Prompt-Generator/{required}" not in names:
                raise RuntimeError(f"ZIP 复核缺少：{required}")
    zip_sha256 = digest(zip_path)
    external_manifest = RELEASE / f"{PACKAGE_NAME}-manifest.json"
    external_payload = {**manifest, "zip_file": zip_path.name, "zip_bytes": zip_path.stat().st_size, "zip_sha256": zip_sha256, "zip_crc_verified": True}
    external_manifest.write_text(json.dumps(external_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    sums = RELEASE / "SHA256SUMS.txt"
    sums.write_text(f"{zip_sha256}  {zip_path.name}\n{digest(external_manifest)}  {external_manifest.name}\n", encoding="utf-8")
    print(json.dumps({"zip": str(zip_path), "zip_bytes": zip_path.stat().st_size, "zip_sha256": zip_sha256, "source_files": len(entries), "manifest": str(external_manifest), "sums": str(sums), "crc_verified": True}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
