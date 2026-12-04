from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tests import plugin

atomic_write_json = plugin.__dict__


class Stage01Tests(unittest.TestCase):
    def setUp(self):
        from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))

    def tearDown(self):
        self.temporary.cleanup()

    def test_data_directories_and_utf8_json(self):
        from prompt_generator_under_test.storage.json_io import atomic_write_json, read_json
        target = Path(self.temporary.name) / "config" / "中文.json"
        atomic_write_json(target, {"说明": "姿势多样性", "值": 3})
        self.assertEqual(read_json(target)["说明"], "姿势多样性")
        self.assertEqual(target.read_bytes().decode("utf-8").count("姿势"), 1)

    def test_atomic_replace_permission_retry(self):
        from prompt_generator_under_test.storage import json_io
        target = Path(self.temporary.name) / "locked.json"
        original = json_io.os.replace
        calls = {"count": 0}
        def flaky(source, destination):
            calls["count"] += 1
            if calls["count"] < 3:
                raise PermissionError("模拟 Windows 短暂占用")
            return original(source, destination)
        with mock.patch.object(json_io.os, "replace", side_effect=flaky), mock.patch.object(json_io.time, "sleep", return_value=None):
            json_io.atomic_write_json(target, {"ok": True})
        self.assertEqual(calls["count"], 3)
        self.assertEqual(json_io.read_json(target), {"ok": True})

    def test_database_migration_idempotent_and_health(self):
        versions = self.runtime.database.fetch_all("SELECT version FROM schema_migrations")
        self.assertEqual([row["version"] for row in versions], [1])
        self.runtime.database.migrate()
        self.assertEqual(len(self.runtime.database.fetch_all("SELECT version FROM schema_migrations")), 1)
        health = self.runtime.database.health_check()
        self.assertTrue(health["healthy"])
        self.assertEqual(health["journal_mode"].lower(), "wal")

    def test_prompt_schema_and_unknown_version(self):
        from prompt_generator_under_test.models.schema_validator import SchemaValidationError, validate_prompt_data
        value = {
            "schema_version": "1.0.0", "generation_id": "g", "batch_id": "b", "item_id": "i",
            "item_index": 0, "workflow_id": "w", "node_id": "n", "target_model": "Anima",
            "characters": [{"character_id": "c"}], "positive_prompt_en": "a", "positive_prompt_zh": "甲",
            "negative_prompt_en": "b", "negative_prompt_zh": "乙", "seed": 1,
        }
        self.assertIs(validate_prompt_data(value), value)
        value["schema_version"] = "99.0.0"
        with self.assertRaises(SchemaValidationError):
            validate_prompt_data(value)

    def test_sessions_are_isolated_and_cancellation_scoped(self):
        self.runtime.session("w1", "n1", "g1", create=True)
        self.runtime.session("w2", "n1", "g1", create=True)
        self.assertTrue(self.runtime.cancel_session("w1", "n1", "g1"))
        self.assertTrue(self.runtime.session("w1", "n1", "g1")["cancelled"])
        self.assertFalse(self.runtime.session("w2", "n1", "g1")["cancelled"])

    def test_resource_path_boundary(self):
        from prompt_generator_under_test.storage.paths import safe_resource_path
        root = Path(self.temporary.name)
        self.assertEqual(safe_resource_path(root, "scene_01").name, "scene_01.json")
        with self.assertRaises(ValueError):
            safe_resource_path(root, "../outside")


if __name__ == "__main__":
    unittest.main()
