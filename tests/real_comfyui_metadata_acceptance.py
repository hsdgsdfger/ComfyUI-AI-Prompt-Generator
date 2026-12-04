"""真实 ComfyUI 元数据端到端验收；不参与离线单元测试发现。

运行前需启动目标 ComfyUI，并显式传入其输出目录。只使用 EmptyImage，不执行扩散模型。
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any
from urllib.request import Request, urlopen

from PIL import Image


def generator(node_id: str, batch_size: int, seed: int, instance: str) -> dict[str, Any]:
    return {
        "class_type": "PromptGenerator",
        "inputs": {
            "target_model": "Anima", "work_mode": "random", "batch_size": batch_size,
            "seed_mode": "fixed", "master_seed": seed, "randomness": "Medium",
            "pose_diversity": "High", "content_level": "L0", "level_ratios": "",
            "use_pose_memory": True, "project_key": "real_metadata_acceptance",
            "output_format": "default", "custom_description": "", "exclusions": "",
            "preset_id": "", "character_ids": "char_generic", "draft_revision": 0,
            "instance_uuid": instance,
        },
    }


def empty_image(node_id: str, batch_size: int) -> dict[str, Any]:
    return {"class_type": "EmptyImage", "inputs": {"width": 16, "height": 16, "batch_size": batch_size, "color": 0}}


def attach(node_id: str, image_source: list[Any], prompt_source: list[Any]) -> dict[str, Any]:
    return {"class_type": "AttachPromptMetadata", "inputs": {"images": image_source, "prompt_data": prompt_source}}


def make_workflow(prefix: str, seed: int, expanded: bool, native_save: bool = False, single: bool = False, mismatch: bool = False) -> dict[str, Any]:
    count = 1 if single else 2
    prompt_data_source: list[Any] = ["1", 4]
    nodes = {
        "1": generator("1", count, seed, f"metadata_{prefix}"),
        "2": empty_image("2", count),
    }
    image_source: list[Any] = ["2", 0]
    if expanded:
        nodes["3"] = {"class_type": "RebatchImages", "inputs": {"images": image_source, "batch_size": 1}}
        image_source = ["3", 0]
    if mismatch:
        nodes["6"] = {"class_type": "PromptBatchItem", "inputs": {"prompt_data": ["1", 4], "batch_index": 0}}
        prompt_data_source = ["6", 0]
    nodes["4"] = attach("4", image_source, prompt_data_source)
    if native_save:
        nodes["5"] = {"class_type": "SaveImage", "inputs": {"images": ["4", 0], "filename_prefix": prefix}}
    else:
        nodes["5"] = {
            "class_type": "Save image with extra metadata [Crystools]",
            "inputs": {"image": ["4", 0], "filename_prefix": prefix, "with_workflow": True, "metadata_extra": ["4", 2]},
        }
    return nodes


class RealComfyUI:
    def __init__(self, base_url: str, output_dir: Path):
        self.base_url = base_url.rstrip("/")
        self.output_dir = output_dir

    def request(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = Request(self.base_url + path, data=data, headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))

    def execute(self, name: str, nodes: dict[str, Any], workflow_id: str, expected_error: bool = False) -> dict[str, Any]:
        payload = {"prompt": nodes, "extra_data": {"extra_pnginfo": {"workflow": {"id": workflow_id, "native_field": "keep"}, "native_extra": {"keep": True}}}}
        queued = self.request("/prompt", payload)
        prompt_id = queued["prompt_id"]
        for _ in range(120):
            time.sleep(0.25)
            history = self.request(f"/history/{prompt_id}")
            if prompt_id in history:
                record = history[prompt_id]
                status = record.get("status", {})
                if status.get("completed") or status.get("status_str") == "error":
                    break
        else:
            raise TimeoutError(f"{name}: 原生队列超时")
        if expected_error:
            messages = json.dumps(status.get("messages", []), ensure_ascii=False)
            if status.get("status_str") != "error" or "数量" not in messages:
                raise AssertionError(f"{name}: 数量错配未得到明确错误：{messages}")
            return {"name": name, "prompt_id": prompt_id, "expected_error_passed": True, "status": status.get("status_str")}
        if status.get("status_str") != "success":
            raise AssertionError(f"{name}: {json.dumps(status, ensure_ascii=False)}")
        images = record.get("outputs", {}).get("5", {}).get("images", [])
        files = [self.output_dir / image.get("subfolder", "") / image["filename"] for image in images]
        return {"name": name, "prompt_id": prompt_id, "status": "success", "files": files, "images": images}


def read_png(path: Path) -> dict[str, Any]:
    with Image.open(path) as image:
        return dict(image.info)


def verify_independent(case: dict[str, Any], expected_count: int, expected_workflow: str) -> dict[str, Any]:
    files = case["files"]
    if len(files) != expected_count:
        raise AssertionError(f"{case['name']}: PNG 数量 {len(files)} != {expected_count}")
    rows = []
    for file in files:
        info = read_png(file)
        for key in ("item_id", "batch_id", "item_index", "workflow", "native_extra"):
            if key not in info:
                raise AssertionError(f"{file.name}: 缺少独立元数据 {key}；现有键={sorted(info)}")
        workflow = json.loads(info["workflow"])
        native_extra = json.loads(info["native_extra"])
        if workflow.get("id") != expected_workflow or native_extra != {"keep": True}:
            raise AssertionError(f"{file.name}: 原生字段未保留")
        current_item = json.loads(info["prompt_generator_data"])
        top_item_id = json.loads(info["item_id"])
        top_batch_id = json.loads(info["batch_id"])
        top_item_index = int(json.loads(info["item_index"]))
        if not isinstance(current_item, dict) or current_item.get("item_id") != top_item_id or not current_item.get("positive_prompt_en"):
            raise AssertionError(f"{file.name}: 当前条目内容未独立写入或与 item_id 不一致")
        rows.append({"file": file.name, "item_id": top_item_id, "batch_id": top_batch_id, "item_index": top_item_index, "positive_prompt_en": current_item["positive_prompt_en"], "current_item_payload": True})
    if len({row["item_id"] for row in rows}) != expected_count:
        raise AssertionError(f"{case['name']}: item_id 不独立")
    if {row["item_index"] for row in rows} != set(range(expected_count)):
        raise AssertionError(f"{case['name']}: item_index 不连续或不独立：{rows}")
    if len({row["batch_id"] for row in rows}) != 1:
        raise AssertionError(f"{case['name']}: 混入多个批次")
    return {"name": case["name"], "prompt_id": case["prompt_id"], "status": "passed", "png_count": len(rows), "independent_item_ids": True, "native_fields_preserved": True, "items": rows}


def verify_native_array(case: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for file in case["files"]:
        info = read_png(file)
        payload = json.loads(info["prompt_generator_data"])
        if [entry["item_index"] for entry in payload] != [0, 1] or len({entry["item_id"] for entry in payload}) != 2:
            raise AssertionError(f"{file.name}: 批次数组不完整")
        if "workflow" not in info:
            raise AssertionError(f"{file.name}: 原生 workflow 丢失")
        rows.append({"file": file.name, "batch_manifest_count": len(payload), "item_indexes": [entry["item_index"] for entry in payload]})
    if len(rows) != 2:
        raise AssertionError("原生多图批次未写出两张 PNG")
    return {"name": case["name"], "prompt_id": case["prompt_id"], "status": "passed", "png_count": len(rows), "native_batch_array_roundtrip": True, "native_per_image_independence": False, "items": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8189")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    client = RealComfyUI(args.base_url, args.output_dir)
    single = client.execute("single", make_workflow("prompt_generator_acceptance/single", 9101, expanded=False, single=True), "metadata_single")
    expanded = client.execute("expanded_list", make_workflow("prompt_generator_acceptance/expanded", 9102, expanded=True), "metadata_expanded")
    native = client.execute("native_tensor_batch", make_workflow("prompt_generator_acceptance/native_batch", 9103, expanded=False, native_save=True), "metadata_native_batch")
    mismatch = client.execute("mismatch_rejected", make_workflow("prompt_generator_acceptance/mismatch", 9104, expanded=False, mismatch=True), "metadata_mismatch", expected_error=True)
    parallel_specs = [("parallel_a", 9201), ("parallel_b", 9202)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(client.execute, name, make_workflow(f"prompt_generator_acceptance/{name}", seed, expanded=True), f"metadata_{name}") for name, seed in parallel_specs]
        parallel_cases = [future.result() for future in futures]
    report = {
        "schema_version": "1.0.0",
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "base_url": args.base_url,
        "comfyui_version": "0.47.0",
        "diffusion_model_executed": False,
        "cases": [
            verify_independent(single, 1, "metadata_single"),
            verify_independent(expanded, 2, "metadata_expanded"),
            verify_native_array(native),
            mismatch,
        ] + [verify_independent(case, 2, f"metadata_{case['name']}") for case in parallel_cases],
    }
    parallel_batch_sets = [{row["batch_id"] for row in report["cases"][-2 + offset]["items"]} for offset in range(2)]
    if parallel_batch_sets[0] & parallel_batch_sets[1]:
        raise AssertionError("并行工作流共享了 batch_id")
    report["parallel_batch_isolation"] = True
    report["status"] = "passed"
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "cases": [{"name": case["name"], "status": case.get("status"), "expected_error_passed": case.get("expected_error_passed")} for case in report["cases"]], "parallel_batch_isolation": True, "report": str(args.report)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
