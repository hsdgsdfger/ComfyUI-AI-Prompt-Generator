# 阶段 9 执行计划：历史与长期姿势记忆

## 目标

每条结果自动保存稳定 ID、批次、Seed、资源版本和完整提示词；支持搜索、复用、显式覆盖、删除确认、脱敏导入导出和项目级姿势记忆。

## 涉及文件

`history/memory.py`、`storage/database.py`、`core/planner.py`、`nodes/prompt_nodes.py`、`server/api.py`、`tests/test_stage09.py`。

## 风险

固定历史上限导致旧数据丢失；复用沿用旧 ID；并发覆盖；跨项目记忆串扰；导出泄露 Provider 或本地路径。

## 验收测试

- 主节点自动保存且 8 个列表端口数量对齐。
- 搜索筛选、删除确认、revision 覆盖、复用新 ID 均通过。
- 导入先预览后确认，导出脱敏。
- 姿势记忆按项目隔离并被后续规划使用。

## 完成后

进入阶段 10，将结构化历史条目与 IMAGE 批次严格关联。
