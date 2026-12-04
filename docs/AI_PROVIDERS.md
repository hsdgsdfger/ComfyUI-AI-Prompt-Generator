# AI Provider 与模型 Adapter

## Provider 档案

在管理面板“AI / 适配器”新建并切换档案。每个档案包含：

- 稳定 ID 和显示名称；
- 启用状态、HTTP(S) Base URL、模型名；
- 超时、有限重试、最大 Token；
- 可选 API Key（Windows DPAPI 加密）。

未指定 Provider 的 AI 操作使用当前活动档案；主节点和 AI 节点也可显式指定 ID。禁用 AI 后不会在后台发请求。手动“真实连接测试”是唯一的主动例外：它只在点击时请求对应 `/models`。

连接结果分为 `success`、`authentication_error`、`http_error`、`timeout`、`connection_error` 和 `invalid_response`。测试不会把本地模拟结果显示为真实 Provider 成功。

## 密钥与备份

- 密钥由当前 Windows 用户的 DPAPI 保护，不能当作跨机器可移植明文。
- 不提供明文配置文件回退；发现明文密钥配置应删除并重新通过面板保存。
- API Key、Token、Base URL 不进入图片元数据；密钥不进入历史、日志、工作流或备份。
- 备份中的 `providers.json` 只含公开配置与“是否已配置密钥”布尔值。恢复后重新填写 API Key。

## AI 结果验收

AI 任务只接受结构化 JSON，支持剥离 Markdown 围栏和提取完整 JSON 对象。返回内容经过：

1. 任务 Schema 与稳定片段 ID 检查；
2. 正面/负面独立锁定集合差异检查；
3. 年龄与最终组合内容等级检查；
4. Adapter 再次转换；
5. 最终 Prompt Validator。

任一环节失败时返回原始本地条目并记录 AI operation，不冒充 AI 已成功。`required_success=true` 时则明确终止。

## 三种 Adapter

配置位于 `config/adapters/`，可在用户数据目录对应配置中扩展，不修改生成器核心代码。

| 模型 | 分隔/结构 | 权重与 LoRA | 长度 |
|---|---|---|---|
| Anima | 标签分隔，多角色 `BREAK` | 括号冒号权重；允许显式内联 LoRA | 默认 1200 字符 |
| Krea 2 | 自然语言组织 | 自然语言权重；不支持的语法不静默残留 | 依外部配置 |
| MOSS-Image | 结构化分隔与字段 | 按独立配置转换 | 依外部配置 |

**所有具体模型私有语法均标注“待验证”。** 插件验证的是 Adapter 转换契约和 ComfyUI 接口，不声称已经在 Anima、Krea 2 或 MOSS-Image 的每个私有版本上验证权重语义。

使用前请核对你实际模型的官方说明：标签顺序、权重符、`BREAK`、LoRA 内联和最大长度。未知语法应降级为普通文本或明确警告，不得把不支持的 `(tag:1.2)`、`<lora:...>` 等静默留在最终输出。
