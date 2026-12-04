from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import torch
from PIL import Image

from prompt_generator_under_test.core.basic_generator import BasicGenerator
from prompt_generator_under_test.metadata.attach import attach_metadata
from prompt_generator_under_test.server.runtime import reset_runtime_for_tests
from tests import ROOT


class Stage10Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = reset_runtime_for_tests(Path(self.temporary.name))
        self.items, _ = BasicGenerator(self.runtime.data_root, self.runtime.database).generate({"batch_size": 2, "master_seed": 71, "workflow_id": "wf_images", "node_id": "8", "instance_uuid": "image_test"})

    def tearDown(self):
        self.temporary.cleanup()

    def test_single_batch_tensor_identity_alignment_and_redaction(self):
        images = torch.randn((2, 8, 8, 3), dtype=torch.float32)
        original = images.clone()
        self.items[0]["generation_settings"]["api_key"] = "never_in_png"
        self.items[0]["generation_settings"]["base_url"] = "http://127.0.0.1:1234/private"
        self.items[0]["local_path"] = r"C:\Users\Private\secret.txt"
        extra = {"workflow": {"id": "wf_images"}, "other": {"keep": True}}
        output_images, metadata, metadata_json, returned_extra = attach_metadata([images], self.items, extra)
        self.assertIs(output_images[0], images)
        self.assertTrue(torch.equal(images, original))
        self.assertEqual(len(metadata), 1)
        self.assertEqual(len(metadata[0]), 2)
        self.assertEqual([value["item_index"] for value in metadata[0]], [0, 1])
        self.assertIs(returned_extra, extra)
        self.assertEqual(extra["workflow"], {"id": "wf_images"})
        self.assertEqual(extra["other"], {"keep": True})
        serialized = metadata_json[0]
        self.assertNotIn("never_in_png", serialized)
        self.assertNotIn("127.0.0.1", serialized)
        self.assertNotIn("C:\\Users\\Private", serialized)
        self.assertEqual(len(extra["prompt_generator_data"]), 2)

    def test_expanded_image_list_identity_and_per_item_json(self):
        first = torch.randn((1, 6, 6, 3))
        second = torch.randn((1, 6, 6, 3))
        images = [first, second]
        output_images, metadata, metadata_json, extra = attach_metadata(images, list(reversed(self.items)), {})
        self.assertIs(output_images[0], first)
        self.assertIs(output_images[1], second)
        self.assertEqual(len(metadata), 2)
        self.assertEqual(len(metadata_json), 2)
        self.assertEqual(json.loads(metadata_json[0])["item_index"], 0)
        self.assertEqual(json.loads(metadata_json[1])["item_index"], 1)
        self.assertEqual(len(extra["prompt_generator_data"]), 2)

    def test_mismatch_duplicate_missing_and_batch_conflict_fail(self):
        images = torch.zeros((2, 4, 4, 3))
        cases = []
        cases.append(self.items[:1])
        duplicate = copy.deepcopy(self.items)
        duplicate[1]["item_index"] = duplicate[0]["item_index"]
        cases.append(duplicate)
        missing = copy.deepcopy(self.items)
        missing[0]["item_index"] = 0
        missing[1]["item_index"] = 2
        cases.append(missing)
        cross_batch = copy.deepcopy(self.items)
        cross_batch[1]["batch_id"] = "another_batch"
        cases.append(cross_batch)
        for candidate in cases:
            with self.subTest(candidate=[item["item_index"] for item in candidate]):
                with self.assertRaises(ValueError):
                    attach_metadata([images], candidate, {})
        with self.assertRaises(ValueError):
            attach_metadata([torch.zeros((1, 4, 4, 3)), torch.zeros((2, 4, 4, 3))], self.items, {})

    def test_single_subset_item_keeps_original_item_index(self):
        item = copy.deepcopy(self.items[1])
        item["item_index"] = 5
        image = torch.zeros((1, 4, 4, 3))
        _, metadata, _, _ = attach_metadata([image], [item], {})
        self.assertEqual(metadata[0]["item_index"], 5)

    def test_real_comfyui_native_save_image_array_roundtrip(self):
        probe_report = json.loads((ROOT / "resources" / "reports" / "comfy_interface_probe.json").read_text(encoding="utf-8"))
        comfy_root = Path(probe_report["comfy_root"])
        previous_cwd = Path.cwd()
        try:
            os.chdir(comfy_root)
            if str(comfy_root) not in sys.path:
                sys.path.insert(0, str(comfy_root))
            import nodes as comfy_nodes
            images = torch.zeros((2, 8, 8, 3), dtype=torch.float32)
            extra = {"workflow": {"id": "wf_native_roundtrip"}}
            attach_metadata([images], self.items, extra)
            save = comfy_nodes.SaveImage()
            with tempfile.TemporaryDirectory(prefix="prompt_metadata_native_") as output:
                save.output_dir = output
                save.save_images(images, filename_prefix="metadata_test", prompt={"1": {"class_type": "PromptGenerator"}}, extra_pnginfo=extra)
                files = sorted(Path(output).glob("*.png"))
                self.assertEqual(len(files), 2)
                for file in files:
                    with Image.open(file) as image:
                        self.assertIn("workflow", image.info)
                        payload = json.loads(image.info["prompt_generator_data"])
                        self.assertEqual([entry["item_index"] for entry in payload], [0, 1])
                        self.assertEqual(len({entry["item_id"] for entry in payload}), 2)
        finally:
            os.chdir(previous_cwd)


if __name__ == "__main__":
    unittest.main()
