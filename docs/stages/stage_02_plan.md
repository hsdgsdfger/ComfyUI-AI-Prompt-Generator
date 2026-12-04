# 阶段 2：词库与模型适配器

## 开始前

- 目标：交付 800～1200 条有定义、中英释义、关系与治理字段的默认词库；构建去重/统计报告；实现三个独立 Adapter、版本合并和基础离线生成。
- 涉及文件：`tools/build_resources.py`、`vocabulary/`、`resources/vocabularies/`、`adapters/`、`config/adapters/`、`prompt/`、`core/`、`nodes/`、`tests/test_stage02.py`。
- 风险：机械凑数、同义词误判、用户禁用词被默认升级恢复、自然语言模型残留括号权重。
- 验收：分类下限和总数自动校验；重复/无效报告可复现；用户墓碑优先；三 Adapter 独立样例通过；无网络时生成正负面中英文与列表输出。

## 执行记录
