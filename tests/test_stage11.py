from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
import unittest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.editing.service import EditingService
from prompt_generator_under_test.history.memory import HistoryRepository
from prompt_generator_under_test.monitoring.logging_service import LogService
from prompt_generator_under_test.nodes.monitor_nodes import StatusMonitorNode
from prompt_generator_under_test.nodes.prompt_nodes import PromptGeneratorNode
from prompt_generator_under_test.server.api import API_VERSION, add_routes
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
from prompt_generator_under_test.storage.data_manager import DataManager
from tests import ROOT


class Stage11APITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        app = web.Application()
        add_routes(app.router)
        self.client = TestClient(TestServer(app))
        await self.client.start_server()
        self.headers = {"X-Prompt-Gen-Version": API_VERSION}

    async def asyncTearDown(self):
        await self.client.close()
        self.temporary.cleanup()

    async def test_version_negotiation_and_health(self):
        route_table = web.RouteTableDef()
        add_routes(route_table)
        self.assertTrue(list(route_table))
        response = await self.client.get("/api/prompt_gen/version", headers=self.headers)
        self.assertEqual(response.status, 200)
        payload = await response.json()
        self.assertEqual(payload["api_version"], API_VERSION)
        mismatch = await self.client.get("/api/prompt_gen/version", headers={"X-Prompt-Gen-Version": "99.0.0"})
        self.assertEqual(mismatch.status, 409)
        health = await self.client.get("/api/prompt_gen/health", headers=self.headers)
        self.assertTrue((await health.json())["healthy"])

    async def test_vocabulary_resources_and_import_routes(self):
        response = await self.client.get("/api/prompt_gen/vocabulary?limit=5", headers=self.headers)
        data = await response.json()
        self.assertEqual(data["total"], 918)
        entry = {"vocabulary_id": "voc_api_test", "en": "quiet API test detail", "zh": "安静接口测试细节", "category": "style_quality", "subcategory": "custom", "content_level": "L0", "source_type": "custom", "review_status": "approved", "relative_weight": 3, "enabled": True}
        saved = await self.client.post("/api/prompt_gen/vocabulary", headers=self.headers, json={"entry": entry})
        self.assertEqual(saved.status, 200)
        preview_response = await self.client.post("/api/prompt_gen/vocabulary/import_preview", headers=self.headers, json={"text": "another API detail|另一个接口细节", "format": "txt"})
        preview = await preview_response.json()
        committed = await self.client.post("/api/prompt_gen/vocabulary/import_commit", headers=self.headers, json={"preview": preview, "confirmed": True})
        self.assertEqual((await committed.json())["added"], 1)
        characters = await self.client.get("/api/prompt_gen/characters", headers=self.headers)
        self.assertGreaterEqual(len((await characters.json())["items"]), 2)
        exported = await self.client.get("/api/prompt_gen/characters/export", headers=self.headers)
        resource_preview_response = await self.client.post("/api/prompt_gen/characters/import_preview", headers=self.headers, json={"text": await exported.text()})
        self.assertEqual(resource_preview_response.status, 200)
        adapters = await self.client.get("/api/prompt_gen/adapters", headers=self.headers)
        self.assertEqual(len((await adapters.json())["items"]), 3)

    async def test_generate_editor_history_status_and_provider_routes(self):
        generated_response = await self.client.post("/api/prompt_gen/generate", headers=self.headers, json={"settings": {"batch_size": 2, "master_seed": 55, "workflow_id": "wf_api", "node_id": "4", "instance_uuid": "api_instance"}})
        generated = await generated_response.json()
        self.assertEqual(len(generated["items"]), 2)
        item = generated["items"][0]
        created = await self.client.post("/api/prompt_gen/editor/create", headers=self.headers, json={"prompt_data": item})
        self.assertEqual(created.status, 200)
        context = {key: item[key] for key in ("workflow_id", "node_id", "instance_uuid", "generation_id")}
        edited_response = await self.client.post("/api/prompt_gen/editor/edit_text", headers=self.headers, json={"context": context, "item_id": item["item_id"], "expected_revision": item["revision"], "positive_text": "edited through real API"})
        edited = (await edited_response.json())["prompt_data"]
        self.assertEqual(edited["revision"], 2)
        listed = await self.client.post("/api/prompt_gen/editor/list", headers=self.headers, json={"context": context})
        self.assertEqual(len((await listed.json())["items"]), 1)
        history = await self.client.get("/api/prompt_gen/history?workflow_id=wf_api", headers=self.headers)
        self.assertEqual((await history.json())["total"], 2)
        providers = await self.client.get("/api/prompt_gen/providers", headers=self.headers)
        self.assertIn("providers", await providers.json())
        settings = await self.client.post("/api/prompt_gen/settings", headers=self.headers, json={"pose_diversity": "Medium"})
        self.assertEqual((await settings.json())["pose_diversity"], "Medium")
        logs = await self.client.get("/api/prompt_gen/logs", headers=self.headers)
        self.assertEqual(logs.status, 200)


class Stage11DataAndStateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))

    def tearDown(self):
        self.temporary.cleanup()

    def test_real_backup_verify_delete_restore(self):
        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        items, _ = generator.generate({"batch_size": 1, "master_seed": 88, "workflow_id": "wf_backup"})
        history = HistoryRepository(self.runtime.database)
        history.record_batch(items)
        manager = DataManager(self.runtime.data_root, self.runtime.database)
        backup = manager.backup()
        self.assertTrue(backup["verified"])
        self.assertTrue(manager.verify(Path(backup["path"]))["passed"])
        history.delete(f"hist_{items[0]['item_id']}", confirmed=True)
        self.assertEqual(history.search()["total"], 0)
        with self.assertRaises(ValueError):
            manager.restore(Path(backup["path"]))
        restored = manager.restore(Path(backup["path"]), confirmed=True)
        self.assertTrue(restored["health"]["healthy"])
        self.assertEqual(history.search()["total"], 1)
        self.assertTrue(manager.list_backups())

    def test_logging_export_and_unconnected_monitor(self):
        service = LogService(self.runtime.data_root)
        self.assertTrue(service.log("INFO", "test_event", {"workflow_id": "wf"}, {"message": "中文日志"}))
        self.assertEqual(service.query(level="INFO")["total"], 1)
        self.assertIn("中文日志", service.export("txt"))
        status, payload = StatusMonitorNode().monitor()
        self.assertEqual(status, "未连接")
        self.assertFalse(json.loads(payload)["connected"])

    def test_explicit_draft_restore_through_main_node(self):
        node = PromptGeneratorNode()
        result = node.generate("Anima", "random", 2, "fixed", 9, "Medium", "High", "L0", "default", "", "", 0, "instance", unique_id="7")
        items = result[4]
        service = EditingService(self.runtime.data_root, self.runtime.database)
        for item in items:
            service.create(item)
        context = service.context(items[0])
        service.edit_text(context, items[0]["item_id"], items[0]["revision"], positive_text="edited offline text")
        history_before = HistoryRepository(self.runtime.database).search()["total"]
        restored = node.generate("Anima", "random", 2, "fixed", 9, "Medium", "High", "L0", "default", "", "", 1, "instance", unique_id="7")
        self.assertEqual(restored[0][0], "edited offline text")
        self.assertEqual(restored[0][1], result[0][1])
        self.assertTrue(all(value == "已恢复编辑草稿" for value in restored[6]))
        self.assertTrue(restored[5][0]["restored_draft"])
        self.assertEqual(HistoryRepository(self.runtime.database).search()["total"], history_before)

    def test_frontend_has_real_management_views(self):
        script = (ROOT / "web" / "prompt_generator.js").read_text(encoding="utf-8")
        for label in ("词库", "角色", "预设", "编辑器", "历史", "AI / 适配器", "状态日志", "数据管理"):
            self.assertIn(label, script)
        for route in ("/import_preview", "/editor/regenerate", "/history/reuse", "/data/restore", "/providers"):
            self.assertIn(route, script)


if __name__ == "__main__":
    unittest.main()
