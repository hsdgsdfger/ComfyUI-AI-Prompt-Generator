# 阶段 1 完成报告

## 变更清单

- 建立标准自定义节点入口、`WEB_DIRECTORY`、依赖清单与稳定版本常量。
- 实现 UTF-8 JSON/TXT 原子写入、Windows `PermissionError` 指数退避重试与路径边界校验。
- 实现用户数据目录初始化、SQLite WAL、忙等待、短事务、幂等迁移与迁移前备份。
- 建立 `prompt_data`、`generation_plan`、`prompt_metadata` Schema 和无第三方依赖校验器。
- 建立按 `workflow_id + node_id + generation_id` 隔离的会话基础设施与版本协商 API。
- 编写真实 ComfyUI 接口探针及 `COMFYUI_COMPATIBILITY.md`。

## 测试

- 命令：`ComfyUI/.venv/Scripts/python.exe -m unittest discover -s tests -t . -p "test_stage01.py" -v`
- 结果：通过 6 项，失败 0，未执行 0。
- 命令：`ComfyUI/.venv/Scripts/python.exe tests/prototypes/comfy_interface_probe.py <ComfyUI> resources/reports/comfy_interface_probe.json`
- 结果：`OUTPUT_IS_LIST`、`INPUT_IS_LIST`、下游循环、`IS_CHANGED`、隐藏输入、Web 注册和原生 PNG 探针均通过。

## 已知问题与限制

- 原生 `SaveImage` 同批次复用隐藏 `extra_pnginfo`，无法仅靠上游普通输出实现逐图独立元数据；采用兼容保存节点消费 `PROMPT_METADATA` 的方案。
- 本阶段仅建立生产节点注册骨架，领域节点从阶段 2 起逐阶段接入；未把骨架视为最终交付。

## 下一阶段

构建有效词库、版本合并与去重报告，完成三个外部配置化 Adapter 和基础随机双语正负面输出。
