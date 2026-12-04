# 阶段 1：接口勘察与项目骨架

## 开始前

- 目标：核验本机 ComfyUI 真实接口；建立项目骨架、UTF-8 原子读写、SQLite 迁移、版本化 Schema、前后端版本协商。
- 涉及文件：`__init__.py`、`version.py`、`storage/`、`models/`、`schemas/`、`server/`、`nodes/`、`web/`、`tests/prototypes/`。
- 风险：把 Python 列表与 IMAGE 批次混同；错误假设上游可动态传递隐藏 `extra_pnginfo`；Windows 文件占用；模块级会话串用。
- 验收：真实 v0.47.0 接口探针通过；迁移可重复执行；读写显式 UTF-8；API 主版本协商可用；后续功能不依赖在线 AI。

## 执行记录

开发工具已定位为 VS Code 1.142.0；Comfy Desktop 1.2.3；实际 ComfyUI 为 v0.47.0，提交 `4ff9e8438fef74e5953a852e9ce22b738f0c837a`，Python 3.13.12。
