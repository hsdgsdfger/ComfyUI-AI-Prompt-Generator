# 阶段 11 执行计划：状态、日志与数据管理

## 目标

实现真实会话状态、结构化日志、健康检查、SQLite 在线备份/校验/恢复，以及版本化管理 API 和八页中文 Web 面板。

## 涉及文件

`monitoring/logging_service.py`、`nodes/monitor_nodes.py`、`storage/data_manager.py`、`server/api.py`、`server/runtime.py`、`web/prompt_generator.js`、`tests/test_stage11.py`。

## 风险

Mock 路由与真实 PromptServer 类型不同；备份泄露密钥；恢复覆盖前无安全备份；取消跨会话；旧响应覆盖新页面；删除/导入无确认。

## 验收测试

- 真实 aiohttp 请求验证版本协商、生成、编辑、历史、日志和设置。
- 同时支持 UrlDispatcher 与 RouteTableDef，真实 ComfyUI 路由返回 200。
- ZIP CRC/SHA-256、SQLite quick_check、恢复前安全备份和显式确认通过。
- 前端八页具有真实调用，Node 语法检查通过。

## 完成后

进入阶段 12，执行真实 GUI、PNG、并发、性能、稳定性和最终中文交付。
