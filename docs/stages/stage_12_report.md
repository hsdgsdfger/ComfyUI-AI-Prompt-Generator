# 阶段 12 验收报告

## 结果

阶段 12 的 14 项专项测试、最新 96 项全量回归、真实 ComfyUI GUI 工作流、原生队列、草稿恢复和真实 PNG 元数据矩阵均已执行。最终汇总以 `resources/reports/full_regression.log`、`docs/GUI_ACCEPTANCE.md` 和 `resources/reports/real_metadata_acceptance.json` 为准。

## 本阶段变更

- 优化 1000 条规划的有界候选/参考集；词库增加单实例快照缓存，写操作失效缓存。
- 修正生成回调深拷贝数据库锁的问题，增加真实进度、逐条历史保存、取消隔离和部分失败统计。
- 历史 revision 检查进入同一 `BEGIN IMMEDIATE` 事务；补齐多客户端编辑、80 条并发写入和回滚测试。
- API 使用线程执行离线生成，增加本机限制、频率限制、4 MiB 和 JSON 结构限制。
- Provider 增加多档案、切换、禁用、真实 `/models` 连接分类；备份仅含脱敏配置。
- 日志支持大小轮转、保留清理、模块和错误类型；前端增加工作流/view epoch 旧响应隔离。
- 增加始终可用的真实轻量批次预览、整批草稿、preview digest 同步与显式恢复。
- 增加 `locales/zh/main.json`、`locales/zh/nodeDefs.json`，覆盖 16 个生产节点。
- 真实路由同时支持 aiohttp `UrlDispatcher` 和 `RouteTableDef`，真实管理 API 已返回 200。
- 单条元数据 JSON 改为对象；补充 Rebatch + Crystools 的逐图独立 PNG 回读路径。
- 补齐中文 README、安装/卸载、节点连接、Provider/Adapter、API、故障排查、性能、已知限制、示例和验收矩阵。

## 自动化测试

```powershell
python -m unittest discover -s "<项目>\tests" -t "<项目>" -p "test_stage*.py" -v
node --check "<项目>\web\prompt_generator.js"
```

- 通过：96 项阶段 1～12 测试，0 失败、0 错误。
- 通过：阶段 11 真实 aiohttp 请求、真实 ZIP/SQLite 备份恢复和 RouteTableDef 回归。
- 通过：阶段 12 的并发、性能、故障、日志、Provider、预览、隔离和本地化 14 项。
- 通过：前端 Node.js `--check`。
- 未执行：商业外部 Provider 账号测试；其他 ComfyUI/OS 版本测试。未将这些标为通过。

## 性能与稳定性

原始测量见 `resources/reports/stage_12_benchmarks.json`，完整说明见 `docs/PERFORMANCE.md`。

一次完整基线：纯规划 100 条 1.7727 秒、1000 条 14.3092 秒；完整离线生成 1000 条 26.6377 秒，1000 个签名全唯一；1000 条历史检索 0.4474 秒；连续 12 轮 × 8 条为 3.9439 秒、进程句柄增量 0。测试重复运行会追加测量，报告不删除原始记录。

## 真实 GUI 与队列

- 真实 v0.47.0 中 16 个生产节点全部在 `/object_info` 存在。
- 八页管理面板均实际打开；默认词库、角色、预设、Adapter 和 SQLite 健康数据正确。
- 真实备份创建并通过面板校验。
- 原生 API 队列和 GUI 队列均成功输出 4 条文本、4 条 Logger 和 4 份状态 JSON。
- 真实预览保存 4 条草稿；同步后恢复相同文本和 generation ID，插件历史不重复增加。
- 证据：`docs/GUI_ACCEPTANCE.md`、`docs/evidence/`、`resources/reports/comfy_test_server.log`。

## 真实 PNG 与逐图独立

`tests/real_comfyui_metadata_acceptance.py` 最终返回 `status=passed`：

- 单张图片和单条 prompt_data。
- 原生 `[B,H,W,C]` 多图批次数组回读。
- Rebatch 展开后逐图独立条目回读。
- 两个并行工作流和连续新批次隔离。
- 数量错配的原生队列预期错误。

原生 SaveImage 的同批次字典共享限制仍如实保留；Crystools 兼容保存路径已验证每张 PNG 只描述当前条目，不再列为未执行替代方案。

## 已知问题与边界

- 三种模型的私有权重/LoRA/BREAK 语法仍需按具体官方版本核对；Adapter 转换契约通过不等于模型私有语义已验证。
- 商业 Provider、其他操作系统、其他 ComfyUI 版本和 WebP/JPEG 未执行。
- 浏览器控制台存在 ComfyUI 与其他扩展的环境警告/资源错误；未伪称全局零错误，也未修改其他插件。
- 本项目不运行扩散模型，真实图像由 EmptyImage 构造，仅用于元数据链路验收。

## 下一阶段

无新的开发阶段。交付后维护重点是目标 ComfyUI 新版本接口复验、第三方保存节点兼容复验和用户实际模型 Adapter 核对。
