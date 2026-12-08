from __future__ import annotations

from pathlib import Path
import random
import tempfile
import unittest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from prompt_generator_under_test.characters.services import CharacterService
from prompt_generator_under_test.core.basic_generator import BasicGenerator, expand_wildcards
from prompt_generator_under_test.server.api import API_VERSION, add_routes
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
from prompt_generator_under_test.vocabulary.catalog import CatalogRepository
from tests import ROOT


class Stage13CatalogAndWildcardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))

    def tearDown(self):
        self.temporary.cleanup()

    def test_catalog_loads_all_mit_categories_without_external_previews(self):
        repo = CatalogRepository()
        meta = repo.meta()
        counts = {item["id"]: item["count"] for item in meta["categories"]}
        self.assertEqual(meta["total"], 59709)
        self.assertEqual(counts["artist"], 42197)
        self.assertEqual(counts["character"], 8000)
        self.assertEqual(counts["background"], 1062)
        self.assertEqual(counts["clothing"], 430)
        self.assertEqual(counts["pose"], 297)
        self.assertEqual(counts["composition_style"], 64)
        self.assertEqual(counts["qianteng"], 125)
        self.assertEqual(counts["raven"], 6570)
        self.assertEqual(counts["attire"], 964)
        page = repo.query(category="character", q="miku", limit=10, offset=0)
        self.assertGreaterEqual(page["total"], 1)
        first = page["items"][0]
        self.assertIn("miku", first["name"].casefold())
        self.assertNotIn("preview", first)

    def test_catalog_character_import_builds_valid_template(self):
        repo = CatalogRepository()
        page = repo.query(category="character", q="hatsune miku", limit=5)
        item = page["items"][0]
        template = repo.build_character_template(item["id"])
        saved = CharacterService(self.runtime.data_root).save(template)
        self.assertEqual(saved["character_id"], template["character_id"])
        self.assertGreaterEqual(len(saved["identity_locked_features"]), 1)

    def test_wildcards_and_random_artist_are_deterministic(self):
        rng_a = random.Random(42)
        rng_b = random.Random(42)
        expr = "{red|blue|{dark|light} green} {3::silk dress|1::hoodie}"
        self.assertEqual(expand_wildcards(expr, rng_a), expand_wildcards(expr, rng_b))
        self.assertNotIn("{", expand_wildcards(expr, random.Random(7)))

        generator = BasicGenerator(self.runtime.data_root, self.runtime.database)
        settings = {
            "batch_size": 3,
            "master_seed": 100,
            "random_artist": True,
            "custom_description": "{sunrise|sunset}, {2::holding coffee|reading book}",
        }
        first, _ = generator.generate(settings)
        second, _ = generator.generate(settings)
        self.assertEqual([i["positive_prompt_en"] for i in first], [i["positive_prompt_en"] for i in second])
        self.assertTrue(all(any(seg["slot"] == "artist" for seg in item["positive_segments"]) for item in first))
        self.assertTrue(all("{" not in item["positive_prompt_en"] for item in first))


class Stage13CatalogAPITests(unittest.IsolatedAsyncioTestCase):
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

    async def test_catalog_routes_and_frontend_tab(self):
        meta_res = await self.client.get("/api/prompt_gen/catalog/meta", headers=self.headers)
        self.assertEqual(meta_res.status, 200)
        meta = await meta_res.json()
        self.assertGreater(meta["total"], 50000)

        query_res = await self.client.get("/api/prompt_gen/catalog?category=clothing&limit=5", headers=self.headers)
        self.assertEqual(query_res.status, 200)
        query_data = await query_res.json()
        self.assertEqual(len(query_data["items"]), 5)

        rand_res = await self.client.get("/api/prompt_gen/catalog/random?category=pose", headers=self.headers)
        self.assertEqual(rand_res.status, 200)
        self.assertEqual((await rand_res.json())["item"]["category"], "pose")

        char_res = await self.client.get("/api/prompt_gen/catalog?category=character&query=miku&limit=1", headers=self.headers)
        char_id = (await char_res.json())["items"][0]["id"]
        imp_res = await self.client.post("/api/prompt_gen/catalog/import_character", headers=self.headers, json={"item_id": char_id})
        self.assertEqual(imp_res.status, 200)
        self.assertTrue((await imp_res.json())["item"]["character_id"].startswith("char_cat_"))

        script = (ROOT / "web" / "prompt_generator.js").read_text(encoding="utf-8")
        self.assertIn("素材库", script)
        self.assertIn("/catalog/random", script)


if __name__ == "__main__":
    unittest.main()
