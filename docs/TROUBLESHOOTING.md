# 故障排查

## 节点或管理面板没有出现

1. 确认插件目录直接包含 `__init__.py`，没有多套一层文件夹。
2. 完整保留 `web/`、`resources/`、`config/` 和 `schemas/`。
3. 重启 ComfyUI，而不是只刷新浏览器。
4. 请求 `/object_info/PromptGenerator` 和 `/extensions/comfyui-ai-prompt-generator/prompt_generator.js`。
5. 请求 `/api/prompt_gen/version`；若 404，检查启动日志是否有本插件的导入 Traceback。
6. 清理浏览器旧缓存后重新打开，避免新旧前端与 API 主版本混用。

本机联调发现 aiohttp `Application.router` 与真实 `PromptServer.instance.routes` 的注册接口不同，已同时支持 `UrlDispatcher.add_route` 和 `RouteTableDef.route(...)(handler)`，并有对应回归测试。

## 显示“API 主版本不兼容”

完整更新 Python 与 `web/prompt_generator.js`，不要只替换其中一个。后端 `version.py` 的 `SUPPORTED_API_MAJOR` 与前端 `API_VERSION` 必须属于同一主版本。

## 主节点没有结果或历史为空

主节点只写单次结果摘要；每次执行的完整文本、模型信息和 Seed 在 `PROMPT_DATA`、计划与历史中。通过“历史”搜索对应 `workflow_id / node_id / generation_id`。取消或单条失败时检查计划的 `failed_item_indexes`、`completed`、`cancelled` 和状态字段。

若恢复后看不到最新修改，确认 `instance_uuid` 与编辑器同步的一致，并把 `draft_revision` 设为大于 0；`0` 明确表示重新规划。

## Seed 相同但输出不同

检查插件版本、核心算法版本、模型 Adapter、词库版本、等级覆盖、姿势记忆、历史相似度偏好和输入快照。相同 `master_seed + item_index + grade` 在相同输入和资源状态下可复现；有意启用跨历史避开或修改资源后，不承诺结果不变。

## AI 连接失败

- `authentication_error`：检查 API Key 和 Provider 权限。
- `http_error`：检查 Base URL、模型名、配额和服务状态。
- `timeout`：检查超时设置与服务负载。
- `connection_error`：检查 HTTP(S) 地址、网络和服务是否启动。
- `invalid_response`：服务没有返回兼容 `/models` JSON，不是连接成功。

离线模式不应访问 Provider。关闭不需要的档案，并避免在工作流或日志中手动粘贴明文密钥。

## 恢复备份失败

不要反复覆盖原备份。检查 ZIP 是否完整、CRC 和 SHA-256 清单是否匹配，以及恢复前安全备份的位置。未来数据库版本、损坏 ZIP、摘要错误、磁盘写入失败都应明确拒绝；修复按钮不会把损坏数据报告为成功恢复。

恢复后 API Key 被有意清除，需要重新填写。不要从备份中寻找明文密钥。

## 词库导入没有词条

预览阶段会区分新增、冲突、非法、重复和近重复。确认编码为 UTF-8、格式在允许范围、分类有效，且导入数量与字段长度未超限制。近重复进入人工审核清单，不会假装通过自动校验。

## 数据库锁定或磁盘空间不足

写入采用短事务、WAL 和忙等待，但 SQLite 仍可能在高并发或磁盘故障时失败。保留错误日志，释放空间后重试当前操作；不要把 WAL/SHM 文件单独复制当作备份。使用面板在线备份。

## 其他插件报错

ComfyUI 启动日志可能包含其他插件的缺失依赖。请按模块路径区分来源；本项目不会安装或修改 Impact Pack、KJNodes、LoRA Manager 等其他插件，也不会为其缺失依赖标记本插件失败。
