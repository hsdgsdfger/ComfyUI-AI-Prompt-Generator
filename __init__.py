"""ComfyUI AI Prompt Generator 标准自定义节点入口。"""

from .server.api import register_routes
from .server.runtime import get_runtime

WEB_DIRECTORY = "./web"

get_runtime()
register_routes()

from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS  # noqa: E402

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
