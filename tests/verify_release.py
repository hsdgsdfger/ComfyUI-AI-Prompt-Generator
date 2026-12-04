"""从发布 ZIP 干净解压，使用目标 ComfyUI 原生异步加载器验收。"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile


EXPECTED_NODES = {
    "PromptGenerator", "PromptOutput", "PromptBatchItem", "CharacterProfile", "PromptPreset",
    "VocabularyLoader", "ModelAdapter", "SceneContext", "PoseRandomizer", "PoseDiversityPlanner",
    "PromptEditor", "PromptValidator", "AIPromptAssistant", "AttachPromptMetadata", "StatusMonitor", "Logger",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--comfy-root", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="prompt_generator_release_", ignore_cleanup_errors=True) as temporary:
        extracted = Path(temporary) / "package"
        data_dir = Path(temporary) / "isolated_data"
        extracted.mkdir()
        with zipfile.ZipFile(args.zip) as archive:
            if archive.testzip() is not None:
                raise RuntimeError("ZIP CRC 失败")
            archive.extractall(extracted)
        package = extracted / "ComfyUI-AI-Prompt-Generator"
        os.environ["PROMPT_GENERATOR_DATA_DIR"] = str(data_dir)
        os.chdir(args.comfy_root)
        sys.path.insert(0, str(args.comfy_root))
        import nodes as comfy_nodes
        loaded = asyncio.run(comfy_nodes.load_custom_node(str(package)))
        if not loaded:
            raise RuntimeError("ComfyUI 原生加载器拒绝发布包")
        missing = sorted(EXPECTED_NODES - set(comfy_nodes.NODE_CLASS_MAPPINGS))
        if missing:
            raise RuntimeError(f"发布包缺少节点：{missing}")
        node = comfy_nodes.NODE_CLASS_MAPPINGS["PromptGenerator"]()
        result = node.generate(
            target_model="Anima", work_mode="random", batch_size=2, seed_mode="fixed", master_seed=42,
            randomness="Medium", pose_diversity="High", content_level="L0", output_format="default",
            custom_description="", exclusions="", draft_revision=0, instance_uuid="release_verify",
        )
        counts = [len(value) for value in result]
        if len(result) != 8 or counts != [2] * 8:
            raise RuntimeError(f"发布包批次输出异常：{counts}")
        javascript = (package / "web" / "prompt_generator.js").read_text(encoding="utf-8")
        if "const previewControls" not in javascript:
            raise RuntimeError("发布包前端不是最终版本")
        report = {
            "schema_version": "1.0.0",
            "measured_at": datetime.now(timezone.utc).isoformat(),
            "zip_file": args.zip.name,
            "zip_crc_verified": True,
            "clean_extract": True,
            "native_async_loader": True,
            "loaded": loaded,
            "node_count": len(EXPECTED_NODES),
            "missing_nodes": missing,
            "output_port_count": len(result),
            "batch_counts": counts,
            "frontend_final_preview_controls": True,
            "status": "passed",
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
