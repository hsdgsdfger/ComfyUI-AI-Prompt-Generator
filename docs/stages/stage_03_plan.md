# 阶段 3：角色预设与锁定优先级

## 开始前

- 目标：实现独立角色模板、普通预设、稳定引用、多角色关系与空间检查、身份锁定和冲突优先级。
- 涉及文件：`characters/`、`presets/`、`resources/characters/`、`resources/presets/`、`core/priority.py`、`core/characters.py`、`nodes/module_nodes.py`。
- 风险：随机或 AI 覆盖身份特征；LoRA 文本污染自然语言模型；多角色属性串色；删除角色后预设静默失效。
- 验收：身份特征优先于随机/AI；用户锁定与身份锁定冲突显式报错；多角色服装/姿势独立；LoRA 默认仅入结构数据；缺失角色引用有明确警告。

## 执行记录
