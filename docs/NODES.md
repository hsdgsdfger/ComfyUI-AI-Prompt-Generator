# 节点与连接示例

所有节点位于“提示词生成器”分类，底层类型名保持稳定英文，工作流不依赖中文显示名作为数据 Key。

## 核心生成

| 节点 | 用途 | 关键输出 |
|---|---|---|
| `PromptGenerator` | 整批离线规划、等级分配、Adapter、Validator、可选 AI | 中英文正负面、`PROMPT_DATA`、计划、状态、Seed |
| `PromptOutput` | 拆分结构化结果 | 双语文本与计划 |
| `PromptBatchItem` | 按 `item_index` 提取批次条目 | 单条 `PROMPT_DATA` 和文本 |
| `PromptEditor` | 显式加载当前节点实例的草稿 | 编辑后的 `PROMPT_DATA` |

主节点 `draft_revision=0` 表示新规划，非 0 表示恢复草稿。`instance_uuid` 用于隔离同名节点实例；`workflow_id + node_id + generation_id` 隔离运行会话。

## 资源与规划

| 节点 | 用途 |
|---|---|
| `CharacterProfile` | 身份锁定特征、可变特征、年龄状态和 LoRA 参考 |
| `PromptPreset` | 场景、服装、风格、排除和角色引用预设 |
| `VocabularyLoader` | 审核通过且启用的本地词条 |
| `ModelAdapter` | 外部模型格式、权重、分隔和压缩配置 |
| `SceneContext` | 动作、天气、道具和服装兼容场景 |
| `PoseRandomizer` | 单姿势与 Pose Signature |
| `PoseDiversityPlanner` | 整批场景、姿势、镜头、历史和相似度规划 |

规划在单条文本组装之前完成，不是独立随机 N 次。批次大于 100 时采用确定性候选轮换和有界相似度参考集，避免平方级比较。

## 校验、AI、元数据和状态

| 节点 | 用途 |
|---|---|
| `PromptValidator` | 结构、重复、冲突、模型语法、锁定、等级校验；压缩 Diff 恢复 |
| `AIPromptAssistant` | 可选扩写、润色、翻译、语义检查；失败回退 |
| `AttachPromptMetadata` | IMAGE 无损透传、对齐校验、白名单脱敏载荷 |
| `StatusMonitor` | 真实状态；未连接时返回“未连接” |
| `Logger` | 结构化日志事件，不让诊断失败阻断主流程 |

## 示例一：普通单条

```text
Prompt Generator.positive_prompt_en ──> 你的文本编码节点
Prompt Generator.negative_prompt_en ──> 你的负面文本编码节点
```

默认设置即可离线运行。中文输出用于阅读；英文自由文本在离线模式明确标记“未启用 AI，自定义文本未翻译”，不会伪装翻译完成。

## 示例二：批次逐项下游

```text
Prompt Generator.positive_prompt_en ──> 普通文本节点（由 ComfyUI 逐项执行）
Prompt Generator.prompt_data ─────────> Prompt Batch Item ──> Validator / 元数据节点
```

`OUTPUT_IS_LIST` 和 `INPUT_IS_LIST` 是不同机制。需要一次检查完整批次的本插件节点声明 `INPUT_IS_LIST=True`，避免执行器重复短列表末项而掩盖数量错配。

## 示例三：图像元数据

```text
上游 IMAGE ───────────────────────────────┐
Prompt Generator.prompt_data ─────────────┼─> Attach Prompt Metadata
Attach Prompt Metadata.image ─────────────┼─> Save Image
Attach Prompt Metadata.PROMPT_METADATA ───┴─> 支持该载荷的保存节点
```

原生 `SaveImage` 对同一批次复用 `extra_pnginfo`，所以原生多图路径写入按 `item_index` 排序的批次数组。需要每张 PNG 只含当前条目时，使用以下已实测路径：

```text
Empty Image ──> Rebatch Images（batch_size=1）──> Attach Prompt Metadata
Prompt Generator.prompt_data ───────────────────> Attach Prompt Metadata
Attach Prompt Metadata.metadata_json ───────────> Save image with extra metadata [Crystools].metadata_extra
Attach Prompt Metadata.images ──────────────────> 上述保存节点.image
```

真实回读证明每张 PNG 的当前 `item_id / item_index` 与 `prompt_generator_data` 一致。单张图片的 `metadata_json` 为对象；只有未展开的多图张量批次为数组。详见 `resources/reports/real_metadata_acceptance.json`。

## 示例四：预览、编辑与恢复

```text
管理面板生成真实预览 ──> 保存整批草稿 ──> 编辑/锁定/局部重生成
                                      └─> 同步节点 draft_revision ──> 显式运行恢复
```

锁定优先级高于随机和 AI。角色身份锁与用户锁直接冲突时明确报错，不静默覆盖。归档条目不进入重生成路径。
