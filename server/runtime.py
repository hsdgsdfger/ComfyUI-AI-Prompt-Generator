"""共享基础设施；会话数据始终按隔离键存放。"""

from __future__ import annotations

from pathlib import Path
import threading

from ..storage.database import Database
from ..storage.paths import initialize_data_directories


class Runtime:
    def __init__(self, data_root: Path | None = None):
        self.data_root = initialize_data_directories(data_root)
        self.database = Database(self.data_root / "memory" / "prompt_generator.db")
        self._condition = threading.Condition()
        self._sessions: dict[tuple[str, str, str], dict] = {}

    def session(self, workflow_id: str, node_id: str, generation_id: str, create: bool = False) -> dict | None:
        key = (workflow_id, node_id, generation_id)
        with self._condition:
            if create:
                return self._sessions.setdefault(key, {"cancelled": False, "progress": {}, "previews": {}})
            return self._sessions.get(key)

    def cancel_session(self, workflow_id: str, node_id: str, generation_id: str) -> bool:
        session = self.session(workflow_id, node_id, generation_id)
        if session is None:
            return False
        with self._condition:
            session["cancelled"] = True
            self._condition.notify_all()
        return True

    def update_session(self, workflow_id: str, node_id: str, generation_id: str, **values) -> dict:
        key = (workflow_id, node_id, generation_id)
        with self._condition:
            session = self._sessions.setdefault(key, {"cancelled": False, "progress": {}, "previews": {}})
            session.update(values)
            self._condition.notify_all()
            return dict(session)

    def list_sessions(self) -> list[dict]:
        with self._condition:
            return [{"workflow_id": key[0], "node_id": key[1], "generation_id": key[2], **dict(value)} for key, value in self._sessions.items()]

    def remove_session(self, workflow_id: str, node_id: str, generation_id: str) -> None:
        with self._condition:
            self._sessions.pop((workflow_id, node_id, generation_id), None)


_runtime: Runtime | None = None
_runtime_lock = threading.Lock()


def get_runtime() -> Runtime:
    global _runtime
    with _runtime_lock:
        if _runtime is None:
            _runtime = Runtime()
        return _runtime


def reset_runtime_for_tests(data_root: Path) -> Runtime:
    global _runtime
    with _runtime_lock:
        _runtime = Runtime(data_root)
        return _runtime
