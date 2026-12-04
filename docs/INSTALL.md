# 安装、升级与卸载

## 标准安装

1. 关闭 ComfyUI。
2. 把整个项目目录复制为 `ComfyUI/custom_nodes/ComfyUI-AI-Prompt-Generator`。
3. 确认目录下直接存在 `__init__.py`、`web/prompt_generator.js`、`resources/vocabularies/default.json` 和 `server/api.py`，不要多套一层同名目录。
4. 重启 ComfyUI，查看启动日志中的数据目录与 Web 注册信息。
5. 打开 `http://127.0.0.1:8189/api/prompt_gen/version` 对应的实际端口，或直接在画布寻找节点和管理按钮。

无需安装 `requirements.txt` 中的额外包；该文件明确保持无新增重型依赖。

## 验证安装

- `/object_info/PromptGenerator` 返回节点定义。
- `/extensions/comfyui-ai-prompt-generator/prompt_generator.js` 返回 Web Extension。
- `/api/prompt_gen/version` 返回插件版本和 API 版本。
- 添加主节点并以默认设置运行，应同时得到中英文正负面文本。

## 升级

1. 在“数据管理”创建完整备份并确认“完整”。
2. 保留用户数据目录，替换插件代码文件。
3. 重启后检查数据库迁移和 `/health`。
4. 默认词库升级按稳定 ID 合并，用户修改、禁用和删除墓碑不会被默认包静默覆盖。
5. 如果前端与后端 API 主版本不一致，面板会拒绝连接；请完整更新 `web/` 与 Python 代码，不要混用版本。

## 备份与恢复

- 备份使用 SQLite 在线备份和 ZIP SHA-256 清单，恢复前会再次创建安全备份。
- 恢复需要二次确认，并通过 ZIP CRC、逐文件摘要和 SQLite `quick_check`。
- Provider API Key 不进入备份；恢复后重新填写密钥。
- 若数据库 Schema 高于当前插件支持版本，插件拒绝降级读取。安装匹配版本或先恢复兼容备份，不要直接编辑版本表。

## 卸载

1. 先备份需要保留的历史和词库。
2. 移除 `custom_nodes` 中的项目目录或目录联接。
3. 重启 ComfyUI。
4. 用户数据默认仍保留；只有明确不再需要时才手动删除 `user/default/prompt_generator/`。卸载脚本不会自动删除它。
