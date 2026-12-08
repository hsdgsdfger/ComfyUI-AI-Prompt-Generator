# ComfyUI AI Prompt Generator

本地优先、可完全离线运行的 ComfyUI 专业提示词生成器。包含整批场景/姿势规划、918 条审核词库、272 个姿势、61 个场景、角色与预设、三种模型 Adapter、双语文本、编辑锁定、历史记忆、可选 AI、状态日志、备份恢复和图像元数据载荷。

**插件不运行扩散模型，不修改 ComfyUI 核心，不要求联网，不安装重型 NLP 或本地大模型依赖。**

## 环境要求

- 已验证：Windows 11、ComfyUI v0.47.0、Python 3.13.12。
- Python 3.11 及以上；依赖仅为 ComfyUI 已有运行环境。
- NVIDIA GPU 不是插件依赖；本机 GPU 仅用于记录联调环境。
- 其他 ComfyUI 版本和操作系统未声称已验证。

## 安装

1. 将本目录完整复制到 `ComfyUI/custom_nodes/ComfyUI-AI-Prompt-Generator`。不要只复制 `nodes/` 或 `web/`，`resources/`、`config/`、`schemas/`、`locales/` 和 `server/` 都必须保留。
2. 重启 ComfyUI。无需执行额外 `pip install`。
3. 在添加节点菜单的“提示词生成器”分类中找到节点；主节点 `Prompt Generator｜提示词生成器` 上内置了“打开提示词工作台”按钮入口（也可双击主节点或右键菜单直达各功能页）。

Windows 开发者也可使用目录联接，避免复制后源码与安装副本不一致：

```powershell
New-Item -ItemType Junction `
  -Path "C:\path\to\ComfyUI\custom_nodes\ComfyUI-AI-Prompt-Generator" `
  -Target "D:\Apps\99_Data\ComfyUI_AI_Prompt"
```

请把两个路径替换成实际路径。更新插件前先用面板“数据管理”创建备份；不要删除用户数据目录。

## 最快使用方式

1. 添加 `Prompt Generator｜提示词生成器`。
2. 选择 `target_model`，设置 `batch_size`、`seed_mode` 和 `master_seed`。默认 `L0`、离线随机生成即可工作。
3. 将 `positive_prompt_en`、`negative_prompt_en` 接到你的模型提示词输入；中文输出可用于阅读与编辑。
4. 批量时直接使用列表输出，或用 `Prompt Batch Item｜批次条目提取` 按索引提取单条。
5. 需要查看规划时连接 `generation_plan`，需要溯源时连接 `prompt_data` 与 `Attach Prompt Metadata`。

主节点的 8 个列表输出与批次数量对齐。普通下游节点由 ComfyUI 逐项执行；需要一次接收完整列表的节点必须声明 `INPUT_IS_LIST=True`。

## 管理面板

面板包含八个实际功能页：

- **词库**：搜索、新增、编辑、启停、删除、导入预览/确认、JSON/CSV/TXT 导出。
- **角色 / 预设**：结构化 JSON 编辑、Schema 校验、复制、删除保护、导入导出。
- **编辑器**：整段与结构化编辑、四种锁定、类别/单条重生成、校验、AI 润色、持久化恢复。
- **历史**：搜索筛选、复用、覆盖修改、删除确认、脱敏导入导出。
- **AI / 适配器**：多 Provider 档案、切换、启停、DPAPI 密钥、真实 `/models` 连接测试、Adapter 核对提示。
- **状态日志**：真实会话数量/错误/取消、日志筛选和导出。
- **数据管理**：SQLite 健康、ZIP 备份与摘要校验、恢复前安全备份、日志和资源提示设置。

删除、覆盖导入和恢复均要求显式确认。旧工作流或旧面板的延迟响应会被隔离，不覆盖新视图。

## 编辑后同步到画布

1. 在编辑器完成修改并保存；服务端会持久化草稿并检查 `revision`。
2. 点击“同步到选中节点”，前端写入稳定 `instance_uuid` 并递增 `draft_revision`。
3. 下次显式运行节点时，非零 `draft_revision` 会恢复当前实例最新草稿批次，而不是重新随机。
4. 若要开始全新批次，把 `draft_revision` 改回 `0`。

“轻量批次预览”来自真实生成结果，并保存整批草稿。同步后恢复同一 `preview_digest` 的结果，不会为了预览和正式运行分别随机两次。参数变化后应重新生成预览。

## AI 是可选增强

默认离线模式不会发出 Provider 请求。只有启用 AI 模式或手动点击 AI/连接测试时才访问配置的 HTTP(S) 服务。

- 支持多个 OpenAI-compatible 档案、模型、Base URL、超时、重试和最大 Token。
- API Key 使用 Windows DPAPI 保存；明文不会写入工作流、历史、日志、备份或图片元数据。
- 备份仅保存脱敏 Provider 配置，**恢复备份后需要重新填写 API Key**。
- AI 返回经过 JSON Schema、锁定差异、Adapter 和最终 Validator 检查；失败回退本地结果。
- “真实连接测试”只在用户点击后请求 `/models`，不会用模拟响应显示成功。

详见 `docs/AI_PROVIDERS.md`。

## 图像元数据边界

`Attach Prompt Metadata` 不保存图片、不修改像素、不决定文件名。它校验 IMAGE 与 `PROMPT_DATA` 的 `batch_id / item_id / item_index` 对齐，输出：

- `PROMPT_METADATA`：供支持该接口的保存节点使用；
- `metadata_json`：逐条脱敏 JSON；
- `extra_pnginfo`：保留原字段并附加批次数组。

本机原生 `SaveImage` 已实测：一个 `[B,H,W,C]` 批次在一次调用中复用同一 `extra_pnginfo`，因此不能把普通端口宣称为“同批次逐图独立字典”。本项目提供两种经过真实 PNG 回读的路径：

- 原生多图张量批次：每张 PNG 含按 `item_index` 排序的完整批次数组，并保留原 workflow。
- 需要逐图独立条目时：用 `RebatchImages(batch_size=1)` 展开列表，将 `metadata_json` 接到兼容保存节点。本机已通过 Crystools `Save image with extra metadata` 实测；每张 PNG 的 `prompt_generator_data` 只描述当前条目，顶层 `item_id / item_index` 各自独立。

单张图片的 `metadata_json` 是对象，不是数组。真实单张、展开列表、并行隔离和数量错配测试见 `resources/reports/real_metadata_acceptance.json`。

## 数据与隐私

默认数据目录：

- ComfyUI 环境：`user/default/prompt_generator/`；
- 可用环境变量 `PROMPT_GENERATOR_DATA_DIR` 显式覆盖；
- 插件代码与用户数据分离，数据库使用 SQLite WAL、短事务和忙等待。

历史没有固定条数清理上限。日志默认保留 30 天，单文件默认上限 10 MiB，可在面板修改；日志清理不影响历史或姿势记忆。远程 API 默认禁用，仅本机使用。

## 文档

- `docs/INSTALL.md`：安装、升级、备份与卸载。
- `docs/NODES.md`：16 个节点及连接示例。
- `docs/AI_PROVIDERS.md`：Provider 与三模型 Adapter 核对。
- `docs/API.md`：管理 API、版本协商、安全限制。
- `docs/TROUBLESHOOTING.md`：常见错误与恢复步骤。
- `docs/PERFORMANCE.md`：真实性能、稳定性和资源阈值。
- `docs/GUI_ACCEPTANCE.md`：真实管理面板、原生 GUI 队列和草稿恢复证据。
- `resources/reports/real_metadata_acceptance.json`：单张、原生批次、逐图独立、并行和错配 PNG 回读。
- `FINAL_ACCEPTANCE.md`：最终验收矩阵、六类证据和未执行项。
- `KNOWN_LIMITATIONS.md`：明确边界与未声称能力。
- `COMFYUI_COMPATIBILITY.md`：真实接口原型和原生保存行为。
- `docs/stages/`：12 个阶段的计划/报告与测试证据。

## 测试

在 ComfyUI Python 环境中执行：

```powershell
python -m unittest discover -s "D:\Apps\99_Data\ComfyUI_AI_Prompt\tests" `
  -t "D:\Apps\99_Data\ComfyUI_AI_Prompt" -p "test_stage*.py" -v
node --check "D:\Apps\99_Data\ComfyUI_AI_Prompt\web\prompt_generator.js"
```

测试使用临时数据目录，不读取或清空正式历史。真实 GUI 联调结果和服务器日志分别记录在 `docs/GUI_ACCEPTANCE.md` 与 `resources/reports/comfy_test_server.log`。

真实 PNG 验收需先启动隔离的 ComfyUI，并安装用于替代路径验证的 Crystools：

```powershell
python tests/real_comfyui_metadata_acceptance.py `
  --base-url http://127.0.0.1:8189 `
  --output-dir "<隔离输出目录>" `
  --report resources/reports/real_metadata_acceptance.json
```

该脚本只运行 EmptyImage 和保存节点，不执行扩散模型。没有 Crystools 时，原生 SaveImage 批次数组路径仍可使用，但不得声称已验证逐图独立替代路径。

发布包通过 `python tools/build_release.py` 重建，输出 ZIP、逐文件清单和 `SHA256SUMS.txt`。
