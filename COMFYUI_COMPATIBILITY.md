# ComfyUI 兼容性核验

## 目标环境

- 核验日期：2026-12-04。
- 系统：Windows 11，NVIDIA GeForce RTX 5070 Laptop GPU（仅记录环境，不作为插件依赖）。
- ComfyUI：v0.47.0，源码提交 `4ff9e8438fef74e5953a852e9ce22b738f0c837a`。
- 本机路径：`E:\Game\ComfyUI-Installs\Anima模型\ComfyUI`。
- Python：3.13.12；torch 2.12.1+cu130；numpy 2.5.4；Pillow 13.0.0；aiohttp 3.14.5。
- 开发工具：VS Code 1.142.0；Git 2.56.0；Node.js 22.23.2。
- 证据：`resources/reports/comfy_interface_probe.json`，探针源码为 `tests/prototypes/comfy_interface_probe.py`。

## 源码依据

- `execution.py:252-350`：`INPUT_IS_LIST`、逐项执行、较短输入重复末项、`OUTPUT_IS_LIST` 合并规则。
- `execution.py:65-106`：`IS_CHANGED` 的调用与缓存指纹记录。
- `execution.py:215-234`：V1 隐藏 `PROMPT`、`EXTRA_PNGINFO`、`UNIQUE_ID` 注入。
- `nodes.py:2255-2314`：自定义节点加载、`WEB_DIRECTORY` 与 `NODE_CLASS_MAPPINGS` 注册。
- `nodes.py:1676-1728`：原生 `SaveImage` 在批次循环外取得 `extra_pnginfo`，随后对每张图片复用。

## 最小原型实测

| 机制 | 实测行为 | 结果 |
|---|---|---|
| `OUTPUT_IS_LIST` | 两次调用分别返回两个列表元素，列表型端口合并为 4 项；非列表端口保留两次调用结果 | 通过 |
| 下游未声明 `INPUT_IS_LIST` | 长度为 2 的列表触发两次调用，每次收到一个标量 | 通过 |
| `INPUT_IS_LIST=True` | 节点仅调用一次，收到完整长度为 2 的列表 | 通过 |
| 隐藏输入 | `prompt`、`extra_pnginfo`、`unique_id` 均以单元素输入列表进入 V1 映射层 | 通过 |
| `IS_CHANGED` | 固定模式返回稳定指纹；随机模式在新执行上下文中返回不同指纹 | 通过 |
| Web Extension | 独立临时自定义节点经 `load_custom_node` 加载，`WEB_DIRECTORY` 被真实注册 | 通过 |
| 原生 `SaveImage` | 两张 `[B,H,W,C]` 图片实际保存并回读到原生 `workflow` 字段 | 通过 |
| 原生逐图独立元数据 | 同一批次的两个 PNG 获得完全相同的 `prompt_generator_data` 数组 | 不支持逐图独立值 |

## 关键设计结论

1. Python `list[IMAGE]`、单批次张量 `[B,H,W,C]` 与 ComfyUI 列表执行是三种不同语义，插件分别校验。
2. `Prompt Generator` 对文本和结构化结果使用 `OUTPUT_IS_LIST`；`Attach Prompt Metadata` 使用 `INPUT_IS_LIST=True` 自行核对完整输入，避免执行器“短列表重复末项”掩盖数量错配。
3. 普通 `PROMPT_METADATA` 输出端口与原生 `SaveImage` 的隐藏 `EXTRA_PNGINFO` 不是同一接口。目标版本中，上游普通输出无法在运行期间可靠改写下游隐藏输入。
4. 不修改 ComfyUI 原文件，不使用 monkey patch 或全局共享字典。逐图元数据通过 `PROMPT_METADATA` / `metadata_json` 交给声明支持该接口的保存节点；第三方保存节点应声明 `INPUT_IS_LIST=True`，逐项校验 `item_id` 后分别写入。
5. 若必须保留原生 `SaveImage`，可以把整个批次数组及唯一条目索引写入同一 `extra_pnginfo`，但这不满足“每张 PNG 只描述当前条目”的默认目标，因此本项目不将其宣称为逐图独立元数据方案。

## 验证边界

- 已完成：目标版本源码核验、执行器最小原型、隐藏输入原型、Web 注册原型、原生 PNG 写入与回读探针。
- 已完成：本插件真实 GUI 加载、画布连接、列表下游、原生队列与草稿恢复联调，见 `docs/GUI_ACCEPTANCE.md`。
- 已完成：兼容保存节点的逐图 PNG 回读，见 `resources/reports/real_metadata_acceptance.json`。
- 未声称：其他 ComfyUI 版本、WebP/JPEG 保存、扩散模型生图、其他操作系统的兼容性。

## 2026-12-04 真实服务与逐图独立补充

真实 v0.47.0 服务中，管理路由必须兼容 `PromptServer.instance.routes` 的 `RouteTableDef.route(method, path)(handler)`；不能只对测试用 `Application.router.add_route` 编码。两种接口均有自动化回归，真实 `/api/prompt_gen/version` 已返回 200。

使用真实 `EmptyImage`、`RebatchImages`、本插件 `AttachPromptMetadata` 和 Crystools `Save image with extra metadata` 完成原生队列 PNG 回读：

- 单条目 `metadata_json` 输出 JSON 对象；多图未展开张量批次输出数组。
- 展开列表中的每张 PNG 均含当前条目对象、独立 `item_id / item_index`、正确正面文本和原 workflow。
- 两个并行工作流的 `batch_id` 不共享，自定义原生字段保留。
- 数量错配由原生队列明确报错。
