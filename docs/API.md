# 管理 API

统一前缀：`/api/prompt_gen`。当前 API 版本：`1.0.0`。

请求应携带：

```http
Content-Type: application/json
X-Prompt-Gen-Version: 1.0.0
```

主版本不兼容返回 409；空请求体或超过 4 MiB 返回 413；非法 JSON、深度/字段/数组限制返回 400；本机单客户端默认 240 次/分钟，超限返回 429。远程访问默认禁用，必须显式设置 `allow_remote_api=true`，并自行承担内网暴露风险。

## 主要路由

| 方法与路径 | 功能 |
|---|---|
| `GET /version`、`GET /health` | 版本协商、数据库健康 |
| `POST /generate` | 真实离线生成；支持逐条历史保存和计划摘要 |
| `POST /validator` | 校验、修复、压缩恢复 |
| `POST /ai/assist` | AI 任务、锁定检查、最终校验和回退 |
| `GET/POST /vocabulary` | 查询、新增或修改词条 |
| `POST /vocabulary/enabled`、`/delete`、`/restore` | 启停、删除墓碑、显式恢复 |
| `GET /vocabulary/export` | JSON/CSV/TXT 导出 |
| `POST /vocabulary/import_preview`、`/import_commit` | 导入预览和确认提交 |
| `GET/POST /characters`、`GET/POST /presets` | 角色/预设管理 |
| `POST /characters|presets/copy|delete|restore|import_preview|import_commit` | 资源操作；实际路径分别使用资源名 |
| `GET /characters|presets/export` | 资源导出 |
| `POST /editor/create|list|load|edit|edit_text` | 草稿创建、读取和编辑 |
| `POST /editor/lock|unlock|regenerate|archive` | 锁定、局部重生成和归档 |
| `GET /history`、`POST /history/update|delete|reuse` | 历史搜索、覆盖、删除、复用 |
| `GET /history/export`、`POST /history/import_preview|import_commit` | 脱敏导出与预览导入 |
| `GET/POST /providers` | Provider 档案查询和保存 |
| `POST /providers/switch`、`/providers/test` | 切换活动档案、真实连接测试 |
| `GET /adapters` | Adapter 配置和待验证说明 |
| `GET /status/sessions`、`POST /status/cancel` | 真实会话与按隔离键取消 |
| `GET /logs`、`GET /logs/export` | 日志筛选、JSON/TXT 导出 |
| `GET/POST /settings` | 默认规划、资源提示、日志策略 |
| `GET /data/health`、`GET /data/backups` | 健康与备份列表 |
| `POST /data/backup|verify|restore|repair` | 备份、校验、确认恢复和修复 |

## 隔离与冲突

编辑器请求必须携带 `workflow_id`、`node_id`、`instance_uuid`、`generation_id`、`item_id` 和 `expected_revision`。服务端不仅检查 ID 格式，还验证草稿确实属于该会话。陈旧 revision 返回冲突，不采用最后写入者静默覆盖。

历史覆盖修改在 `BEGIN IMMEDIATE` 事务内重新读取并检查 revision。并发写使用短事务、唯一约束、WAL 和有限忙等待；WAL 本身不作为并发安全证明。

## 文件与隐私

恢复接口只接受用户数据 `backups/` 下的 `.zip`，规范化后校验父目录，拒绝任意路径。导入限制大小、格式、数组数量和 JSON 深度。API 不提供任意文件读取、命令执行或任意路径写入。

错误响应包含简明 `error` 和 `type`；内部错误详情只写本机脱敏日志。健康接口不返回用户绝对数据路径。
