"""主生成节点与原生列表/索引输出节点。"""

from __future__ import annotations

import json
import time
import uuid

from ..core.basic_generator import BasicGenerator
from ..core.overrides import settings_from_override
from ..ai.assistant import AIAssistantService
from ..history.memory import MemoryService, HistoryRepository
from ..monitoring.logging_service import LogService
from ..editing.service import EditingService
from ..version import GENERATION_PLAN_SCHEMA_VERSION
from ..server.runtime import get_runtime


class PromptGeneratorNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "generate"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "PROMPT_DATA", "GENERATION_PLAN", "STRING", "STRING")
    RETURN_NAMES = ("positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh", "prompt_data", "generation_plan", "status", "seed_info")
    OUTPUT_IS_LIST = (True, True, True, True, True, True, True, True)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "target_model": (["Anima", "Krea 2", "MOSS-Image"], {"default": "Anima"}),
                "work_mode": (["random", "specified", "ai_assisted", "hybrid"], {"default": "random"}),
                "batch_size": ("INT", {"default": 1, "min": 1, "max": 2000}),
                "seed_mode": (["fixed", "random"], {"default": "fixed"}),
                "master_seed": ("INT", {"default": 0, "min": 0, "max": 0x7FFFFFFFFFFFFFFF}),
                "randomness": (["Low", "Medium", "High"], {"default": "Medium"}),
                "pose_diversity": (["Low", "Medium", "High"], {"default": "High"}),
                "content_level": (["L0", "L1", "L2", "L3"], {"default": "L0"}),
                "level_ratios": ("STRING", {"default": "", "multiline": False, "placeholder": '{"L0":70,"L1":20,"L2":10}'}),
                "use_pose_memory": ("BOOLEAN", {"default": True}),
                "project_key": ("STRING", {"default": "default"}),
                "output_format": (["default", "danbooru", "natural_language", "hybrid", "custom"], {"default": "default"}),
                "custom_description": ("STRING", {"default": "", "multiline": True}),
                "exclusions": ("STRING", {"default": "", "multiline": True}),
                "preset_id": ("STRING", {"default": ""}),
                "character_ids": ("STRING", {"default": "char_generic"}),
                "draft_revision": ("INT", {"default": 0, "min": 0}),
                "instance_uuid": ("STRING", {"default": ""}),
            },
            "optional": {"override_config": ("OVERRIDE_CONFIG",), "pipeline_context": ("PIPELINE_CONTEXT",)},
            "hidden": {"unique_id": "UNIQUE_ID", "extra_pnginfo": "EXTRA_PNGINFO"},
        }

    @classmethod
    def IS_CHANGED(cls, **values):
        runtime = get_runtime()
        generator = BasicGenerator(runtime.data_root, runtime.database)
        if values.get("seed_mode") == "random":
            return f"random:{time.time_ns()}"
        return generator.changed_fingerprint(values)

    def generate(self, target_model, work_mode, batch_size, seed_mode, master_seed, randomness, pose_diversity, content_level, output_format, custom_description, exclusions, draft_revision, instance_uuid, level_ratios="", use_pose_memory=True, project_key="default", preset_id="", character_ids="char_generic", override_config=None, pipeline_context=None, unique_id="0", extra_pnginfo=None):
        workflow_id = "unsaved"
        if isinstance(extra_pnginfo, dict) and isinstance(extra_pnginfo.get("workflow"), dict):
            workflow_id = str(extra_pnginfo["workflow"].get("id") or "unsaved")
        settings = {
            "target_model": target_model, "work_mode": work_mode, "batch_size": batch_size,
            "seed_mode": seed_mode, "master_seed": master_seed, "randomness": randomness,
            "pose_diversity": pose_diversity, "content_level": content_level, "level_ratios": level_ratios, "use_pose_memory": use_pose_memory, "project_key": project_key,
            "output_format": output_format, "custom_description": custom_description,
            "exclusions": exclusions, "draft_revision": draft_revision,
            "preset_id": preset_id, "character_ids": [value.strip() for value in character_ids.split(",") if value.strip()],
            "workflow_id": workflow_id, "node_id": str(unique_id), "instance_uuid": instance_uuid,
        }
        settings = settings_from_override(settings, override_config)
        runtime = get_runtime()
        restored = False
        restore_items = None
        if draft_revision > 0:
            if not instance_uuid:
                raise ValueError("恢复草稿需要稳定的 instance_uuid")
            restore_items = EditingService(runtime.data_root, runtime.database).restore_latest(workflow_id, str(unique_id), instance_uuid)
            generation_id = restore_items[0]["generation_id"]
            batch_id = restore_items[0]["batch_id"]
        else:
            generation_id = f"gen_{uuid.uuid4()}"
            batch_id = f"batch_{uuid.uuid4()}"
        settings["generation_id"] = generation_id
        settings["batch_id"] = batch_id
        node_id = str(unique_id)
        runtime.update_session(workflow_id, node_id, generation_id, status="restoring" if restore_items is not None else "running", planned_count=len(restore_items) if restore_items is not None else batch_size, completed_count=0, error=None)
        settings["cancel_check"] = lambda: bool(runtime.session(workflow_id, node_id, generation_id).get("cancelled"))
        settings["progress_callback"] = lambda completed: runtime.update_session(workflow_id, node_id, generation_id, completed_count=completed)
        settings["item_success_callback"] = HistoryRepository(runtime.database).save
        logger = LogService(runtime.data_root)
        logger.log("INFO", "generation_started", {"workflow_id": workflow_id, "node_id": node_id, "generation_id": generation_id}, {"batch_size": batch_size})
        try:
            if restore_items is not None:
                items = restore_items
                restored = True
                plan = {"schema_version": GENERATION_PLAN_SCHEMA_VERSION, "generation_id": generation_id, "batch_id": batch_id, "workflow_id": workflow_id, "node_id": node_id, "master_seed": items[0]["master_seed"], "planned_count": len(items), "actual_count": len(items), "items": [{"item_id": item["item_id"], "item_index": item["item_index"], "seed": item["seed"], "content_level": item["content_level"], "state": item["state"], "revision": item["revision"]} for item in items], "restored_draft": True, "preview_reused": True, "preview_digest": items[0].get("generation_plan_digest", ""), "planned_level_counts": {}, "actual_level_counts": {}}
            else:
                items, plan = BasicGenerator(runtime.data_root, runtime.database).generate(settings)
                if work_mode in {"ai_assisted", "hybrid"}:
                    assistant = AIAssistantService(runtime.data_root)
                    items = [assistant.apply(item, "polish", custom_description, required_success=False) for item in items]
                MemoryService(runtime.database).poses.record_batch(items, project_key)
            runtime.update_session(workflow_id, node_id, generation_id, status="cancelled" if plan.get("cancelled") else ("partial_failure" if plan.get("failed_count") else "completed"), completed_count=len(items), failed_count=plan.get("failed_count", 0), error=None)
            logger.log("INFO", "generation_completed", {"workflow_id": workflow_id, "node_id": node_id, "generation_id": generation_id}, {"actual_count": len(items)})
        except Exception as error:
            runtime.update_session(workflow_id, node_id, generation_id, status="failed", error=str(error)[:500])
            logger.log("ERROR", "generation_failed", {"workflow_id": workflow_id, "node_id": node_id, "generation_id": generation_id}, {"error": str(error)[:500]})
            raise
        status = [("已恢复编辑草稿" if restored else "成功") if item["validation"]["passed"] else "校验失败" for item in items]
        seed_info = [json.dumps({"master_seed": item["master_seed"], "seed": item["seed"], "item_id": item["item_id"], "item_index": item["item_index"]}, ensure_ascii=False) for item in items]
        return (
            [item["positive_prompt_en"] for item in items], [item["positive_prompt_zh"] for item in items],
            [item["negative_prompt_en"] for item in items], [item["negative_prompt_zh"] for item in items],
            items, [plan for _ in items], status, seed_info,
        )


class PromptOutputNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "split"
    INPUT_IS_LIST = True
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "PROMPT_DATA", "GENERATION_PLAN")
    RETURN_NAMES = ("positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh", "prompt_data", "generation_plan")
    OUTPUT_IS_LIST = (True, True, True, True, True, False)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"prompt_data": ("PROMPT_DATA",), "generation_plan": ("GENERATION_PLAN",)}}

    def split(self, prompt_data, generation_plan):
        items = prompt_data if isinstance(prompt_data, list) else [prompt_data]
        return (
            [item["positive_prompt_en"] for item in items], [item["positive_prompt_zh"] for item in items],
            [item["negative_prompt_en"] for item in items], [item["negative_prompt_zh"] for item in items],
            items, generation_plan[0] if isinstance(generation_plan, list) else generation_plan,
        )


class PromptBatchItemNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "select"
    INPUT_IS_LIST = True
    RETURN_TYPES = ("PROMPT_DATA", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("prompt_data", "positive_prompt_en", "positive_prompt_zh", "negative_prompt_en", "negative_prompt_zh")
    OUTPUT_IS_LIST = (False, False, False, False, False)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"prompt_data": ("PROMPT_DATA",), "batch_index": ("INT", {"default": 0, "min": 0})}}

    def select(self, prompt_data, batch_index):
        items = prompt_data if isinstance(prompt_data, list) else [prompt_data]
        index = batch_index[0] if isinstance(batch_index, list) else batch_index
        if index >= len(items):
            raise IndexError(f"batch_index {index} 超出批次长度 {len(items)}")
        item = items[index]
        return (item, item["positive_prompt_en"], item["positive_prompt_zh"], item["negative_prompt_en"], item["negative_prompt_zh"])
