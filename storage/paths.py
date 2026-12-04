"""插件代码与用户数据分离。"""

from __future__ import annotations

import os
from pathlib import Path

from .json_io import atomic_write_json

DATA_SUBDIRECTORIES = (
    "config/adapters", "config/rules", "vocabularies", "characters", "presets",
    "history", "memory", "backups", "logs", "cache",
)
PLUGIN_ROOT = Path(__file__).resolve().parent.parent


def resolve_data_root() -> Path:
    override = os.environ.get("PROMPT_GENERATOR_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    try:
        import folder_paths  # type: ignore
        return (Path(folder_paths.get_user_directory()) / "default" / "prompt_generator").resolve()
    except (ImportError, AttributeError):
        return (PLUGIN_ROOT.parent / "prompt_generator_data").resolve()


def initialize_data_directories(root: Path | None = None) -> Path:
    data_root = (root or resolve_data_root()).resolve()
    for relative in DATA_SUBDIRECTORIES:
        (data_root / relative).mkdir(parents=True, exist_ok=True)
    settings_path = data_root / "config" / "settings.json"
    if not settings_path.exists():
        atomic_write_json(settings_path, {
            "schema_version": "1.0.0",
            "allow_remote_api": False,
            "randomness": "Medium",
            "pose_diversity": "High",
            "pose_similarity_threshold": 0.75,
            "resource_warning_batch_size": 100,
            "log_retention_days": 30,
            "log_max_bytes": 10485760,
        })
    print(f"[ComfyUI AI Prompt Generator] 数据目录：{data_root}", flush=True)
    return data_root


def ensure_within_directory(root: Path, candidate: Path) -> Path:
    root_resolved = root.resolve()
    candidate_resolved = candidate.resolve()
    try:
        candidate_resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError("路径超出允许的数据目录") from exc
    return candidate_resolved


def safe_resource_path(root: Path, resource_id: str, suffix: str = ".json") -> Path:
    if not resource_id or not all(character.isalnum() or character in "_-" for character in resource_id):
        raise ValueError("资源 ID 只能包含字母、数字、下划线和连字符")
    return ensure_within_directory(root, root / f"{resource_id}{suffix}")
