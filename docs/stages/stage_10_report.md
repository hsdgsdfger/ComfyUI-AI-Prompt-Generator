# 阶段 10 完成报告

## 已实现

- 独立 `Attach Prompt Metadata` 节点，只准备、脱敏、关联和传递元数据，不保存图片。
- IMAGE 对象与像素原样透传；支持单批次 `[B,H,W,C]` 和展开 `list[IMAGE]`。
- 强制校验 batch_id、item_id、item_index、数量和连续性，拒绝跨批次、重复和缺失。
- `PROMPT_METADATA` 与通用 `metadata_json` 输出；单批次采用外层单元素包装以对齐原生列表执行。
- 强脱敏白名单过滤 generation_settings，清除密钥、Token、Base URL、内网地址和本地路径。
- 保留原生 prompt/workflow，并注入按 item_index 排序的 `prompt_generator_data` 数组。

## 真实验收

5 项专项测试全部通过：

- 张量对象 identity 与像素完全一致；展开列表每项 identity 一致。
- 数量、重复、缺失和跨批次错误均明确抛出。
- 单子集条目保留原 item_index。
- 使用本机 ComfyUI v0.47.0 原生 `SaveImage` 真实写出两张 PNG，逐张回读均得到 item_index 0/1 的完整数组及原 workflow。
- API Key、Base URL 和本地绝对路径未进入元数据 JSON。

原生 SaveImage 的同批次字典共享限制没有伪称为逐图独立字典；展开形态提供逐条 JSON，单张量批次提供可索引数组。

## 阶段 12 补充：真实队列与逐图独立回读

新增 `tests/real_comfyui_metadata_acceptance.py`，在真实 8189 ComfyUI 原生队列中使用 `EmptyImage`，不执行扩散模型。`resources/reports/real_metadata_acceptance.json` 的最终状态为 `passed`：

- 单张 IMAGE + 单条提示词：PNG 回读到独立当前条目对象。
- 两张 `[B,H,W,C]` + 原生 SaveImage：两张 PNG 均保留完整二条目数组和原生 workflow，明确记录 `native_per_image_independence=false`。
- `RebatchImages(batch_size=1)` 展开列表 + Crystools `Save image with extra metadata`：两张 PNG 分别具有不同的顶层 `item_id / item_index`，`prompt_generator_data` 只描述当前条目且正面文本一致。
- 两个并行工作流：4 张 PNG 均独立，两个 `batch_id` 集合不相交，workflow 与自定义原生字段均保留。
- 数量错配：原生队列进入预期 `error`，明确报告图片与 prompt_data 数量不一致，没有静默截断。

单条目 `metadata_json` 已修正为 JSON 对象；只有未展开的多图张量批次使用数组。兼容保存节点方案已真实验证，不再只是连接建议。

测试命令：

```powershell
python tests/real_comfyui_metadata_acceptance.py `
  --base-url http://127.0.0.1:8189 `
  --output-dir "<隔离的 ComfyUI 输出目录>" `
  --report resources/reports/real_metadata_acceptance.json
```
