# 阶段 8 完成报告

## 已实现

- OpenAI-compatible Provider：Base URL、模型、超时、最大 Token、0～3 次重试、启用开关。
- 本机/在线 HTTP 请求、取消检查、4 MiB 响应限制、错误分类与脱敏诊断。
- Markdown 围栏剥离、完整 JSON 块提取、非关键字段安全默认值、任务 Schema 严格校验。
- AI expand/polish/translate/semantic_check 与主节点 ai_assisted/hybrid 模式。
- 正负面分别进行锁定 ID 集合比对；锁定时任何文本、中文或权重改动都会回退。
- AI 结果再次执行 Adapter、内容等级与 Prompt Validator，保留结构化 Diff。
- 失败默认返回原始本地结果；`required_success` 可明确要求失败终止。
- Windows DPAPI 加密 API Key；配置文件和公开状态不保存/返回明文。
- 新增 `AI Prompt Assistant` 节点。

## 实测

使用本机临时端口上的真实 HTTP OpenAI-compatible 测试服务完成 6 项测试：结构化成功、锁定篡改回退、围栏 JSON、500 后重试、超时回退、禁用/必需成功、DPAPI 往返与明文 absence。

未连接外部在线 AI，也未发送任何用户数据；测试服务仅监听 127.0.0.1 临时端口。

## 缺陷与修复

初版将正面和负面保护 ID 使用同一集合，导致正面锁定 ID 在负面合并时被误判缺失。现已分别计算正面/负面保护 ID，并复验全部通过。
