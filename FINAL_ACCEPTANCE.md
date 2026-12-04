# 最终验收矩阵与交付报告

版本：2.0.0。验收日期：2026-12-04。需求来源为项目根目录原始 Spec，未修改。

## 补充验收矩阵

状态仅使用“通过 / 失败 / 未执行 / 不适用”。每个“通过”均有对应测试或真实证据。

| 验收领域 | 状态 | 证据与边界 |
|---|---|---|
| 条目生命周期 | 通过 | 阶段 6/11/12 覆盖状态转换、持久化编辑、整批新 ID、单条/类别重生成、四种锁定、revision 冲突和归档；真实 GUI 预览同步恢复见 `docs/GUI_ACCEPTANCE.md`。 |
| 并发隔离 | 通过 | 阶段 12 覆盖多工作流、多节点、同节点连续执行、两客户端编辑、取消隔离、旧响应隔离；真实两个并行元数据工作流 batch_id 不相交。 |
| 列表与批次 | 通过 | 接口原型验证 `OUTPUT_IS_LIST`、`INPUT_IS_LIST`、MapNodeOverList；真实 GUI/API 队列的文本、Logger、Status 各 4 条；IMAGE 张量与展开列表见真实 PNG 报告。 |
| 元数据写入 | 通过 | 原生隐藏输入和原字段保留；原生多图 PNG 使用批次数组并明确非逐图独立；Rebatch + Crystools 路径逐张回读到独立 item_id/item_index 和当前条目，见 `resources/reports/real_metadata_acceptance.json`。 |
| 词库治理 | 通过 | 918 条、0 精确重复、0 无效条目；质量字段、近重复人工审核、禁用保护、墓碑、版本升级和恢复测试见阶段 2 与 `resources/reports/vocabulary_*`。 |
| 安全 | 通过 | 内容组合判级、未成年硬限制、锁定优先、API 本机/频率/深度/大小限制、路径校验、导入确认、DPAPI、日志/历史/备份/PNG 脱敏均有专项测试。 |
| 资源管理 | 通过 | 1000 条生成与检索、取消、部分失败、损坏备份、模拟磁盘不足、未来 Schema、事务回滚、连续 12 轮、句柄增量 0；原始数据在阶段 12 benchmarks。 |
| 可复现性 | 通过 | Seed 派生、固定 Seed 复现、算法/插件/Adapter/词库版本与摘要、比例分配和参数变化重新规划均有测试；恢复预览保持 generation ID。 |
| Adapter | 通过 | Anima、Krea 2、MOSS-Image 独立配置与测试覆盖权重、分隔、长度、负面和非法语法；具体模型私有语义仍列“未执行”，不以契约测试替代。 |
| 批次预览 | 通过 | 预览来自真实生成并保存整批草稿；阶段 12 检查 digest、参数变化重规划；真实 GUI 恢复文本逐条一致且不重复写历史。 |

## 六类证据严格区分

| 证据类型 | 状态 | 实际内容 |
|---|---|---|
| 单元测试 | 通过 | 最新 `resources/reports/full_regression.log`：96 项，OK。 |
| Mock / 回环集成测试 | 通过 | aiohttp 临时应用、受控 Provider 回环 HTTP、故障注入；这些结果不冒充真实 GUI 或商业 Provider。 |
| 目标 ComfyUI 接口原型 | 通过 | v0.47.0 的隐藏输入、列表执行、IS_CHANGED、原生 SaveImage 和 RouteTableDef；见 `COMFYUI_COMPATIBILITY.md`。 |
| 真实 GUI 工作流 | 通过 | 八页面板、6 节点/5 链接示例、原生 GUI 队列、Logger/Status、预览与草稿恢复；见 `docs/GUI_ACCEPTANCE.md` 和截图。 |
| 图片实际保存及回读 | 通过 | 原生 SaveImage 数组与 Crystools 逐图独立两条路径；单张、展开、并行、连续和错配见真实 PNG JSON 报告。 |
| 长期稳定性和性能 | 通过 | 100/1000 规划、1000 完整生成、千条历史、连续多轮、内存和句柄测量；见 `docs/PERFORMANCE.md` 与原始 JSON。 |

## 最终交付清单

| 交付物 | 状态 | 位置 |
|---|---|---|
| 可安装插件源码（web/server/locales） | 通过 | 项目根目录及发布 ZIP |
| 中文安装、使用、节点、Provider/Adapter、API、故障排查 | 通过 | `README.md`、`docs/`、`examples/` |
| 918 词条、272 姿势、61 场景与校验报告 | 通过 | `resources/` |
| 三个独立 Adapter 和外部规则 | 通过 | `adapters/`、`config/adapters/` |
| 元数据载荷、双形态透传、白名单脱敏 | 通过 | `metadata/`、`nodes/metadata_nodes.py` |
| SQLite 初始化、迁移、备份恢复 | 通过 | `storage/`、`server/` |
| 自动化、性能、稳定性、真实 GUI/PNG 证据和已知限制 | 通过 | `tests/`、`resources/reports/`、`docs/`、`KNOWN_LIMITATIONS.md` |
| 可安装 ZIP、文件清单、SHA-256 | 通过 | `release/` |

## 未执行或不适用项

| 项目 | 状态 | 原因与影响 |
|---|---|---|
| 商业外部 Provider 账号 | 未执行 | 未提供用户账号/密钥；离线功能不受影响，真实 `/models` 回环连接分类已测试。 |
| Anima/Krea 2/MOSS-Image 私有语法的官方版本实测 | 未执行 | 需要对应模型官方语法与目标版本；当前仅声明 Adapter 转换契约通过，面板与文档标注待验证。 |
| 其他 OS、其他 ComfyUI 版本 | 未执行 | 本次真实环境仅为 Windows 11 / v0.47.0；不自动外推兼容性。 |
| WebP/JPEG 元数据 | 未执行 | 本轮真实回读格式为 PNG。 |
| 扩散模型生图与图库/修图 | 不适用 | 明确超出插件职责；测试图像由 EmptyImage 构造，不宣称模型画质或模型生成结果。 |

## 验收红线结论

基础生成完全离线；中英文正负面、整体批次规划、角色身份锁、最终组合判级、用户锁定、稳定英文 Key、真实 Adapter、ComfyUI 列表下游、IS_CHANGED 同步、八页重交互面板、持久化历史、元数据载荷和逐图独立替代路径均有实际实现和证据。未引入重型 NLP、未修改 ComfyUI 核心、未实现扩散模型/图库/修图，也未用 TODO、空函数或静态检查冒充功能。

发布包只包含源码、默认资源、测试、示例、文档和验收证据，不包含用户数据库、备份、API Key、Token、缓存或虚拟环境。
