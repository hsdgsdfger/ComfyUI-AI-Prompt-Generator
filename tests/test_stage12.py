from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import copy
from datetime import datetime, timezone
import errno
import gc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
import tempfile
import threading
import time
import tracemalloc
import unittest
from unittest import mock
import zipfile

from prompt_generator_under_test.ai.provider import ProviderConfigStore, test_provider_connection
from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.editing.service import EditingService
from prompt_generator_under_test.history.memory import HistoryRepository
from prompt_generator_under_test.monitoring.logging_service import LogService
from prompt_generator_under_test.nodes import NODE_CLASS_MAPPINGS
from prompt_generator_under_test.nodes.prompt_nodes import PromptGeneratorNode
from prompt_generator_under_test.server.api import _validate_json_shape
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
from prompt_generator_under_test.storage.data_manager import DataManager
from prompt_generator_under_test.storage.database import Database
from prompt_generator_under_test.storage.json_io import atomic_write_json, read_json
from tests import ROOT


class Stage12Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))

    def tearDown(self):
        self.temporary.cleanup()

    def generator(self):
        return BasicGenerator(self.runtime.data_root, self.runtime.database)

    def test_concurrent_workflows_nodes_and_sequential_execution(self):
        node = PromptGeneratorNode()
        calls = [
            ("wf_a", "1", "inst_a1", 11), ("wf_b", "1", "inst_b1", 22), ("wf_a", "2", "inst_a2", 33),
        ]
        def run(arguments):
            workflow, node_id, instance, seed = arguments
            return node.generate("Anima", "random", 2, "fixed", seed, "Medium", "High", "L0", "default", "", "", 0, instance, unique_id=node_id, extra_pnginfo={"workflow": {"id": workflow}})
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(run, calls))
        for arguments, result in zip(calls, results):
            workflow, node_id, _, _ = arguments
            self.assertTrue(all(item["workflow_id"] == workflow and item["node_id"] == node_id for item in result[4]))
            self.assertEqual(len({item["item_id"] for item in result[4]}), 2)
        history = HistoryRepository(self.runtime.database)
        self.assertEqual(history.search(workflow_id="wf_a")["total"], 4)
        self.assertEqual(history.search(workflow_id="wf_b")["total"], 2)
        sequential = run(("wf_a", "1", "inst_a1", 44))
        self.assertEqual(history.search(workflow_id="wf_a")["total"], 6)
        self.assertNotEqual(results[0][4][0]["generation_id"], sequential[4][0]["generation_id"])

    def test_two_clients_concurrent_edit_and_history_update(self):
        items, _ = self.generator().generate({"batch_size": 1, "master_seed": 5, "workflow_id": "wf_edit", "node_id": "1", "instance_uuid": "one"})
        item = items[0]
        service = EditingService(self.runtime.data_root, self.runtime.database)
        service.create(item)
        history = HistoryRepository(self.runtime.database)
        history.record_batch([item])
        barrier = threading.Barrier(3)
        outcomes = []
        def edit(index):
            barrier.wait()
            try:
                service.edit_text(service.context(item), item["item_id"], 1, positive_text=f"client {index}")
                outcomes.append("success")
            except ValueError as error:
                outcomes.append(str(error))
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(edit, index) for index in range(2)]
            barrier.wait()
            for future in futures:
                future.result()
        self.assertEqual(outcomes.count("success"), 1)
        self.assertEqual(sum("冲突" in value for value in outcomes), 1)
        self.assertEqual(service.load(service.context(item), item["item_id"])["revision"], 2)
        current = history.get(f"hist_{item['item_id']}")
        history_outcomes = []
        barrier = threading.Barrier(3)
        def update_history(index):
            barrier.wait()
            try:
                updated = copy.deepcopy(current)
                updated["positive_prompt_en"] = f"history client {index}"
                history.update(current["history_id"], updated, current["revision"])
                history_outcomes.append("success")
            except ValueError as error:
                history_outcomes.append(str(error))
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(update_history, index) for index in range(2)]
            barrier.wait()
            for future in futures:
                future.result()
        self.assertEqual(history_outcomes.count("success"), 1)
        self.assertEqual(history.get(current["history_id"])["revision"], current["revision"] + 1)

    def test_cancellation_is_scoped_and_keeps_partial_results(self):
        generator = self.generator()
        spatial = generator.batch_planner.plan(4, 91, {"pose_diversity": "High"})
        self.runtime.session("wf_cancel", "1", "gen_a", create=True)
        self.runtime.session("wf_other", "1", "gen_b", create=True)
        calls = {"value": 0}
        def cancel_a():
            calls["value"] += 1
            if calls["value"] > 2:
                self.runtime.cancel_session("wf_cancel", "1", "gen_a")
            return self.runtime.session("wf_cancel", "1", "gen_a")["cancelled"]
        common = {"batch_size": 4, "master_seed": 91, "spatial_plan": spatial, "generation_id": "gen_a", "workflow_id": "wf_cancel", "cancel_check": cancel_a}
        partial, partial_plan = generator.generate(common)
        other, other_plan = generator.generate({**common, "generation_id": "gen_b", "workflow_id": "wf_other", "cancel_check": lambda: self.runtime.session("wf_other", "1", "gen_b")["cancelled"]})
        self.assertEqual(len(partial), 2)
        self.assertTrue(partial_plan["cancelled"])
        self.assertEqual(len(other), 4)
        self.assertFalse(other_plan["cancelled"])
        self.assertFalse(self.runtime.session("wf_other", "1", "gen_b")["cancelled"])

    def test_concurrent_database_writes_and_transaction_rollback(self):
        base, _ = self.generator().generate({"batch_size": 1, "master_seed": 8})
        history = HistoryRepository(self.runtime.database)
        def write_group(group):
            for index in range(10):
                item = copy.deepcopy(base[0])
                item.update({"item_id": f"item_{group}_{index}", "generation_id": f"gen_{group}", "batch_id": f"batch_{group}", "item_index": index, "workflow_id": f"wf_{group}"})
                history.save(item)
        with ThreadPoolExecutor(max_workers=8) as executor:
            list(executor.map(write_group, range(8)))
        self.assertEqual(history.search(limit=1)["total"], 80)
        self.assertTrue(self.runtime.database.health_check()["healthy"])
        with self.assertRaises(RuntimeError):
            with self.runtime.database.transaction() as connection:
                connection.execute("INSERT INTO data_meta(key,value) VALUES ('rollback_test','1')")
                raise RuntimeError("模拟异常退出")
        self.assertIsNone(self.runtime.database.get_meta("rollback_test"))
        self.assertTrue(self.runtime.database.health_check()["healthy"])

    def test_item_failure_retains_completed_items_and_records_failure(self):
        generator = self.generator()
        original_select = generator.vocabulary.select
        calls = {"value": 0}
        saved = HistoryRepository(self.runtime.database)
        def failing_select(*args, **kwargs):
            calls["value"] += 1
            if calls["value"] == 11:
                raise RuntimeError("注入的第二条组装失败")
            return original_select(*args, **kwargs)
        generator.vocabulary.select = failing_select
        items, plan = generator.generate({"batch_size": 3, "master_seed": 12, "item_success_callback": saved.save})
        self.assertEqual(len(items), 1)
        self.assertEqual(plan["actual_count"], 1)
        self.assertTrue(plan["aborted"])
        self.assertEqual(plan["failed_items"][0]["item_index"], 1)
        self.assertEqual(saved.search()["total"], 1)

    def test_corrupt_backup_disk_full_and_future_schema(self):
        manager = DataManager(self.runtime.data_root, self.runtime.database)
        corrupt = self.runtime.data_root / "backups" / "corrupt.zip"
        corrupt.write_bytes(b"not a valid zip")
        self.assertFalse(manager.verify(corrupt)["passed"])
        with self.assertRaises(ValueError):
            manager.restore(corrupt, confirmed=True)
        target = Path(self.temporary.name) / "original.json"
        atomic_write_json(target, {"preserved": "原数据"})
        with mock.patch("prompt_generator_under_test.storage.json_io.os.replace", side_effect=OSError(errno.ENOSPC, "simulated full disk")):
            with self.assertRaises(OSError):
                atomic_write_json(target, {"preserved": "不应覆盖"})
        self.assertEqual(read_json(target)["preserved"], "原数据")
        future_path = Path(self.temporary.name) / "future.db"
        database = Database(future_path)
        database.execute("INSERT INTO schema_migrations(version) VALUES (999)")
        with self.assertRaises(RuntimeError):
            Database(future_path)

    def test_provider_profiles_real_connection_and_backup_secret_exclusion(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/v1/models":
                    body = json.dumps({"data": [{"id": "local-test-model"}]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(401)
                    self.end_headers()
            def log_message(self, *args):
                return
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            store = ProviderConfigStore(self.runtime.data_root)
            store.save("default", {"enabled": False, "base_url": base + "/auth", "model": "local-test-model"}, "secret-never-export")
            store.save("second", {"enabled": True, "name": "第二个档案", "base_url": base + "/v1", "model": "local-test-model"})
            store.switch("second")
            self.assertEqual(store.active_provider_id(), "second")
            result = test_provider_connection(store.runtime("second"))
            self.assertTrue(result["success"])
            self.assertTrue(result["configured_model_visible"])
            unauthorized = test_provider_connection(store.runtime("default"))
            self.assertEqual(unauthorized["status"], "authentication_error")
            backup = DataManager(self.runtime.data_root, self.runtime.database).backup()
            with zipfile.ZipFile(backup["path"]) as archive:
                providers = archive.read("config/providers.json").decode("utf-8")
                self.assertNotIn("api_key_dpapi", providers)
                self.assertNotIn("secret-never-export", providers)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_planner_100_and_1000_benchmark(self):
        generator = self.generator()
        measurements = []
        for size, limit in ((100, 8.0), (1000, 40.0)):
            tracemalloc.start()
            started = time.perf_counter()
            plan = generator.batch_planner.plan(size, 20261204, {"pose_diversity": "High"})
            elapsed = time.perf_counter() - started
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            self.assertEqual(len(plan["items"]), size)
            self.assertLess(elapsed, limit)
            measurements.append({"operation": "pure_planner", "batch_size": size, "seconds": round(elapsed, 4), "peak_tracemalloc_bytes": peak, "unique_signatures": plan["statistics"]["unique_pose_signatures"], "threshold_seconds": limit})
        self._append_benchmark(measurements)

    def test_full_generator_1000_benchmark(self):
        tracemalloc.start()
        started = time.perf_counter()
        items, plan = self.generator().generate({"batch_size": 1000, "master_seed": 20261204, "pose_diversity": "High"})
        elapsed = time.perf_counter() - started
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertEqual(len(items), 1000)
        self.assertEqual(plan["actual_count"], 1000)
        self.assertLess(elapsed, 60.0)
        self.assertFalse(any(item.get("blocked") for item in items))
        self._append_benchmark([{"operation": "full_offline_generator", "batch_size": 1000, "seconds": round(elapsed, 4), "peak_tracemalloc_bytes": peak, "unique_signatures": plan["diversity_statistics"]["unique_pose_signatures"], "threshold_seconds": 60.0}])

    def test_large_vocabulary_and_1000_history_search(self):
        started = time.perf_counter()
        for _ in range(10):
            self.generator().vocabulary.entries()
        vocabulary_load = time.perf_counter() - started
        base, _ = self.generator().generate({"batch_size": 1, "master_seed": 10})
        records = []
        for index in range(1000):
            item = copy.deepcopy(base[0])
            item.update({"item_id": f"item_bulk_{index}", "generation_id": f"gen_bulk_{index // 100}", "batch_id": f"batch_bulk_{index // 100}", "item_index": index % 100, "workflow_id": f"wf_bulk_{index % 10}"})
            records.append(item)
        history = HistoryRepository(self.runtime.database)
        history.record_batch(records)
        started = time.perf_counter()
        result = history.search(query="wf_bulk", limit=1000)
        search_elapsed = time.perf_counter() - started
        self.assertEqual(result["total"], 1000)
        self.assertEqual(len(result["items"]), 1000)
        self.assertLess(vocabulary_load, 5.0)
        self.assertLess(search_elapsed, 5.0)
        self._append_benchmark([{"operation": "ten_vocabulary_loads", "entries": 918, "seconds": round(vocabulary_load, 4), "threshold_seconds": 5.0}, {"operation": "history_search_1000", "database_rows": 1000, "seconds": round(search_elapsed, 4), "threshold_seconds": 5.0}])

    def test_continuous_rounds_memory_and_file_handles(self):
        import psutil
        process = psutil.Process()
        for _ in range(2):
            self.generator().generate({"batch_size": 8, "master_seed": 1})
        gc.collect()
        tracemalloc.start()
        baseline_handles = process.num_handles()
        started = time.perf_counter()
        for index in range(12):
            items, plan = self.generator().generate({"batch_size": 8, "master_seed": index + 100, "workflow_id": f"wf_long_{index % 3}"})
            self.assertEqual(len(items), 8)
            HistoryRepository(self.runtime.database).record_batch(items)
            self.assertTrue(self.runtime.database.health_check()["healthy"])
        elapsed = time.perf_counter() - started
        gc.collect()
        current, peak = tracemalloc.get_traced_memory()
        final_handles = process.num_handles()
        tracemalloc.stop()
        self.assertLessEqual(final_handles - baseline_handles, 40)
        self.assertLess(current, 32 * 1024 * 1024)
        self._append_benchmark([{"operation": "continuous_12_rounds_x_8", "seconds": round(elapsed, 4), "final_tracemalloc_bytes": current, "peak_tracemalloc_bytes": peak, "handle_delta": final_handles - baseline_handles, "handle_delta_limit": 40}])

    def test_preview_restore_digest_and_parameter_change(self):
        settings = {"batch_size": 2, "master_seed": 77, "workflow_id": "unsaved", "node_id": "3", "instance_uuid": "preview"}
        items, plan = self.generator().generate(settings)
        service = EditingService(self.runtime.data_root, self.runtime.database)
        for item in items:
            service.create(item)
        restored = PromptGeneratorNode().generate("Anima", "random", 2, "fixed", 77, "Medium", "High", "L0", "default", "", "", 1, "preview", extra_pnginfo={"workflow": {"id": "unsaved"}}, unique_id="3")
        self.assertEqual(restored[5][0]["preview_digest"], plan["preview_digest"])
        self.assertTrue(restored[5][0]["preview_reused"])
        self.assertEqual(restored[0], [item["positive_prompt_en"] for item in items])
        changed, changed_plan = self.generator().generate({**settings, "master_seed": 78})
        self.assertNotEqual(changed_plan["preview_digest"], plan["preview_digest"])

    def test_log_rotation_retention_and_json_depth_limit(self):
        settings_path = self.runtime.data_root / "config" / "settings.json"
        settings = read_json(settings_path)
        settings["log_max_bytes"] = 65536
        atomic_write_json(settings_path, settings)
        old = self.runtime.data_root / "logs" / "2000-01-01.jsonl"
        old.write_text("{}\n", encoding="utf-8")
        old_time = time.time() - 40 * 86400
        os.utime(old, (old_time, old_time))
        today = self.runtime.data_root / "logs" / f"{datetime.now(timezone.utc).date().isoformat()}.jsonl"
        today.write_text(" " * 70000, encoding="utf-8")
        service = LogService(self.runtime.data_root)
        self.assertFalse(old.exists())
        self.assertTrue(service.log("INFO", "rotation_test"))
        self.assertGreaterEqual(len(list((self.runtime.data_root / "logs").glob("*.jsonl"))), 2)
        nested = current = {}
        for _ in range(26):
            current["child"] = {}
            current = current["child"]
        with self.assertRaises(ValueError):
            _validate_json_shape(nested)

    def test_localization_and_delayed_response_guard(self):
        for name in ("main.json", "nodeDefs.json"):
            payload = read_json(ROOT / "locales" / "zh" / name)
            self.assertIsInstance(payload, dict)
        node_defs = read_json(ROOT / "locales" / "zh" / "nodeDefs.json")
        self.assertEqual(set(NODE_CLASS_MAPPINGS), set(node_defs))
        script = (ROOT / "web" / "prompt_generator.js").read_text(encoding="utf-8")
        self.assertIn("requestEpoch !== viewEpoch", script)
        self.assertIn("旧工作流响应已隔离", script)
        self.assertIn("/providers/test", script)

    @staticmethod
    def _append_benchmark(measurements):
        path = ROOT / "resources" / "reports" / "stage_12_benchmarks.json"
        existing = read_json(path, {"measurements": []})
        existing["environment"] = {"platform": platform.platform(), "python": platform.python_version(), "logical_cpu": os.cpu_count(), "comfyui_version": "v0.47.0", "vocabulary_entries": 918, "poses": 272, "scenes": 61}
        existing.setdefault("measurements", []).extend(measurements)
        existing["recorded_at"] = datetime.now(timezone.utc).isoformat()
        atomic_write_json(path, existing)


if __name__ == "__main__":
    unittest.main()
