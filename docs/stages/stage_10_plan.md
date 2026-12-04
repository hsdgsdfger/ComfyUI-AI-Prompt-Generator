# 阶段 10 执行计划：Attach Prompt Metadata

## 目标

无损透传单张量批次与展开 IMAGE 列表，严格校验数量、顺序和稳定 ID；输出脱敏 `PROMPT_METADATA`、通用 `metadata_json` 和保留原字段的 `extra_pnginfo`。

## 涉及文件

`metadata/attach.py`、`nodes/metadata_nodes.py`、`schemas/prompt_metadata.schema.json`、`security/redaction.py`、`tests/test_stage10.py`、`tests/real_comfyui_metadata_acceptance.py`。

## 风险

跨批次/重复/缺失静默匹配；修改 IMAGE 像素；原生 SaveImage 同批次字典共享被误称逐图独立；单条 JSON 被包成数组；敏感字段写入 PNG。

## 验收测试

- 张量与展开列表 identity、像素、顺序和索引保持。
- 原生 SaveImage 数组回读并明确共享边界。
- Rebatch + Crystools 逐图独立对象回读、单张、连续批次和并行隔离。
- 数量错配进入明确错误，密钥/Base URL/本地路径被排除。

## 完成后

进入阶段 11，以真实状态、日志、备份恢复和管理 API 承载持久化数据。
