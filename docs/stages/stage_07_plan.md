# 阶段 7 执行计划：Validator、压缩与双语输出

## 目标

对结构、冲突、最终内容等级、模型语法、长度和锁定进行二次校验；提供可恢复 Diff 的压缩，确保中英文输出语义来源明确。

## 涉及文件

`validation/validator.py`、`validation/diff.py`、`config/validation_rules.json`、`nodes/validator_nodes.py`、`core/basic_generator.py`、`tests/test_stage07.py`。

## 风险

只验证编辑前文本；压缩删除锁定；正负面冲突被静默交换；离线自由英文被伪装成已翻译；Adapter 不支持语法残留。

## 验收测试

- 主生成管线执行最终 Validator，重复、冲突和不兼容服装可修复并复验。
- 压缩保留锁定、记录删除/替换 Diff，可恢复。
- 各 Adapter 二次转换与无效语法检查通过。
- 未启用 AI 的自由英文明确标记未翻译。

## 完成后

进入阶段 8，以相同 Schema、锁定和最终校验约束可选 AI。
