"""生产节点映射在对应领域模块中注册。"""

from .module_nodes import CharacterProfileNode, ModelAdapterNode, PromptPresetNode, VocabularyLoaderNode
from .monitor_nodes import LoggerNode, StatusMonitorNode
from .metadata_nodes import AttachPromptMetadataNode
from .ai_nodes import AIPromptAssistantNode
from .validator_nodes import PromptValidatorNode
from .editor_nodes import PromptEditorNode
from .spatial_nodes import PoseDiversityPlannerNode, PoseRandomizerNode, SceneContextNode
from .prompt_nodes import PromptBatchItemNode, PromptGeneratorNode, PromptOutputNode

NODE_CLASS_MAPPINGS: dict[str, type] = {
    "PromptGenerator": PromptGeneratorNode,
    "PromptOutput": PromptOutputNode,
    "PromptBatchItem": PromptBatchItemNode,
    "CharacterProfile": CharacterProfileNode,
    "PromptPreset": PromptPresetNode,
    "VocabularyLoader": VocabularyLoaderNode,
    "ModelAdapter": ModelAdapterNode,
    "SceneContext": SceneContextNode,
    "PoseRandomizer": PoseRandomizerNode,
    "PoseDiversityPlanner": PoseDiversityPlannerNode,
    "PromptEditor": PromptEditorNode,
    "PromptValidator": PromptValidatorNode,
    "AIPromptAssistant": AIPromptAssistantNode,
    "AttachPromptMetadata": AttachPromptMetadataNode,
    "StatusMonitor": StatusMonitorNode,
    "Logger": LoggerNode,
}
NODE_DISPLAY_NAME_MAPPINGS: dict[str, str] = {
    "PromptGenerator": "Prompt Generator｜提示词生成器",
    "PromptOutput": "Prompt Output｜提示词输出",
    "PromptBatchItem": "Prompt Batch Item｜批次条目提取",
    "CharacterProfile": "Character Profile｜角色模板",
    "PromptPreset": "Prompt Preset｜普通提示词预设",
    "VocabularyLoader": "Vocabulary Loader｜词库加载",
    "ModelAdapter": "Model Adapter｜模型格式适配",
    "SceneContext": "Scene Context｜场景上下文",
    "PoseRandomizer": "Pose Randomizer｜姿势生成",
    "PoseDiversityPlanner": "Pose Diversity Planner｜姿势多样性规划",
    "PromptEditor": "Prompt Editor｜提示词编辑器",
    "PromptValidator": "Prompt Validator｜提示词校验与压缩",
    "AIPromptAssistant": "AI Prompt Assistant｜可选 AI 助手",
    "AttachPromptMetadata": "Attach Prompt Metadata｜附加提示词元数据",
    "StatusMonitor": "Status Monitor｜真实状态监控",
    "Logger": "Logger｜运行日志",
}
