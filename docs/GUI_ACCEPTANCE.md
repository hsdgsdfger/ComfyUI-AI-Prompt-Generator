# 真实 ComfyUI / GUI 验收记录

验收日期：2026-12-04。所有结果来自本机真实 `ComfyUI v0.47.0` 进程和内置 Chromium 页面，不使用静态 JS 检查或 Mock 代替本页结论。

## 环境与路由

- 地址：`http://127.0.0.1:8189`。
- Python 3.13.12；NVIDIA GeForce RTX 5070 Laptop GPU；插件数据、用户、输出和临时目录均与正式数据隔离。
- 项目通过目录联接挂载到真实 `custom_nodes`，未修改 ComfyUI 核心文件。
- 启动日志：`resources/reports/comfy_test_server.log`。
- `/api/prompt_gen/version`：HTTP 200，返回插件 2.0.0 / API 1.0.0。
- `/api/prompt_gen/health`：HTTP 200，SQLite `wal`、健康。
- `/extensions/comfyui-ai-prompt-generator/prompt_generator.js`：HTTP 200。
- 16 个生产节点均逐项在真实 `/object_info` 中存在；主节点的 8 个输出及 `OUTPUT_IS_LIST` 与源码一致。

### 联调中实际修复的问题

真实服务使用 `aiohttp.web.RouteTableDef`，而早期 API 测试使用 `Application.router`。已同时支持：

- `UrlDispatcher.add_route(method, path, handler)`；
- `RouteTableDef.route(method, path)(handler)`。

阶段 11 已加入 `RouteTableDef` 回归断言。最终日志中本插件正常导入，不再出现路由注册 Traceback。

## 管理面板实际检查

在浏览器中打开右下角“提示词生成器”，逐页读取到：

- 词库：918 条、内容 SHA-256 摘要、启停/编辑/删除/导入导出控件。
- 角色：`char_generic`、`char_lan_example`。
- 预设：`preset_cafe_portrait`。
- 编辑器：真实历史/草稿、整段与结构化编辑、锁定、局部重生成、校验、AI 和同步按钮。
- 历史：真实生成记录。
- AI / 适配器：Provider 档案、真实 `/models` 测试按钮，以及 Anima、Krea 2、MOSS-Image 的“待验证”说明。
- 状态日志：真实会话、日志级别筛选和导出。
- 数据管理：SQLite `healthy=true / result=ok / journal_mode=wal`。

通过“完整备份”按钮实际创建 `backup_20261204_113039_ebb9487c.zip`，大小 83.1 KiB，面板显示“完整”和“备份完成并通过校验”。

截图：`docs/evidence/gui_data_manager.png`。

## 原生 API 队列联调

示例：`examples/native_queue_prompt.json`。主节点生成 4 条，下游为 `ShowText|pysssss`、Logger 和 Status Monitor。

真实队列记录：`797efd2e-faf6-429d-b9dd-3108d23670f7`。

- 队列 `status_str=success`、`completed=true`。
- 正面提示词 4 条，场景、姿势、镜头和外观不同。
- Status Monitor JSON 4 条：`planned_count=4`、`actual_count=4`、`unique_pose_signatures=4`。
- Logger 返回“日志已写入”4 条。
- 无节点错误，未执行扩散模型。

## 真实 GUI 工作流联调

示例：`examples/gui_acceptance_workflow.json`。通过 ComfyUI“文件 → 打开”真实导入，画布显示 6 个节点和 5 条链接，再由 GUI 原生运行快捷键提交。

首次运行发现示例 Logger 的 `widgets_values` 少了一个已连线 `status` 控件占位，ComfyUI 原生校验拒绝该分支。修正示例后重新导入，成功记录为：

`2db248ad-db77-4400-8c19-b05f9f5548fb`

- 队列 `success`，输出节点 2、4、6 全部存在。
- 正面文本、Logger、Status Monitor 各 4 条。
- 画布直接显示 4 个“日志已写入”和 4 份真实计划 JSON。

截图：`docs/evidence/gui_status_logger.png`。

## 真实预览与草稿恢复

前端已修正为：即使已有历史，也始终显示“轻量批次预览”。

在编辑器设置 4 条并点击“生成真实批次预览并保存草稿”：

- 面板显示“已保存 4 / 4 条草稿”。
- `preview_digest=a06d67ff20ee67359238c9722bbeb3bdd303fae2716d4856c59ec26a4e9d43ed`。
- 4 个场景、4 个姿势签名、0 次结构复用、0 个阻断。
- 原始 `generation_id=gen_186ec18e-1f90-42ec-9512-ad0410836798`。
- 点击“同步到选中节点”后，通过 GUI 原生队列运行。

恢复队列记录：`5af2e37d-a9e5-4c97-8b19-4eefc8d7cf7f`。

验收结果：

- 队列 `success`；正面、Logger、Status Monitor 各 4 条。
- 输出顺序为 old town street、autumn harvest barn、modern kitchen、cozy bedroom，与预览保存的 4 条文本逐条一致。
- Status Monitor 中 `generation_id` 仍为预览原值，不是重新随机生成的新 ID。
- 恢复前后插件历史总数保持 16，未重复写历史。
- 截图：`docs/evidence/gui_draft_restore.png`。

## 控制台与外部依赖边界

浏览器存在来自 ComfyUI 前端和其他扩展的废弃 API、Three.js、资源 404 等警告/错误；未观察到以本项目扩展名标识的连接失败。上述环境警告不伪称为零控制台错误，也不修改其他插件。

未在本页声称：商业 Provider 已连接、三种模型私有语法已官方验证、扩散模型已生图、其他 ComfyUI 版本已兼容。Provider 的真实 HTTP 回环测试、单元测试、原生 PNG 回读和本页 GUI 证据分别记录，不互相替代。
