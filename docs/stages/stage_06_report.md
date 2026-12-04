# 阶段 6 完成报告

## 已实现

- SQLite 草稿按 `workflow_id + node_id + instance_uuid + item_id` 隔离，并校验 `generation_id`。
- 条目状态机覆盖 planned/generating/generated/edited/locked/validation_failed/failed/cancelled/archived。
- 每次转换记录操作者、原因、时间、前后状态和修订号。
- 整条、角色、类别、词条四种锁均由后端重新计算值摘要并强制检查。
- 手动结构化编辑、整段文本编辑、类别重生成、单条重生成、归档与显式解锁。
- 旧 revision 请求明确返回冲突，不采用最后写入者覆盖。
- 单条重生成保留 item_id、generation_id、item_index 和同批其他条目。
- 新增 `Prompt Editor` 节点，与前端/API 共用 `EditingService`。

## 实测

8 项专项测试全部通过：草稿恢复、转换审计、陈旧修订冲突、类别锁、词条锁、整条锁、角色锁、单条隔离、校验失败、归档和跨工作流/实例隔离。

## 缺陷与修复

- 已归档条目最初仍可能进入重生成路径，现已在类别和单条重生成入口强制拒绝。
- 类别锁比较改为按稳定 ID 排序后摘要，避免仅列表顺序变化造成误报。
- 一条测试错误假设 Anima 权重 1.0 必须输出括号；已修正测试断言为实际配置规则，未改动正确 Adapter。
