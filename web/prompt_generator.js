import { app } from "../../../scripts/app.js";

export const API_VERSION = "1.0.0";
export const API_PREFIX = "/api/prompt_gen";
let viewEpoch = 0;
const activeWorkflowId = () => String(app.workflowManager?.activeWorkflow?.id || app.graph?.id || "unsaved");

export async function apiRequest(path, options = {}) {
  const requestEpoch = viewEpoch;
  const requestWorkflow = activeWorkflowId();
  const response = await fetch(`${API_PREFIX}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Prompt-Gen-Version": API_VERSION, ...(options.headers || {}) },
  });
  if (requestEpoch !== viewEpoch || requestWorkflow !== activeWorkflowId()) throw new DOMException("旧工作流响应已隔离", "AbortError");
  const payload = await response.json();
  if (!response.ok) {
    const error = new Error(payload.error || `请求失败（${response.status}）`);
    error.type = payload.type;
    throw error;
  }
  return payload;
}

const post = (path, body) => apiRequest(path, { method: "POST", body: JSON.stringify(body) });
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pretty = (value) => esc(JSON.stringify(value ?? {}, null, 2));
const uuid = () => globalThis.crypto?.randomUUID?.() || `node_${Date.now()}_${Math.random().toString(16).slice(2)}`;
const download = (name, content, type = "application/json") => {
  const url = URL.createObjectURL(new Blob([content], { type: `${type};charset=utf-8` }));
  const anchor = Object.assign(document.createElement("a"), { href: url, download: name });
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

const css = `
.pg-launcher{position:fixed;right:18px;bottom:18px;z-index:9000;background:#6d5dfc;color:white;border:0;border-radius:8px;padding:10px 15px;box-shadow:0 3px 18px #0008;cursor:pointer}
.pg-mask{position:fixed;inset:0;background:#0009;z-index:9001;display:flex;align-items:center;justify-content:center}
.pg-panel{width:min(1380px,96vw);height:min(880px,94vh);background:#17191f;color:#e7e9ee;border:1px solid #454b59;border-radius:12px;display:flex;flex-direction:column;font:13px/1.45 sans-serif;overflow:hidden}
.pg-head{display:flex;align-items:center;gap:12px;padding:12px 16px;background:#222631;border-bottom:1px solid #3b4150}.pg-head h2{font-size:17px;margin:0;flex:1}.pg-close{background:#333a49;color:white;border:0;border-radius:6px;padding:7px 12px;cursor:pointer}
.pg-body{display:flex;min-height:0;flex:1}.pg-nav{width:145px;background:#20242d;padding:10px;display:flex;flex-direction:column;gap:5px}.pg-nav button,.pg-btn{background:#323847;color:#e7e9ee;border:1px solid #485064;border-radius:5px;padding:7px 10px;cursor:pointer}.pg-nav button.active,.pg-btn.primary{background:#6256d9;border-color:#8b80f2}.pg-btn.danger{background:#833f49}.pg-btn:disabled{opacity:.45;cursor:not-allowed}
.pg-main{flex:1;overflow:auto;padding:15px}.pg-toolbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px}.pg-toolbar.grow>input:first-child{flex:1;min-width:180px}.pg-input,.pg-select,textarea.pg-input{background:#101218;color:#eef;border:1px solid #465065;border-radius:5px;padding:7px;box-sizing:border-box}.pg-input:focus{outline:1px solid #7a6de0}textarea.pg-input{width:100%;min-height:110px;font-family:ui-monospace,Consolas,monospace;resize:vertical}.pg-code{min-height:320px!important;font-size:12px}.pg-table{width:100%;border-collapse:collapse;margin:8px 0}.pg-table th,.pg-table td{border-bottom:1px solid #353b48;padding:7px;text-align:left;vertical-align:top}.pg-table th{position:sticky;top:-15px;background:#17191f;z-index:1}.pg-table tr:hover td{background:#20242d}.pg-muted{color:#9ca5b7}.pg-badge{display:inline-block;padding:2px 6px;border-radius:4px;background:#343b4b;margin:1px}.pg-ok{color:#77d99a}.pg-warn{color:#f1c876}.pg-error{color:#ff8d98;white-space:pre-wrap}.pg-status{min-height:22px;padding:4px 16px;background:#20242d}.pg-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px}.pg-card{border:1px solid #3a414f;background:#20242d;border-radius:7px;padding:11px;margin-bottom:10px}.pg-card h3{margin:0 0 8px;font-size:14px}.pg-row{display:flex;gap:8px;align-items:center;margin:7px 0;flex-wrap:wrap}.pg-row label{min-width:110px}.pg-split{display:grid;grid-template-columns:1fr 1fr;gap:10px}.pg-scroll{max-height:380px;overflow:auto}.pg-diff{white-space:pre-wrap;background:#101218;padding:10px;border-radius:5px;max-height:260px;overflow:auto}.pg-file{max-width:220px}.pg-small{font-size:12px;padding:4px 7px}
@media(max-width:800px){.pg-nav{width:100px}.pg-split{grid-template-columns:1fr}.pg-panel{width:100vw;height:100vh;border-radius:0}}
`;

class PromptGeneratorPanel {
  constructor() {
    this.tab = "vocabulary";
    this.state = { editorItem: null, history: [], preview: null, previewKind: null, providers: {}, sessions: [] };
    this.inject();
  }

  inject() {
    document.head.appendChild(Object.assign(document.createElement("style"), { textContent: css }));
    this.launcher = document.createElement("button");
    this.launcher.className = "pg-launcher";
    this.launcher.textContent = "提示词生成器";
    this.launcher.onclick = () => this.open();
    document.body.appendChild(this.launcher);
  }

  open(tab = this.tab) {
    this.tab = tab;
    if (!this.mask) {
      this.mask = document.createElement("div");
      this.mask.className = "pg-mask";
      document.body.appendChild(this.mask);
    }
    this.render();
    this.refresh();
  }

  close() { viewEpoch += 1; this.mask?.remove(); this.mask = null; }
  notify(message, error = false) {
    const element = this.mask?.querySelector(".pg-status");
    if (element) { element.className = `pg-status ${error ? "pg-error" : "pg-ok"}`; element.textContent = message; }
  }

  async action(callback) {
    try { this.notify("正在处理…"); await callback(); }
    catch (error) { if (error.name === "AbortError") return; this.notify(error.message, true); console.error(error); }
  }

  render() {
    if (!this.mask) return;
    viewEpoch += 1;
    const tabs = [["vocabulary", "词库"], ["characters", "角色"], ["presets", "预设"], ["editor", "编辑器"], ["history", "历史"], ["ai", "AI / 适配器"], ["status", "状态日志"], ["data", "数据管理"]];
    this.mask.innerHTML = `<section class="pg-panel"><header class="pg-head"><h2>ComfyUI AI Prompt Generator</h2><span class="pg-muted">本地优先 · API ${API_VERSION}</span><button class="pg-close" data-close>关闭</button></header><div class="pg-body"><nav class="pg-nav">${tabs.map(([id, name]) => `<button data-tab="${id}" class="${id === this.tab ? "active" : ""}">${name}</button>`).join("")}</nav><main class="pg-main" id="pg-content"><span class="pg-muted">加载中…</span></main></div><div class="pg-status">就绪</div></section>`;
    this.mask.querySelector("[data-close]").onclick = () => this.close();
    this.mask.querySelectorAll("[data-tab]").forEach((button) => button.onclick = () => { this.tab = button.dataset.tab; this.render(); this.refresh(); });
    window.promptGeneratorPanel = this;
  }

  async refresh() {
    const loaders = { vocabulary: "loadVocabulary", characters: "loadResources", presets: "loadResources", editor: "renderEditor", history: "loadHistory", ai: "loadAI", status: "loadStatus", data: "loadData" };
    return this.action(async () => { await this[loaders[this.tab]](); this.notify("已加载"); });
  }

  content(html) { const element = this.mask?.querySelector("#pg-content"); if (element) element.innerHTML = html; }

  async loadVocabulary() {
    const query = this.mask?.querySelector("#pg-vq")?.value || "";
    const data = await apiRequest(`/vocabulary?limit=500&query=${encodeURIComponent(query)}`);
    this.vocab = data.items;
    this.content(`<div class="pg-toolbar grow"><input id="pg-vq" class="pg-input" placeholder="搜索英文或中文" value="${esc(query)}"><button class="pg-btn" onclick="promptGeneratorPanel.loadVocabulary()">搜索</button><button class="pg-btn primary" onclick="promptGeneratorPanel.editVocabulary()">新增词条</button><button class="pg-btn" onclick="promptGeneratorPanel.exportVocabulary('json')">JSON</button><button class="pg-btn" onclick="promptGeneratorPanel.exportVocabulary('csv')">CSV</button><button class="pg-btn" onclick="promptGeneratorPanel.exportVocabulary('txt')">TXT</button><button class="pg-btn" onclick="promptGeneratorPanel.showImport('vocabulary')">导入</button><span class="pg-muted">${data.total} 条 · ${esc(data.manifest.content_sha256.slice(0, 12))}</span></div><div class="pg-scroll"><table class="pg-table"><thead><tr><th>词条</th><th>类别</th><th>等级</th><th>权重</th><th>启用</th><th>操作</th></tr></thead><tbody>${data.items.map((item) => `<tr><td><b>${esc(item.en)}</b><br><span class="pg-muted">${esc(item.zh)} · ${esc(item.vocabulary_id)}</span></td><td>${esc(item.category)}<br><span class="pg-muted">${esc(item.subcategory)}</span></td><td>${esc(item.content_level)}</td><td>${item.relative_weight ?? 3}</td><td><input type="checkbox" ${item.enabled ? "checked" : ""} onchange="promptGeneratorPanel.toggleVocabulary('${esc(item.vocabulary_id)}',this.checked)"></td><td><button class="pg-btn pg-small" onclick="promptGeneratorPanel.editVocabulary('${esc(item.vocabulary_id)}')">编辑</button> <button class="pg-btn danger pg-small" onclick="promptGeneratorPanel.deleteVocabulary('${esc(item.vocabulary_id)}')">删除</button></td></tr>`).join("")}</tbody></table></div><div id="pg-import"></div>`);
  }

  editVocabulary(id) {
    const old = this.vocab?.find((item) => item.vocabulary_id === id) || { vocabulary_id: `voc_custom_${Date.now()}`, en: "", zh: "", category: "appearance_expression", subcategory: "custom", content_level: "L0", relative_weight: 3, enabled: true, source_type: "custom", review_status: "approved", version: "1.0.0" };
    this.content(`<div class="pg-card"><h3>${id ? "编辑" : "新增"}词条</h3><div class="pg-row"><label>稳定 ID</label><input id="pg-vid" class="pg-input" value="${esc(old.vocabulary_id)}" ${id ? "disabled" : ""}></div><div class="pg-row"><label>英文</label><input id="pg-ven" class="pg-input" value="${esc(old.en)}"><label>中文</label><input id="pg-vzh" class="pg-input" value="${esc(old.zh)}"></div><div class="pg-row"><label>类别</label><input id="pg-vcat" class="pg-input" value="${esc(old.category)}"><label>子类</label><input id="pg-vsub" class="pg-input" value="${esc(old.subcategory)}"></div><div class="pg-row"><label>等级</label><select id="pg-vlevel" class="pg-select">${["L0", "L1", "L2", "L3"].map((v) => `<option ${v === old.content_level ? "selected" : ""}>${v}</option>`)}</select><label>相对权重</label><input id="pg-vweight" type="number" class="pg-input" value="${old.relative_weight ?? 3}"></div><textarea id="pg-vjson" class="pg-input pg-code">${pretty(old)}</textarea><p class="pg-muted">上方字段可快速修改；保存时以 JSON 为准，可编辑兼容规则、别名等完整字段。</p><button class="pg-btn primary" onclick='promptGeneratorPanel.saveVocabulary(${JSON.stringify(id || "")})'>保存</button> <button class="pg-btn" onclick="promptGeneratorPanel.loadVocabulary()">返回</button></div>`);
    ["vid", "ven", "vzh", "vcat", "vsub", "vlevel", "vweight"].forEach((key) => {
      const input = this.mask.querySelector(`#pg-${key}`);
      input.onchange = () => { const data = JSON.parse(this.mask.querySelector("#pg-vjson").value); const map = { vid: "vocabulary_id", ven: "en", vzh: "zh", vcat: "category", vsub: "subcategory", vlevel: "content_level", vweight: "relative_weight" }; data[map[key]] = key === "vweight" ? Number(input.value) : input.value; this.mask.querySelector("#pg-vjson").value = JSON.stringify(data, null, 2); };
    });
  }

  async saveVocabulary() { const entry = JSON.parse(this.mask.querySelector("#pg-vjson").value); await this.action(async () => { await post("/vocabulary", { entry }); await this.loadVocabulary(); this.notify("词条已保存"); }); }
  async toggleVocabulary(id, enabled) { await this.action(async () => { await post("/vocabulary/enabled", { vocabulary_id: id, enabled }); this.notify("启用状态已保存"); }); }
  async deleteVocabulary(id) { if (!confirm(`确定删除 ${id}？默认升级不会自动恢复，需显式还原。`)) return; await this.action(async () => { await post("/vocabulary/delete", { vocabulary_id: id, confirmed: true }); await this.loadVocabulary(); }); }
  async exportVocabulary(format) { const response = await fetch(`${API_PREFIX}/vocabulary/export?format=${format}`, { headers: { "X-Prompt-Gen-Version": API_VERSION } }); download(`vocabulary.${format}`, await response.text(), format === "json" ? "application/json" : "text/plain"); }

  async loadResources() {
    const type = this.tab;
    const data = await apiRequest(`/${type}`);
    this.resources = data.items;
    this.content(`<div class="pg-toolbar"><button class="pg-btn primary" onclick="promptGeneratorPanel.editResource()">新建${type === "characters" ? "角色" : "预设"}</button><button class="pg-btn" onclick="promptGeneratorPanel.exportResource()">导出</button><button class="pg-btn" onclick="promptGeneratorPanel.showImport('${type}')">导入</button></div><div class="pg-grid">${data.items.map((item) => { const id = item[type === "characters" ? "character_id" : "preset_id"]; return `<article class="pg-card"><h3>${esc(item.name)}</h3><p class="pg-muted">${esc(id)} · revision ${item.revision} · v${esc(item.version)}</p><p>${esc(item.description || item.identity_description || "")}</p><button class="pg-btn" onclick="promptGeneratorPanel.editResource('${esc(id)}')">编辑 JSON</button> <button class="pg-btn" onclick="promptGeneratorPanel.copyResource('${esc(id)}')">复制</button> <button class="pg-btn danger" onclick="promptGeneratorPanel.deleteResource('${esc(id)}')">删除</button></article>`; }).join("")}</div><div id="pg-import"></div>`);
  }

  editResource(id) {
    const type = this.tab, idField = type === "characters" ? "character_id" : "preset_id";
    const old = this.resources?.find((item) => item[idField] === id) || (type === "characters" ? { character_id: `char_custom_${Date.now()}`, name: "新成年角色", adult_status: "adult", age: null, identity_locked_features: [], variable_features: ["clothing", "pose", "expression"], negative_terms: [], lora: { name: "", suggested_weight: 1, inline_enabled: false }, version: "1.0.0" } : { preset_id: `preset_custom_${Date.now()}`, name: "新预设", character_references: [], scene_preferences: [], pose_preferences: [], clothing_preferences: [], style_preferences: [], exclusions: [], content_level: "L0", output_format: "default" });
    this.content(`<div class="pg-card"><h3>${id ? "编辑" : "新建"}${type === "characters" ? "角色" : "预设"} · 服务端 Schema 校验</h3><textarea id="pg-resource-json" class="pg-input pg-code" style="min-height:520px">${pretty(old)}</textarea><div class="pg-row"><button class="pg-btn primary" onclick='promptGeneratorPanel.saveResource(${JSON.stringify(id || "")})'>保存</button><button class="pg-btn" onclick="promptGeneratorPanel.loadResources()">返回</button></div></div>`);
  }

  async saveResource(id) { const item = JSON.parse(this.mask.querySelector("#pg-resource-json").value); const idField = this.tab === "characters" ? "character_id" : "preset_id"; const old = this.resources?.find((value) => value[idField] === id); await this.action(async () => { await post(`/${this.tab}`, { item, expected_revision: old?.revision }); await this.loadResources(); this.notify("资源已保存"); }); }
  async copyResource(id) { const newId = prompt("新稳定 ID", `${id}_copy`); if (!newId) return; const newName = prompt("新名称", `${id} 副本`); await this.action(async () => { await post(`/${this.tab}/copy`, { resource_id: id, new_id: newId, new_name: newName }); await this.loadResources(); }); }
  async deleteResource(id) { if (!confirm(`删除 ${id}？已有预设引用会显示缺失警告。`)) return; await this.action(async () => { await post(`/${this.tab}/delete`, { resource_id: id, confirmed: true }); await this.loadResources(); }); }
  async exportResource() { const data = await apiRequest(`/${this.tab}/export`); download(`${this.tab}.json`, JSON.stringify(data, null, 2)); }

  showImport(kind) {
    this.state.previewKind = kind;
    const container = this.mask.querySelector("#pg-import") || this.mask.querySelector("#pg-content");
    container.innerHTML = `<div class="pg-card"><h3>导入 ${esc(kind)}：先预览，后确认</h3><input id="pg-import-file" class="pg-file" type="file" onchange="promptGeneratorPanel.readImportFile(this)"><select id="pg-import-format" class="pg-select"><option>json</option><option>csv</option><option>txt</option></select><textarea id="pg-import-text" class="pg-input" placeholder="粘贴 JSON / CSV / TXT 内容"></textarea><button class="pg-btn" onclick="promptGeneratorPanel.previewImport()">生成冲突预览</button><div id="pg-preview"></div></div>`;
  }
  async readImportFile(input) { const file = input.files[0]; if (file) { this.mask.querySelector("#pg-import-text").value = await file.text(); this.mask.querySelector("#pg-import-format").value = file.name.split(".").pop().toLowerCase(); } }
  async previewImport() { const kind = this.state.previewKind, text = this.mask.querySelector("#pg-import-text").value, format = this.mask.querySelector("#pg-import-format").value; await this.action(async () => { const body = kind === "vocabulary" ? { text, format } : { text }; this.state.preview = await post(`/${kind}/import_preview`, body); this.renderImportPreview(); this.notify("预览已生成，尚未写入"); }); }
  renderImportPreview() { const preview = this.state.preview, conflicts = preview.items.filter((item) => item.action === "conflict"); this.mask.querySelector("#pg-preview").innerHTML = `<p>新增 ${preview.items.filter((i) => i.action === "add").length} · 冲突 ${conflicts.length} · 无效 ${preview.items.filter((i) => i.action === "invalid").length}</p>${conflicts.map((item) => `<label class="pg-row"><input type="checkbox" class="pg-overwrite" value="${esc(item.conflict_with || item.history_id || item.resource_id)}">覆盖 ${esc(item.conflict_with || item.history_id || item.resource_id)}</label>`).join("")}<button class="pg-btn danger" onclick="promptGeneratorPanel.commitImport()">确认提交（未勾选冲突将跳过）</button>`; }
  async commitImport() { const kind = this.state.previewKind, overwriteIds = [...this.mask.querySelectorAll(".pg-overwrite:checked")].map((input) => input.value); await this.action(async () => { const result = await post(`/${kind}/import_commit`, { preview: this.state.preview, overwrite_ids: overwriteIds, confirmed: true }); this.state.preview = null; this.notify(`导入完成：${JSON.stringify(result)}`); await this.refresh(); }); }

  async loadHistory() {
    const query = this.mask?.querySelector("#pg-hq")?.value || "";
    const data = await apiRequest(`/history?limit=200&query=${encodeURIComponent(query)}`);
    this.state.history = data.items;
    this.content(`<div class="pg-toolbar grow"><input id="pg-hq" class="pg-input" value="${esc(query)}" placeholder="搜索提示词、角色、场景或 ID"><button class="pg-btn" onclick="promptGeneratorPanel.loadHistory()">搜索</button><button class="pg-btn" onclick="promptGeneratorPanel.exportHistory('json')">导出 JSON</button><button class="pg-btn" onclick="promptGeneratorPanel.exportHistory('csv')">导出 CSV</button><button class="pg-btn" onclick="promptGeneratorPanel.showImport('history')">导入</button></div><p class="pg-muted">${data.total} 条记录；编辑历史为直接覆盖并检查 revision，编辑草稿则保留转换审计。</p><table class="pg-table"><thead><tr><th>时间 / ID</th><th>提示词</th><th>模型 / 等级</th><th>状态</th><th>操作</th></tr></thead><tbody>${data.items.map((item) => `<tr><td>${esc(item.history_updated_at)}<br><span class="pg-muted">${esc(item.item_id)} · r${item.revision}</span></td><td>${esc(item.positive_prompt_en.slice(0, 260))}</td><td>${esc(item.target_model)} / ${esc(item.content_level)}</td><td>${esc(item.state)}</td><td><button class="pg-btn pg-small" onclick="promptGeneratorPanel.openHistoryInEditor('${esc(item.history_id)}')">编辑</button> <button class="pg-btn pg-small" onclick="promptGeneratorPanel.reuseHistory('${esc(item.history_id)}')">复用</button> <button class="pg-btn danger pg-small" onclick="promptGeneratorPanel.deleteHistory('${esc(item.history_id)}')">删除</button></td></tr>`).join("")}</tbody></table><div id="pg-import"></div>`);
  }
  async openHistoryInEditor(id) { const item = this.state.history.find((value) => value.history_id === id); await post("/editor/create", { prompt_data: item }); this.state.editorItem = item; this.tab = "editor"; this.render(); this.renderEditor(); }
  async reuseHistory(id) { const node = this.generatorNode(); const item = (await post("/history/reuse", { history_id: id, workflow_id: activeWorkflowId(), node_id: String(node?.id || 0), instance_uuid: this.nodeInstance(node) })).prompt_data; await post("/editor/create", { prompt_data: item }); this.state.editorItem = item; this.tab = "editor"; this.render(); this.renderEditor(); }
  async deleteHistory(id) { if (!confirm("确定删除该历史记录？此操作不影响其他批次条目。")) return; await this.action(async () => { await post("/history/delete", { history_id: id, confirmed: true }); await this.loadHistory(); }); }
  async exportHistory(format) { const response = await fetch(`${API_PREFIX}/history/export?format=${format}`, { headers: { "X-Prompt-Gen-Version": API_VERSION } }); download(`prompt_history.${format}`, await response.text(), format === "json" ? "application/json" : "text/csv"); }

  async renderEditor() {
    let item = this.state.editorItem;
    if (!item) {
      const history = await apiRequest("/history?limit=1");
      if (history.items.length) { item = history.items[0]; await post("/editor/create", { prompt_data: item }); this.state.editorItem = item; }
    }
    const previewControls = `<div class="pg-card"><h3>轻量批次预览</h3><div class="pg-row"><input id="pg-preview-batch" type="number" min="1" max="100" value="8" class="pg-input" title="预览批次"><button class="pg-btn primary" onclick="promptGeneratorPanel.generateOffline()">生成真实批次预览并保存草稿</button></div></div>`;
    if (!item) { this.content(`${previewControls}<div class="pg-card"><h3>还没有提示词草稿</h3><p>可直接生成真实批次预览，或到历史面板复用一条记录。</p></div>`); return; }
    this.content(`${previewControls}<div class="pg-toolbar"><span class="pg-badge">${esc(item.item_id)}</span><span class="pg-badge">revision ${item.revision}</span><span class="pg-badge">${esc(item.state)}</span><button class="pg-btn" onclick="promptGeneratorPanel.reloadEditor()">重新加载持久化版本</button></div><div class="pg-split"><div class="pg-card"><h3>正面英文（整段编辑）</h3><textarea id="pg-edit-positive" class="pg-input">${esc(item.positive_prompt_en)}</textarea><h3>负面英文</h3><textarea id="pg-edit-negative" class="pg-input">${esc(item.negative_prompt_en)}</textarea><button class="pg-btn primary" onclick="promptGeneratorPanel.saveEditorText()">保存整段文本</button></div><div class="pg-card"><h3>结构化片段（保留中文、来源与锁定）</h3><textarea id="pg-edit-segments" class="pg-input pg-code">${pretty(item.positive_segments)}</textarea><button class="pg-btn primary" onclick="promptGeneratorPanel.saveEditorStructured()">保存结构化编辑</button></div></div><div class="pg-card"><h3>锁定与局部重生成</h3><div class="pg-row"><select id="pg-lock-scope" class="pg-select"><option value="item">整条</option><option value="category">类别</option><option value="segment">词条</option><option value="character">角色</option></select><input id="pg-lock-target" class="pg-input" placeholder="category / segment / character ID"><button class="pg-btn" onclick="promptGeneratorPanel.lockEditor()">锁定</button><button class="pg-btn" onclick="promptGeneratorPanel.regenerateEditor('item')">单条重生成</button><select id="pg-regen-category" class="pg-select"><option>clothing</option><option>pose</option><option>scene</option><option>style</option><option>lighting</option><option>character</option></select><button class="pg-btn" onclick="promptGeneratorPanel.regenerateEditor('category')">仅重生成此类别</button></div><div class="pg-row">${(item.locks || []).map((lock) => `<span class="pg-badge">${esc(lock.lock_id)} <a href="javascript:void(0)" onclick="promptGeneratorPanel.unlockEditor('${esc(lock.lock_id)}')">解锁</a></span>`).join("") || '<span class="pg-muted">无锁定</span>'}</div></div><div class="pg-card"><h3>中文输出</h3><p>${esc(item.positive_prompt_zh)}</p><h3>校验 / AI / 压缩 Diff</h3><div class="pg-row"><button class="pg-btn" onclick="promptGeneratorPanel.validateEditor()">校验并修复</button><button class="pg-btn" onclick="promptGeneratorPanel.aiEditor('polish')">AI 润色</button><button class="pg-btn" onclick="promptGeneratorPanel.aiEditor('translate')">AI 翻译</button><button class="pg-btn" onclick="promptGeneratorPanel.syncEditorToNode()">同步到选中节点</button></div><pre id="pg-editor-report" class="pg-diff">${pretty(item.validation)}</pre></div>`);
  }
  editorRequest(path, extra = {}) { const item = this.state.editorItem; return post(path, { context: { workflow_id: item.workflow_id, node_id: String(item.node_id), instance_uuid: item.instance_uuid || "", generation_id: item.generation_id }, item_id: item.item_id, expected_revision: item.revision, ...extra }); }
  async updateEditor(promise, message) { await this.action(async () => { this.state.editorItem = (await promise).prompt_data; this.syncNodeRevision(); await this.renderEditor(); this.notify(message); }); }
  async reloadEditor() { await this.updateEditor(this.editorRequest("/editor/load"), "已加载持久化版本"); }
  async saveEditorText() { const positive = this.mask.querySelector("#pg-edit-positive").value, negative = this.mask.querySelector("#pg-edit-negative").value; await this.updateEditor(this.editorRequest("/editor/edit_text", { positive_text: positive, negative_text: negative }), "整段编辑已持久化"); }
  async saveEditorStructured() { const item = { ...this.state.editorItem, positive_segments: JSON.parse(this.mask.querySelector("#pg-edit-segments").value) }; await this.updateEditor(this.editorRequest("/editor/edit", { prompt_data: item }), "结构化编辑已持久化"); }
  async lockEditor() { const scope = this.mask.querySelector("#pg-lock-scope").value, target = this.mask.querySelector("#pg-lock-target").value || "item"; await this.updateEditor(this.editorRequest("/editor/lock", { scope, target_id: target }), "锁定已保存"); }
  async unlockEditor(id) { await this.updateEditor(this.editorRequest("/editor/unlock", { lock_id: id }), "已解锁"); }
  async regenerateEditor(mode) { await this.updateEditor(this.editorRequest("/editor/regenerate", { mode, category: this.mask.querySelector("#pg-regen-category").value }), "局部重生成完成，其他条目未改变"); }
  async validateEditor() { await this.action(async () => { const result = await post("/validator", { operation: "repair", prompt_data: this.state.editorItem, auto_correct: true }); this.state.editorItem = result.prompt_data; await this.updateEditor(this.editorRequest("/editor/edit", { prompt_data: this.state.editorItem }), "校验结果已持久化"); this.mask.querySelector("#pg-editor-report").textContent = JSON.stringify(result, null, 2); }); }
  async aiEditor(task) { await this.action(async () => { const result = await post("/ai/assist", { prompt_data: this.state.editorItem, task, instruction: "保持所有锁定内容，改善连贯性" }); this.state.editorItem = result.prompt_data; await this.updateEditor(this.editorRequest("/editor/edit", { prompt_data: this.state.editorItem }), result.operation.success ? "AI 结果已校验并持久化" : "AI 失败，原始草稿未改变"); this.mask.querySelector("#pg-editor-report").textContent = JSON.stringify(result.operation, null, 2); }); }
  async generateOffline() { await this.action(async () => { const node = this.generatorNode(), batchSize = Math.max(1, Math.min(100, Number(this.mask.querySelector("#pg-preview-batch")?.value || 1))); const result = await post("/generate", { settings: { batch_size: batchSize, master_seed: Date.now() % 1000000, workflow_id: activeWorkflowId(), node_id: String(node?.id || 0), instance_uuid: this.nodeInstance(node) } }); for (const item of result.items) await post("/editor/create", { prompt_data: item }); this.state.editorItem = result.items[0]; this.syncNodeRevision(); await this.renderEditor(); const plan = result.generation_plan; this.mask.querySelector("#pg-content").insertAdjacentHTML("afterbegin", `<div class="pg-card"><h3>真实批次预览（已保存 ${plan.actual_count} / ${plan.planned_count} 条草稿）</h3><p>计划摘要 <span class="pg-muted">${esc(plan.preview_digest)}</span> · 取消 ${plan.cancelled ? "是" : "否"} · 拦截 ${plan.blocked_count || 0}</p><pre class="pg-diff">${pretty({planned_level_counts: plan.planned_level_counts, actual_level_counts: plan.actual_level_counts, diversity: plan.diversity_statistics, warnings: plan.planning_warnings})}</pre><p class="pg-ok">已更新节点 draft_revision；下次显式运行恢复同一批结果，不重新随机规划。</p></div>`); this.notify("真实预览与整批草稿已保存"); }); }

  generatorNode() { return app.graph?.nodes?.find((node) => node.type === "PromptGenerator" && node === app.canvas?.selected_node) || app.graph?.nodes?.find((node) => node.type === "PromptGenerator"); }
  nodeInstance(node) { if (!node) return ""; let widget = node.widgets?.find((value) => value.name === "instance_uuid"); if (!widget) return node.properties?.prompt_generator_instance_uuid || ""; if (!widget.value) widget.value = uuid(); node.properties = { ...(node.properties || {}), prompt_generator_instance_uuid: widget.value }; return widget.value; }
  syncNodeRevision() { const node = this.generatorNode(); if (!node) return; this.nodeInstance(node); const widget = node.widgets?.find((value) => value.name === "draft_revision"); if (widget) widget.value = Number(widget.value || 0) + 1; app.graph?.setDirtyCanvas(true, true); }
  syncEditorToNode() { this.syncNodeRevision(); this.notify("已更新节点 instance_uuid 与 draft_revision；下次显式运行将恢复该草稿批次"); }

  async loadAI() {
    const [providers, adapters] = await Promise.all([apiRequest("/providers"), apiRequest("/adapters")]);
    this.state.providers = providers.providers;
    this.providerId = providers.providers[providers.active_provider_id] ? providers.active_provider_id : (Object.keys(providers.providers)[0] || "default");
    const current = providers.providers[this.providerId] || { enabled: false, name: "默认 Provider", base_url: "http://127.0.0.1:11434/v1", model: "", timeout_seconds: 30, max_tokens: 2048, retries: 1 };
    const options = Object.keys(providers.providers).length ? Object.keys(providers.providers).map((id) => `<option value="${esc(id)}" ${id === this.providerId ? "selected" : ""}>${esc(providers.providers[id].name || id)} (${esc(id)})</option>`).join("") : '<option value="default">默认 Provider</option>';
    this.content(`<div class="pg-split"><div class="pg-card"><h3>OpenAI-compatible Provider 档案</h3><div class="pg-row"><label>当前档案</label><select id="pg-ai-profile" class="pg-select" onchange="promptGeneratorPanel.switchProvider(this.value)">${options}</select><button class="pg-btn" onclick="promptGeneratorPanel.newProvider()">新建档案</button></div><div class="pg-row"><label>显示名称</label><input id="pg-ai-name" class="pg-input" value="${esc(current.name || this.providerId)}"><label>启用</label><input id="pg-ai-enabled" type="checkbox" ${current.enabled ? "checked" : ""}><span class="pg-muted">默认关闭，失败回退本地</span></div><div class="pg-row"><label>Base URL</label><input id="pg-ai-url" class="pg-input" style="width:90%" value="${esc(current.base_url)}"></div><div class="pg-row"><label>模型</label><input id="pg-ai-model" class="pg-input" value="${esc(current.model)}"><label>API Key</label><input id="pg-ai-key" type="password" class="pg-input" placeholder="${current.api_key_configured ? "已保存 DPAPI 密文；留空保持" : "不写入明文配置"}"></div><div class="pg-row"><label>超时秒</label><input id="pg-ai-timeout" type="number" class="pg-input" value="${current.timeout_seconds}"><label>重试</label><input id="pg-ai-retries" type="number" class="pg-input" value="${current.retries}"><label>Max Tokens</label><input id="pg-ai-tokens" type="number" class="pg-input" value="${current.max_tokens}"></div><button class="pg-btn primary" onclick="promptGeneratorPanel.saveProvider()">加密保存配置</button> <button class="pg-btn" onclick="promptGeneratorPanel.testProvider()">真实连接测试</button><pre id="pg-ai-test" class="pg-diff">连接测试只在你点击后访问真实 /models 端点。</pre><p class="pg-muted">密钥使用 Windows DPAPI；不会进入历史、日志、工作流、备份或图片元数据。恢复备份后需重新填写密钥。</p></div><div class="pg-card"><h3>模型 Adapter 配置</h3>${adapters.items.map((item) => `<article class="pg-card"><b>${esc(item.target_model)}</b><p>${esc(item.organization)} · 权重语法 ${esc(item.weight_syntax)} · ${item.max_characters} 字符</p><p class="pg-warn">${esc(item.official_verification)}</p></article>`).join("")}</div></div>`);
  }
  async saveProvider() { const value = (id) => this.mask.querySelector(id).value; const config = { enabled: this.mask.querySelector("#pg-ai-enabled").checked, name: value("#pg-ai-name"), base_url: value("#pg-ai-url"), model: value("#pg-ai-model"), timeout_seconds: Number(value("#pg-ai-timeout")), retries: Number(value("#pg-ai-retries")), max_tokens: Number(value("#pg-ai-tokens")) }; await this.action(async () => { await post("/providers", { provider_id: this.providerId, config, api_key: value("#pg-ai-key") || null }); await post("/providers/switch", { provider_id: this.providerId }); await this.loadAI(); this.notify("Provider 档案已保存并切换；明文密钥未回显"); }); }
  async switchProvider(id) { await this.action(async () => { await post("/providers/switch", { provider_id: id }); this.providerId = id; await this.loadAI(); this.notify(`当前 AI 档案：${id}`); }); }
  async newProvider() { const id = prompt("新档案 ID（字母、数字、._-）", `provider_${Date.now()}`); if (!id) return; await this.action(async () => { await post("/providers", { provider_id: id, config: { enabled: false, name: id, base_url: "http://127.0.0.1:11434/v1", model: "", timeout_seconds: 30, max_tokens: 2048, retries: 1 } }); await post("/providers/switch", { provider_id: id }); this.providerId = id; await this.loadAI(); }); }
  async testProvider() { await this.action(async () => { const result = await post("/providers/test", { provider_id: this.providerId }); this.mask.querySelector("#pg-ai-test").textContent = JSON.stringify(result, null, 2); this.notify(result.success ? "真实 Provider 连接成功" : `连接测试未通过：${result.status}`, !result.success); }); }

  async loadStatus() {
    const [sessions, logs] = await Promise.all([apiRequest("/status/sessions"), apiRequest("/logs?limit=300")]);
    this.content(`<div class="pg-card"><h3>真实运行会话</h3><button class="pg-btn" onclick="promptGeneratorPanel.loadStatus()">刷新</button><table class="pg-table"><thead><tr><th>隔离键</th><th>状态</th><th>进度</th><th>错误</th><th>操作</th></tr></thead><tbody>${sessions.items.map((item) => `<tr><td>${esc(item.workflow_id)} / ${esc(item.node_id)}<br><span class="pg-muted">${esc(item.generation_id)}</span></td><td>${esc(item.status || "idle")}${item.cancelled ? " / cancelled" : ""}</td><td>${item.completed_count || 0} / ${item.planned_count || 0}</td><td class="pg-error">${esc(item.error || "")}</td><td><button class="pg-btn danger pg-small" onclick='promptGeneratorPanel.cancelSession(${JSON.stringify([item.workflow_id, item.node_id, item.generation_id])})'>取消</button></td></tr>`).join("") || '<tr><td colspan="5">当前没有活动或保留的会话</td></tr>'}</tbody></table></div><div class="pg-card"><h3>状态日志 ${logs.write_error ? `<span class="pg-error">${esc(logs.write_error)}</span>` : ""}</h3><div class="pg-toolbar"><select id="pg-log-level" class="pg-select"><option value="">全部级别</option>${["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((v) => `<option>${v}</option>`)}</select><button class="pg-btn" onclick="promptGeneratorPanel.filterLogs()">筛选</button><button class="pg-btn" onclick="promptGeneratorPanel.exportLogs('json')">JSON</button><button class="pg-btn" onclick="promptGeneratorPanel.exportLogs('txt')">TXT</button></div><div class="pg-scroll">${logs.items.map((item) => `<p><span class="pg-badge">${esc(item.level)}</span> ${esc(item.timestamp)} <b>${esc(item.event)}</b><br><span class="pg-muted">${esc(JSON.stringify(item.details))}</span></p>`).join("")}</div></div>`);
  }
  async cancelSession(args) { await this.action(async () => { await post("/status/cancel", { workflow_id: args[0], node_id: args[1], generation_id: args[2] }); await this.loadStatus(); }); }
  async filterLogs() { const level = this.mask.querySelector("#pg-log-level").value; const data = await apiRequest(`/logs?level=${level}`); this.mask.querySelector(".pg-scroll").innerHTML = data.items.map((item) => `<p><span class="pg-badge">${esc(item.level)}</span> ${esc(item.timestamp)} <b>${esc(item.event)}</b><br>${esc(JSON.stringify(item.details))}</p>`).join(""); }
  async exportLogs(format) { const response = await fetch(`${API_PREFIX}/logs/export?format=${format}`, { headers: { "X-Prompt-Gen-Version": API_VERSION } }); download(`prompt_generator_logs.${format}`, await response.text(), format === "json" ? "application/json" : "text/plain"); }

  async loadData() {
    const [health, backups, settings] = await Promise.all([apiRequest("/data/health"), apiRequest("/data/backups"), apiRequest("/settings")]);
    this.content(`<div class="pg-grid"><div class="pg-card"><h3>SQLite 健康</h3><pre class="pg-diff">${pretty(health)}</pre><button class="pg-btn primary" onclick="promptGeneratorPanel.createBackup(false)">完整备份</button> <button class="pg-btn" onclick="promptGeneratorPanel.createBackup(true)">含缓存备份</button></div><div class="pg-card"><h3>全局默认设置</h3><div class="pg-row"><label>随机程度</label><select id="pg-set-random" class="pg-select">${["Low", "Medium", "High"].map((v) => `<option ${v === settings.randomness ? "selected" : ""}>${v}</option>`)}</select><label>姿势多样性</label><select id="pg-set-pose" class="pg-select">${["Low", "Medium", "High"].map((v) => `<option ${v === settings.pose_diversity ? "selected" : ""}>${v}</option>`)}</select></div><div class="pg-row"><label>相似度阈值</label><input id="pg-set-threshold" type="number" step="0.01" class="pg-input" value="${settings.pose_similarity_threshold}"><label>资源提示批次</label><input id="pg-set-warning" type="number" class="pg-input" value="${settings.resource_warning_batch_size}"></div><div class="pg-row"><label>日志保留天数</label><input id="pg-set-log-days" type="number" min="1" max="3650" class="pg-input" value="${settings.log_retention_days}"><label>单日志上限 MiB</label><input id="pg-set-log-mb" type="number" min="1" max="64" class="pg-input" value="${Math.round(settings.log_max_bytes / 1048576)}"></div><button class="pg-btn" onclick="promptGeneratorPanel.saveSettings()">保存默认设置</button></div></div><div class="pg-card"><h3>备份完整性校验与恢复</h3>${backups.items.map((item) => `<div class="pg-row"><span style="flex:1">${esc(item.name)} · ${(item.size / 1024).toFixed(1)} KiB · <span class="${item.verified ? "pg-ok" : "pg-error"}">${item.verified ? "完整" : "损坏"}</span></span><button class="pg-btn danger" onclick='promptGeneratorPanel.restoreBackup(${JSON.stringify(item.path)})'>确认恢复</button></div>`).join("") || '<p class="pg-muted">尚无备份</p>'}</div>`);
  }
  async createBackup(includeCache) { await this.action(async () => { const result = await post("/data/backup", { include_cache: includeCache }); await this.loadData(); this.notify(`备份完成并通过校验：${result.backup_id}`); }); }
  async restoreBackup(path) { if (!confirm("恢复会替换备份内包含的数据文件。系统会先创建当前数据的安全备份。确定继续？")) return; await this.action(async () => { await post("/data/restore", { path, confirmed: true }); await this.loadData(); this.notify("恢复完成且数据库健康"); }); }
  async saveSettings() { const body = { randomness: this.mask.querySelector("#pg-set-random").value, pose_diversity: this.mask.querySelector("#pg-set-pose").value, pose_similarity_threshold: Number(this.mask.querySelector("#pg-set-threshold").value), resource_warning_batch_size: Number(this.mask.querySelector("#pg-set-warning").value), log_retention_days: Number(this.mask.querySelector("#pg-set-log-days").value), log_max_bytes: Number(this.mask.querySelector("#pg-set-log-mb").value) * 1048576 }; await this.action(async () => { await post("/settings", body); this.notify("默认设置已保存"); }); }
}

app.registerExtension({
  name: "comfyui_ai_prompt_generator.core",
  async setup() {
    try {
      const version = await apiRequest("/version");
      if (version.api_version.split(".")[0] !== API_VERSION.split(".")[0]) throw new Error(`前后端版本不兼容：前端 ${API_VERSION}，后端 ${version.api_version}`);
      new PromptGeneratorPanel();
      console.info(`ComfyUI AI Prompt Generator ${version.plugin_version} 已连接`);
    } catch (error) {
      const button = document.createElement("button");
      button.className = "pg-launcher"; button.textContent = "提示词生成器连接失败"; button.title = error.message;
      document.body.appendChild(button); console.error(error);
    }
  },
  async afterRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "PromptGenerator") return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      created?.apply(this, args);
      const widget = this.widgets?.find((value) => value.name === "instance_uuid");
      if (widget && !widget.value) widget.value = uuid();
      this.properties = { ...(this.properties || {}), prompt_generator_instance_uuid: widget?.value || uuid() };
      this.onDblClick = () => { if (window.promptGeneratorPanel) { window.promptGeneratorPanel.state.editorItem = null; window.promptGeneratorPanel.open("editor"); } };
    };
  },
});
