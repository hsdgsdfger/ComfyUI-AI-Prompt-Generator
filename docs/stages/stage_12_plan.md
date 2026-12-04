# 阶段 12 执行计划：压测、真实联调与最终交付

## 目标

完成 100/1000 纯规划与完整生成、数据库检索、连续运行和资源泄漏检查；补齐并发、安全、预览恢复、日志轮转、本地化；执行真实 GUI、原生队列、逐图 PNG 回读、96 项回归、中文文档和安装包。

## 涉及文件

`core/planner.py`、`core/basic_generator.py`、`vocabulary/repository.py`、`history/memory.py`、`server/api.py`、`web/prompt_generator.js`、`metadata/attach.py`、`tests/test_stage12.py`、`tests/real_comfyui_metadata_acceptance.py`、`docs/`、`resources/reports/`。

## 风险

用 Mock 冒充 GUI；性能数字编造；缓存导致词条更新不可见；深拷贝回调复制数据库锁；真实路由类型差异；批次数组冒充逐图独立；安装包夹带用户数据或密钥。

## 验收测试

- 14 项阶段 12 专项和最新 96 项全量回归通过。
- 真实 ComfyUI v0.47.0 的 16 节点、API、八页面板、原生队列、预览同步和草稿恢复通过。
- 单张、原生张量批次、展开逐图独立、并行和错配 PNG 矩阵通过。
- 性能原始 JSON、服务器日志、截图、中文文档、已知限制和验收矩阵齐全。

## 完成后

冻结代码，生成不含用户数据的 ZIP 与 SHA-256 清单；所有未执行项在最终报告明确标注。
