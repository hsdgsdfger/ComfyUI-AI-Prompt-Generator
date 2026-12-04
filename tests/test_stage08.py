from __future__ import annotations

import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from prompt_generator_under_test.ai.assistant import AIAssistantService
from prompt_generator_under_test.ai.provider import OpenAICompatibleProvider, ProviderConfigStore, parse_json_content
from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.security.secrets import protect_secret, unprotect_secret
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests


class ProviderHandler(BaseHTTPRequestHandler):
    mode = "success"
    attempts = 0
    authorization = None

    def log_message(self, *args):
        return

    def do_POST(self):
        type(self).attempts += 1
        type(self).authorization = self.headers.get("Authorization")
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.mode == "timeout":
            time.sleep(0.4)
        if self.mode == "retry" and type(self).attempts == 1:
            self.send_response(500)
            self.end_headers()
            return
        user = json.loads(request["messages"][1]["content"])
        segments = copy.deepcopy(user["task_input"]["positive_segments"] + user["task_input"]["negative_segments"])
        if self.mode in {"success", "retry", "fenced"}:
            for segment in segments:
                if segment["category"] != "negative" and not segment.get("locked") and segment.get("source") != "character_locked":
                    segment["text"] = "a refined quiet portrait with coherent details"
                    segment["zh"] = "细节连贯的精致安静肖像"
                    break
        elif self.mode == "tamper":
            locked = next(segment for segment in segments if segment.get("locked"))
            locked["text"] = "tampered locked value"
        content = json.dumps({"segments": segments, "warnings": []}, ensure_ascii=False)
        if self.mode == "fenced":
            content = "分析如下\n```json\n" + content + "\n```"
        response = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


class QuietHTTPServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # 超时测试会按预期在服务端写回前断开客户端。
        return


class Stage08Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = QuietHTTPServer(("127.0.0.1", 0), ProviderHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.service = AIAssistantService(self.runtime.data_root)
        self.item = BasicGenerator(self.runtime.data_root, self.runtime.database).generate({"batch_size": 1, "master_seed": 44})[0][0]
        target = next(segment for segment in self.item["positive_segments"] if segment["category"] == "style")
        target["locked"] = True
        ProviderHandler.attempts = 0
        ProviderHandler.mode = "success"

    def tearDown(self):
        self.temporary.cleanup()

    def provider(self, **changes):
        config = {"enabled": True, "base_url": self.base_url, "model": "local-test-model", "timeout_seconds": 2, "max_tokens": 2048, "retries": 0, "api_key": "test-secret"}
        config.update(changes)
        return OpenAICompatibleProvider(config)

    def test_real_http_structured_ai_and_lock_preservation(self):
        locked_before = next(segment for segment in self.item["positive_segments"] if segment.get("locked"))
        result = self.service.apply(self.item, "polish", "refine", provider=self.provider())
        operation = result["ai_operations"][-1]
        self.assertTrue(operation["success"], operation)
        self.assertIn("refined quiet portrait", result["positive_prompt_en"])
        locked_after = next(segment for segment in result["positive_segments"] if segment["id"] == locked_before["id"])
        self.assertEqual(locked_after, locked_before)
        self.assertTrue(operation["diff"]["changes"])
        self.assertEqual(ProviderHandler.authorization, "Bearer test-secret")
        self.assertNotIn("test-secret", json.dumps(result, ensure_ascii=False))

    def test_locked_tamper_falls_back_without_modification(self):
        ProviderHandler.mode = "tamper"
        result = self.service.apply(self.item, "polish", provider=self.provider())
        operation = result["ai_operations"][-1]
        self.assertFalse(operation["success"])
        self.assertTrue(operation["fallback"])
        self.assertNotIn("tampered locked value", result["positive_prompt_en"])
        self.assertEqual(result["positive_prompt_en"], self.item["positive_prompt_en"])

    def test_fenced_json_and_noncritical_defaults(self):
        ProviderHandler.mode = "fenced"
        result = self.service.apply(self.item, "expand", provider=self.provider())
        self.assertTrue(result["ai_operations"][-1]["success"])
        parsed = parse_json_content("```json\n{\"segments\": []}\n```", "structure")
        self.assertEqual(parsed["warnings"], [])
        self.assertEqual(parsed["exclusions"], [])

    def test_real_http_retry_and_timeout_fallback(self):
        ProviderHandler.mode = "retry"
        ProviderHandler.attempts = 0
        result = self.service.apply(self.item, "polish", provider=self.provider(retries=1))
        self.assertTrue(result["ai_operations"][-1]["success"])
        self.assertEqual(ProviderHandler.attempts, 2)
        ProviderHandler.mode = "timeout"
        ProviderHandler.attempts = 0
        timed = self.service.apply(self.item, "polish", provider=self.provider(timeout_seconds=0.05))
        self.assertTrue(timed["ai_operations"][-1]["fallback"])
        self.assertEqual(timed["positive_prompt_en"], self.item["positive_prompt_en"])

    def test_disabled_provider_and_required_failure(self):
        result = self.service.apply(self.item, "polish", provider=self.provider(enabled=False))
        self.assertTrue(result["ai_operations"][-1]["fallback"])
        with self.assertRaises(RuntimeError):
            self.service.apply(self.item, "polish", provider=self.provider(enabled=False), required=True)

    def test_dpapi_config_never_stores_plaintext_key(self):
        encoded = protect_secret("unit_test_secret")
        self.assertEqual(unprotect_secret(encoded), "unit_test_secret")
        store = ProviderConfigStore(self.runtime.data_root)
        public = store.save("default", {"enabled": False, "base_url": "http://127.0.0.1:9/v1", "model": "offline"}, "unit_test_secret")
        self.assertTrue(public["api_key_configured"])
        self.assertNotIn("api_key_dpapi", public)
        raw = store.path.read_text(encoding="utf-8")
        self.assertNotIn("unit_test_secret", raw)
        self.assertNotIn("api_key", json.dumps(self.service.apply(self.item, "polish", provider=self.provider(enabled=False)), ensure_ascii=False))
        self.assertEqual(store.runtime("default")["api_key"], "unit_test_secret")


if __name__ == "__main__":
    unittest.main()
