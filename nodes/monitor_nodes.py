"""真实状态监控与日志节点。"""

from __future__ import annotations

import json

from ..monitoring.logging_service import LogService
from ..server.runtime import get_runtime


class StatusMonitorNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "monitor"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("status", "status_json")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {}, "optional": {"status": ("STRING",), "generation_plan": ("GENERATION_PLAN",), "pipeline_context": ("PIPELINE_CONTEXT",)}}

    def monitor(self, status=None, generation_plan=None, pipeline_context=None):
        if status is None and generation_plan is None and pipeline_context is None:
            return ("未连接", json.dumps({"connected": False, "status": "unconnected"}, ensure_ascii=False))
        payload = {"connected": True, "input_status": status, "pipeline_connected": pipeline_context is not None}
        if generation_plan:
            payload.update({"generation_id": generation_plan.get("generation_id"), "planned_count": generation_plan.get("planned_count"), "actual_count": generation_plan.get("actual_count"), "diversity_statistics": generation_plan.get("diversity_statistics")})
        return (status or "模块已连接；已读取真实输入状态", json.dumps(payload, ensure_ascii=False))


class LoggerNode:
    CATEGORY = "提示词生成器"
    FUNCTION = "write"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("status", "log_write_status")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"status": ("STRING",), "level": (["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], {"default": "INFO"}), "event": ("STRING", {"default": "node_status"}), "workflow_id": ("STRING", {"default": "unsaved"}), "node_id": ("STRING", {"default": "0"}), "generation_id": ("STRING", {"default": ""})}}

    def write(self, status, level, event, workflow_id, node_id, generation_id):
        service = LogService(get_runtime().data_root)
        written = service.log(level, event, {"workflow_id": workflow_id, "node_id": node_id, "generation_id": generation_id}, {"status": status})
        return (status, "日志已写入" if written else "日志写入失败；主流程未中断")
