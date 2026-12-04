# 阶段 8 执行计划：可选 AI Provider 与回退

## 目标

实现 OpenAI-compatible 多档案 Provider、DPAPI 密钥、结构化 AI 任务、有限重试/超时、锁定差异检查和失败回退；基础生成保持完全离线。

## 涉及文件

`ai/provider.py`、`ai/assistant.py`、`nodes/ai_nodes.py`、`security/secrets.py`、`security/redaction.py`、`server/api.py`、`tests/test_stage08.py`。

## 风险

误发网络请求；明文密钥落盘；AI 返回围栏/非 JSON；锁定被润色篡改；连接成功由 Mock 冒充；超时无限等待。

## 验收测试

- 禁用 Provider 和 `required_success` 的失败行为明确。
- DPAPI 配置无明文密钥，日志与备份脱敏。
- 真实回环 HTTP 服务验证重试、超时、结构化 JSON 和锁定保持。
- 篡改结果回退本地条目，关键任务按配置失败。

## 完成后

进入阶段 9，持久化历史、复用和跨批次姿势记忆。
