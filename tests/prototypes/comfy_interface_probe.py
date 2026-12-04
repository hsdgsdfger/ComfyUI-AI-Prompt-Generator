"""在指定 ComfyUI 源码与 Python 环境中执行最小接口探针。

用法：ComfyUI/.venv/Scripts/python.exe tests/prototypes/comfy_interface_probe.py <ComfyUI根目录> <报告JSON>
"""
from __future__ import annotations

import asyncio
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time


async def main(comfy_root: Path, report_path: Path) -> None:
    os.chdir(comfy_root)
    sys.path.insert(0, str(comfy_root))
    import nodes
    import execution
    import torch
    from PIL import Image

    report = {"comfy_root": str(comfy_root), "python": sys.version, "results": {}}

    class Source:
        FUNCTION = "generate"
        OUTPUT_IS_LIST = (True, False)
        def generate(self, value):
            return ([f"{value}-a", f"{value}-b"], value)

    source_results = await execution._async_map_node_over_list("probe", "source", Source(), {"value": [1, 2]}, "generate")
    source_output = execution.merge_result_data(source_results, Source())
    report["results"]["output_is_list"] = {
        "passed": source_output == [["1-a", "1-b", "2-a", "2-b"], [1, 2]],
        "output": source_output,
    }

    class ScalarSink:
        FUNCTION = "consume"
        def consume(self, value):
            return (value,)
    scalar_results = await execution._async_map_node_over_list("probe", "scalar", ScalarSink(), {"value": ["a", "b"]}, "consume")
    report["results"]["downstream_loop"] = {
        "passed": scalar_results == [("a",), ("b",)],
        "calls": scalar_results,
    }

    class ListSink:
        FUNCTION = "consume"
        INPUT_IS_LIST = True
        def consume(self, value):
            return (len(value),)
    list_results = await execution._async_map_node_over_list("probe", "list", ListSink(), {"value": ["a", "b"]}, "consume")
    report["results"]["input_is_list"] = {
        "passed": list_results == [(2,)],
        "calls": list_results,
    }

    class HiddenNode:
        FUNCTION = "run"
        @classmethod
        def INPUT_TYPES(cls):
            return {"required": {}, "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO", "unique_id": "UNIQUE_ID"}}
        def run(self):
            return ()
    hidden_data, missing, _ = execution.get_input_data({}, HiddenNode, "hidden-node", None, extra_data={"extra_pnginfo": {"workflow": {"id": "wf"}}})
    report["results"]["hidden_inputs"] = {
        "passed": not missing and hidden_data["prompt"] == [{}] and hidden_data["extra_pnginfo"] == [{"workflow": {"id": "wf"}}] and hidden_data["unique_id"] == ["hidden-node"],
        "input_data": hidden_data,
    }

    class CacheNode:
        FUNCTION = "run"
        @classmethod
        def INPUT_TYPES(cls):
            return {"required": {"seed_mode": (["fixed", "random"],), "revision": ("INT", {"default": 1})}}
        @classmethod
        def IS_CHANGED(cls, seed_mode, revision):
            return time.time_ns() if seed_mode == "random" else f"fixed:{revision}"
        def run(self, seed_mode, revision):
            return (revision,)

    nodes.NODE_CLASS_MAPPINGS["PromptGeneratorInterfaceProbe"] = CacheNode
    class FakeDynamicPrompt:
        def __init__(self, seed_mode, revision):
            self.node = {"class_type": "PromptGeneratorInterfaceProbe", "inputs": {"seed_mode": seed_mode, "revision": revision}}
        def get_node(self, node_id):
            return self.node
    fixed_cache = execution.IsChangedCache("fixed", FakeDynamicPrompt("fixed", 7), None)
    fixed_value = await fixed_cache.get("cache-node")
    random_values = []
    for _ in range(2):
        random_cache = execution.IsChangedCache("random", FakeDynamicPrompt("random", 7), None)
        random_values.append(await random_cache.get("cache-node"))
        time.sleep(0.001)
    report["results"]["is_changed"] = {
        "passed": fixed_value == ["fixed:7"] and random_values[0] != random_values[1],
        "fixed": fixed_value,
        "random": random_values,
    }

    with tempfile.TemporaryDirectory(prefix="prompt_gen_web_probe_") as temporary:
        probe_root = Path(temporary) / "probe_node"
        (probe_root / "web").mkdir(parents=True)
        (probe_root / "__init__.py").write_text('WEB_DIRECTORY = "./web"\nNODE_CLASS_MAPPINGS = {}\nNODE_DISPLAY_NAME_MAPPINGS = {}\n', encoding="utf-8")
        (probe_root / "web" / "probe.js").write_text("export const probe = true;\n", encoding="utf-8")
        loaded = await nodes.load_custom_node(str(probe_root))
        report["results"]["web_extension"] = {
            "passed": loaded and any(Path(path) == (probe_root / "web").resolve() for path in nodes.EXTENSION_WEB_DIRS.values()),
            "registered_directories": list(nodes.EXTENSION_WEB_DIRS),
        }

    save = nodes.SaveImage()
    images = torch.zeros((2, 8, 8, 3), dtype=torch.float32)
    native_report = []
    with tempfile.TemporaryDirectory(prefix="prompt_gen_png_probe_") as temporary:
        save.output_dir = temporary
        save.save_images(images, filename_prefix="probe", prompt={"1": {"class_type": "Probe"}}, extra_pnginfo={"workflow": {"id": "wf"}, "prompt_generator_data": [{"item_id": "a"}, {"item_id": "b"}]})
        for file in sorted(Path(temporary).glob("*.png")):
            with Image.open(file) as image:
                native_report.append({"file": file.name, "workflow": image.info.get("workflow"), "prompt_generator_data": image.info.get("prompt_generator_data")})
    report["results"]["native_save_image"] = {
        "passed": len(native_report) == 2 and all(item["workflow"] for item in native_report),
        "per_file_independent_metadata": False,
        "files": native_report,
        "limitation": "v0.47.0 SaveImage 在同一 [B,H,W,C] 调用内复用同一 extra_pnginfo；上游普通输出不能动态改写下游隐藏输入。",
    }

    report["all_interface_probes_passed"] = all(item.get("passed", False) for item in report["results"].values())
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("参数：<ComfyUI根目录> <报告JSON>")
    asyncio.run(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
