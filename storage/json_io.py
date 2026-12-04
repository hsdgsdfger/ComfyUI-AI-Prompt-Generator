"""Windows 安全的 UTF-8 JSON/文本读写。"""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any


def _retry(operation, attempts: int = 6, base_delay: float = 0.04):
    for attempt in range(attempts):
        try:
            return operation()
        except (PermissionError, BlockingIOError, OSError) as exc:
            if attempt + 1 >= attempts or not isinstance(exc, (PermissionError, BlockingIOError)):
                raise
            time.sleep(base_delay * (2 ** attempt))
    raise RuntimeError("文件操作重试次数无效")


def read_text(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def read_json(path: str | Path, default: Any = None) -> Any:
    source = Path(path)
    if not source.exists():
        return default
    with source.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def atomic_write_text(path: str | Path, content: str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        _retry(lambda: os.replace(temporary, target))
    finally:
        if temporary.exists():
            _retry(lambda: temporary.unlink(missing_ok=True))
    return target


def atomic_write_json(path: str | Path, value: Any) -> Path:
    content = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    return atomic_write_text(path, content)
