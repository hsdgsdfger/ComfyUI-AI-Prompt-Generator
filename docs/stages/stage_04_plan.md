# 阶段 4：场景姿势与批次规划

## 开始前

- 目标：构建至少 50 个场景、200 个完整姿势；实现硬/软/创意例外兼容、Pose Signature、加权结构相似度、N/A 修正与批次整体规划。
- 涉及文件：`tools/build_spatial_resources.py`、`tools/scene_source.tsv`、`scenes/`、`poses/`、`core/planner.py`、`nodes/spatial_nodes.py`。
- 风险：仅换衣服/背景制造表面多样性；近距离镜头把双方 N/A 算作相似；大批量重复完整结构；场景与天气/动作硬冲突。
- 验收：场景与姿势数量/字段通过；8/16/32/50/100 批次整体规划；1000 组场景兼容测试；相似度范围正确且 N/A 不计命中；规划先于单条文本生成。

## 执行记录
