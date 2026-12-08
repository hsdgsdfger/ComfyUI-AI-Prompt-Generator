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
  if (requestEpoch !== viewEpoch || requestWorkflow !== activeWorkflowId()) {
    throw new DOMException("旧工作流响应已隔离", "AbortError");
  }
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

async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(String(text ?? ""));
    return;
  }
  const area = Object.assign(document.createElement("textarea"), { value: String(text ?? ""), style: "position:fixed;opacity:0" });
  document.body.appendChild(area);
  area.select();
  document.execCommand("copy");
  area.remove();
}

const ICONS = {
  spark: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.2L19 10l-5.1 1.8L12 17l-1.9-5.2L5 10l5.1-1.8z"/></svg>`,
  editor: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>`,
  vocabulary: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>`,
  catalog: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
  characters: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`,
  presets: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/></svg>`,
  history: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/></svg>`,
  ai: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 9h6v6H9z"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/></svg>`,
  status: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>`,
  data: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5"/><path d="M3 12c0 1.7 4 3 9 3s9-1.3 9-3"/></svg>`,
  copy: `<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`,
  lock: `<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`,
  close: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`,
};

const VOCAB_CATEGORIES = [
  ["", "全部类别"],
  ["appearance_expression", "外观与神态"],
  ["clothing_accessories", "服装与配饰"],
  ["actions_interactions", "动作与交互"],
  ["scenes_props", "场景与道具"],
  ["composition_lighting_weather", "构图/光影/天气"],
  ["style_quality", "画风与画质"],
  ["negative", "负面词"],
];

const css = `
.pg-mask{
  --pg-bg:#12141b;--pg-surface:#181b25;--pg-surface-2:#1f2330;--pg-well:#0e1017;
  --pg-border:rgba(255,255,255,0.08);--pg-border-strong:rgba(255,255,255,0.15);
  --pg-text:#e8ecf4;--pg-muted:#8f99ad;--pg-accent:#7c6df2;--pg-accent-hover:#8d7ff7;
  --pg-ok:#34d399;--pg-warn:#fbbf24;--pg-danger:#fb7185;--pg-info:#38bdf8;
  position:fixed;inset:0;background:rgba(7,9,14,0.72);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);
  z-index:9001;display:flex;align-items:center;justify-content:center;padding:16px;box-sizing:border-box;
  font:13px/1.5 system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;color:var(--pg-text);
  animation:pgFadeIn .14s ease-out;
}
@keyframes pgFadeIn{from{opacity:0}to{opacity:1}}
@keyframes pgSlideUp{from{opacity:0;transform:translateY(8px) scale(.99)}to{opacity:1;transform:none}}
.pg-mask *{box-sizing:border-box}
.pg-panel{
  width:min(1400px,96vw);height:min(900px,93vh);background:var(--pg-bg);
  border:1px solid var(--pg-border-strong);border-radius:14px;display:flex;flex-direction:column;
  overflow:hidden;box-shadow:0 24px 64px rgba(0,0,0,0.65),0 0 0 1px rgba(124,109,242,0.12);
  animation:pgSlideUp .18s cubic-bezier(.2,.8,.2,1);
}
.pg-head{
  display:flex;align-items:center;gap:12px;padding:12px 18px;background:var(--pg-surface);
  border-bottom:1px solid var(--pg-border);flex-shrink:0;
}
.pg-brand{display:flex;align-items:center;gap:10px;min-width:0}
.pg-brand-icon{
  width:30px;height:30px;border-radius:8px;display:grid;place-items:center;flex-shrink:0;
  background:linear-gradient(135deg,#7c6df2,#5043c8);color:#fff;box-shadow:0 4px 12px rgba(124,109,242,0.35);
}
.pg-head h2{font-size:15px;font-weight:600;margin:0;letter-spacing:-0.01em;white-space:nowrap}
.pg-head-sub{font-size:11.5px;color:var(--pg-muted);white-space:nowrap}
.pg-head-spacer{flex:1}
.pg-node-picker{
  display:flex;align-items:center;gap:6px;background:var(--pg-well);border:1px solid var(--pg-border);
  border-radius:8px;padding:3px 8px;font-size:12px;max-width:340px;
}
.pg-node-dot{width:7px;height:7px;border-radius:50%;background:var(--pg-ok);flex-shrink:0}
.pg-node-dot.none{background:var(--pg-muted)}
.pg-node-select{
  background:transparent;border:0;color:var(--pg-text);font:inherit;font-size:12px;outline:none;cursor:pointer;max-width:260px;
}
.pg-node-select option{background:#181b25;color:#e8ecf4}
.pg-close{
  display:inline-flex;align-items:center;gap:5px;background:var(--pg-surface-2);color:var(--pg-text);
  border:1px solid var(--pg-border);border-radius:8px;padding:6px 11px;cursor:pointer;font-size:12px;
  transition:background .15s,border-color .15s;
}
.pg-close:hover{background:#2a3042;border-color:var(--pg-border-strong)}
.pg-body{display:flex;min-height:0;flex:1}
.pg-nav{
  width:196px;background:var(--pg-surface);border-right:1px solid var(--pg-border);
  padding:12px 10px;display:flex;flex-direction:column;gap:3px;flex-shrink:0;overflow-y:auto;
}
.pg-nav-group{font-size:11px;font-weight:600;color:var(--pg-muted);padding:10px 10px 4px;text-transform:uppercase;letter-spacing:.04em}
.pg-nav-group:first-child{padding-top:2px}
.pg-nav button{
  display:flex;align-items:center;gap:9px;width:100%;text-align:left;background:transparent;color:var(--pg-muted);
  border:1px solid transparent;border-radius:8px;padding:8px 10px;cursor:pointer;font-size:13px;font-weight:500;
  transition:all .14s ease;position:relative;
}
.pg-nav button:hover{background:rgba(255,255,255,0.04);color:var(--pg-text)}
.pg-nav button.active{
  background:rgba(124,109,242,0.14);color:#fff;border-color:rgba(124,109,242,0.32);
}
.pg-nav button.active::before{
  content:"";position:absolute;left:0;top:6px;bottom:6px;width:3px;border-radius:0 3px 3px 0;background:var(--pg-accent);
}
.pg-main{flex:1;overflow:auto;padding:18px 20px;min-width:0}
.pg-main::-webkit-scrollbar,.pg-scroll::-webkit-scrollbar,.pg-diff::-webkit-scrollbar{width:7px;height:7px}
.pg-main::-webkit-scrollbar-thumb,.pg-scroll::-webkit-scrollbar-thumb,.pg-diff::-webkit-scrollbar-thumb{background:rgba(255,255,255,0.14);border-radius:99px}
.pg-main::-webkit-scrollbar-track,.pg-scroll::-webkit-scrollbar-track,.pg-diff::-webkit-scrollbar-track{background:transparent}
.pg-btn{
  display:inline-flex;align-items:center;justify-content:center;gap:6px;background:var(--pg-surface-2);color:var(--pg-text);
  border:1px solid var(--pg-border-strong);border-radius:8px;padding:7px 12px;cursor:pointer;font-size:12.5px;font-weight:500;
  transition:all .14s ease;white-space:nowrap;
}
.pg-btn:hover:not(:disabled){background:#292f40;border-color:rgba(255,255,255,0.25)}
.pg-btn.primary{
  background:linear-gradient(135deg,#7c6df2,#5d4ee0);border-color:rgba(162,152,255,0.45);color:#fff;
  box-shadow:0 2px 10px rgba(109,93,252,0.28);
}
.pg-btn.primary:hover:not(:disabled){background:linear-gradient(135deg,#897bf6,#6a5be8)}
.pg-btn.danger{background:rgba(251,113,133,0.14);border-color:rgba(251,113,133,0.35);color:#fda4af}
.pg-btn.danger:hover:not(:disabled){background:rgba(251,113,133,0.24);border-color:rgba(251,113,133,0.55)}
.pg-btn.ghost{background:transparent;border-color:transparent;color:var(--pg-muted);padding:5px 8px}
.pg-btn.ghost:hover:not(:disabled){background:rgba(255,255,255,0.06);color:var(--pg-text);border-color:transparent}
.pg-btn.sm{font-size:12px;padding:4px 9px;border-radius:6px}
.pg-btn:disabled{opacity:.42;cursor:not-allowed}
.pg-toolbar{
  display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:14px;
  background:var(--pg-surface);border:1px solid var(--pg-border);border-radius:10px;padding:10px 12px;
}
.pg-toolbar.grow>input:first-child{flex:1;min-width:180px}
.pg-input,.pg-select,textarea.pg-input{
  background:var(--pg-well);color:var(--pg-text);border:1px solid var(--pg-border-strong);border-radius:8px;
  padding:7px 10px;font-size:12.5px;transition:border-color .15s,box-shadow .15s;font-family:inherit;
}
.pg-input:focus,.pg-select:focus,textarea.pg-input:focus{
  outline:none;border-color:var(--pg-accent);box-shadow:0 0 0 2px rgba(124,109,242,0.22);
}
textarea.pg-input{width:100%;min-height:110px;font-family:ui-monospace,"Cascadia Code",Consolas,monospace;font-size:12.5px;line-height:1.55;resize:vertical}
.pg-code{min-height:280px!important;font-size:12px!important}
.pg-card{
  border:1px solid var(--pg-border);background:var(--pg-surface);border-radius:11px;padding:15px 16px;margin-bottom:14px;
}
.pg-card-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px;flex-wrap:wrap}
.pg-card h3{margin:0;font-size:14px;font-weight:600;display:flex;align-items:center;gap:8px}
.pg-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:14px}
.pg-split{display:grid;grid-template-columns:1.05fr 1fr;gap:14px;align-items:start}
.pg-form-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 14px;margin-bottom:12px}
.pg-field{display:flex;flex-direction:column;gap:5px;min-width:0}
.pg-field.full{grid-column:1 / -1}
.pg-field label{font-size:11.5px;color:var(--pg-muted);font-weight:500}
.pg-field .pg-input,.pg-field .pg-select{width:100%}
.pg-row{display:flex;gap:8px;align-items:center;margin:8px 0;flex-wrap:wrap}
.pg-table-wrap{border:1px solid var(--pg-border);border-radius:10px;overflow:auto;max-height:520px;background:var(--pg-surface)}
.pg-table{width:100%;border-collapse:collapse}
.pg-table th,.pg-table td{border-bottom:1px solid var(--pg-border);padding:9px 11px;text-align:left;vertical-align:top;font-size:12.5px}
.pg-table th{position:sticky;top:0;background:var(--pg-surface-2);z-index:1;font-size:11.5px;color:var(--pg-muted);font-weight:600;letter-spacing:.02em}
.pg-table tr:last-child td{border-bottom:0}
.pg-table tbody tr:hover td{background:rgba(255,255,255,0.025)}
.pg-muted{color:var(--pg-muted);font-size:12px}
.pg-mono{font-family:ui-monospace,"Cascadia Code",Consolas,monospace;font-variant-numeric:tabular-nums}
.pg-badge{
  display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:99px;font-size:11.5px;font-weight:500;
  background:rgba(255,255,255,0.07);color:var(--pg-text);border:1px solid rgba(255,255,255,0.08);
}
.pg-badge.accent{background:rgba(124,109,242,0.16);border-color:rgba(124,109,242,0.35);color:#c4bdfa}
.pg-badge.ok{background:rgba(52,211,153,0.13);border-color:rgba(52,211,153,0.32);color:#6ee7b7}
.pg-badge.warn{background:rgba(251,191,36,0.13);border-color:rgba(251,191,36,0.32);color:#fcd34d}
.pg-badge.danger{background:rgba(251,113,133,0.14);border-color:rgba(251,113,133,0.34);color:#fda4af}
.pg-badge.info{background:rgba(56,189,248,0.13);border-color:rgba(56,189,248,0.32);color:#7dd3fc}
.pg-ok{color:var(--pg-ok)}.pg-warn{color:var(--pg-warn)}.pg-error{color:var(--pg-danger);white-space:pre-wrap}
.pg-status{
  display:flex;align-items:center;gap:8px;min-height:32px;padding:6px 18px;background:var(--pg-surface);
  border-top:1px solid var(--pg-border);font-size:12px;flex-shrink:0;
}
.pg-status-dot{width:7px;height:7px;border-radius:50%;background:var(--pg-ok);flex-shrink:0}
.pg-status.pg-error .pg-status-dot{background:var(--pg-danger)}
.pg-status-text{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pg-diff{
  white-space:pre-wrap;word-break:break-word;background:var(--pg-well);border:1px solid var(--pg-border);
  padding:10px 12px;border-radius:8px;max-height:260px;overflow:auto;font-family:ui-monospace,Consolas,monospace;font-size:12px;margin:0;
}
.pg-scroll{max-height:420px;overflow:auto}
.pg-switch{position:relative;display:inline-flex;align-items:center;cursor:pointer}
.pg-switch input{appearance:none;-webkit-appearance:none;width:34px;height:19px;background:#2d3345;border-radius:99px;border:1px solid var(--pg-border-strong);position:relative;cursor:pointer;transition:background .15s}
.pg-switch input::after{content:"";position:absolute;top:2px;left:2px;width:13px;height:13px;border-radius:50%;background:#cbd5e1;transition:transform .15s,background .15s}
.pg-switch input:checked{background:var(--pg-accent);border-color:rgba(162,152,255,0.5)}
.pg-switch input:checked::after{transform:translateX(15px);background:#fff}
.pg-batch-strip{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px;margin-bottom:12px}
.pg-batch-pill{
  padding:5px 10px;border-radius:8px;border:1px solid var(--pg-border);background:var(--pg-surface);color:var(--pg-muted);
  cursor:pointer;font-size:12px;white-space:nowrap;transition:all .12s;
}
.pg-batch-pill:hover{border-color:var(--pg-border-strong);color:var(--pg-text)}
.pg-batch-pill.active{background:rgba(124,109,242,0.18);border-color:var(--pg-accent);color:#fff}
.pg-seg-list{display:flex;flex-direction:column;gap:6px;max-height:360px;overflow:auto;padding-right:2px}
.pg-seg-item{
  display:flex;align-items:center;gap:8px;padding:7px 10px;border-radius:8px;background:var(--pg-well);
  border:1px solid var(--pg-border);font-size:12.5px;
}
.pg-seg-item.locked{border-color:rgba(251,191,36,0.4);background:rgba(251,191,36,0.05)}
.pg-seg-body{flex:1;min-width:0}
.pg-seg-en{font-weight:500;word-break:break-word}
.pg-seg-zh{font-size:11.5px;color:var(--pg-muted)}
.pg-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-bottom:12px}
.pg-metric{background:var(--pg-well);border:1px solid var(--pg-border);border-radius:8px;padding:9px 11px}
.pg-metric-k{font-size:11px;color:var(--pg-muted);margin-bottom:2px}
.pg-metric-v{font-size:14px;font-weight:600;font-variant-numeric:tabular-nums}
.pg-banner{
  display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px 14px;border-radius:10px;
  margin-bottom:14px;border:1px solid rgba(251,113,133,0.35);background:rgba(251,113,133,0.1);
}
.pg-banner.info{border-color:rgba(56,189,248,0.35);background:rgba(56,189,248,0.09)}
.pg-log-row{padding:8px 10px;border-bottom:1px solid var(--pg-border);font-size:12px}
.pg-log-row:last-child{border-bottom:0}
.pg-dialog-mask{
  position:fixed;inset:0;background:rgba(5,7,11,0.65);z-index:9010;display:flex;align-items:center;justify-content:center;padding:16px;
}
.pg-dialog{
  width:min(440px,94vw);background:var(--pg-surface);border:1px solid var(--pg-border-strong);border-radius:12px;
  padding:18px;box-shadow:0 20px 50px rgba(0,0,0,0.6);animation:pgSlideUp .15s ease-out;
}
.pg-dialog h4{margin:0 0 8px;font-size:15px}
.pg-dialog p{margin:0 0 14px;color:var(--pg-muted);font-size:13px;line-height:1.5}
.pg-dialog-actions{display:flex;justify-content:flex-end;gap:8px;margin-top:14px}
@media(max-width:900px){
  .pg-split,.pg-form-grid{grid-template-columns:1fr}
  .pg-nav{width:150px}
}
@media(max-width:680px){
  .pg-mask{padding:0}.pg-panel{width:100vw;height:100vh;border-radius:0}
  .pg-nav{width:116px;padding:8px 6px}
}
`;

class PromptGeneratorPanel {
  constructor() {
    this.tab = "editor";
    this.activeNode = null;
    this.connectionError = null;
    this.pluginVersion = "";
    this.state = {
      editorItem: null,
      editorItems: [],
      editorRawMode: false,
      lastPlan: null,
      history: [],
      preview: null,
      previewKind: null,
      providers: {},
      sessions: [],
      vocabQuery: "",
      vocabCategory: "",
      vocabEnabled: "",
      catalogCategory: "artist",
      catalogQuery: "",
      catalogOffset: 0,
      catalogMeta: null,
      catalogItems: [],
      randomArtist: false,
      historyQuery: "",
      historyModel: "",
      historyLevel: "",
      historyState: "",
      logLevel: "",
      logQuery: "",
    };
    this.injectStyles();
    window.promptGeneratorPanel = this;
  }

  injectStyles() {
    if (!document.getElementById("pg-studio-styles")) {
      document.head.appendChild(Object.assign(document.createElement("style"), { id: "pg-studio-styles", textContent: css }));
    }
  }

  allGeneratorNodes() {
    return (app.graph?.nodes || []).filter((node) => node.type === "PromptGenerator");
  }

  generatorNode() {
    const nodes = this.allGeneratorNodes();
    if (this.activeNode && nodes.includes(this.activeNode)) return this.activeNode;
    const selected = nodes.find((node) => node === app.canvas?.selected_node);
    if (selected) {
      this.activeNode = selected;
      return selected;
    }
    this.activeNode = nodes[0] || null;
    return this.activeNode;
  }

  nodeWidgetValue(node, name, fallback = undefined) {
    const widget = node?.widgets?.find((item) => item.name === name);
    return widget !== undefined ? widget.value : fallback;
  }

  readNodeSettings(node) {
    if (!node) return {};
    const charRaw = String(this.nodeWidgetValue(node, "character_ids", "char_generic") || "");
    const characterIds = charRaw.split(",").map((s) => s.trim()).filter(Boolean);
    return {
      target_model: this.nodeWidgetValue(node, "target_model", "Anima"),
      work_mode: this.nodeWidgetValue(node, "work_mode", "random"),
      batch_size: Number(this.nodeWidgetValue(node, "batch_size", 4)) || 4,
      seed_mode: this.nodeWidgetValue(node, "seed_mode", "fixed"),
      master_seed: Number(this.nodeWidgetValue(node, "master_seed", 0)),
      randomness: this.nodeWidgetValue(node, "randomness", "Medium"),
      pose_diversity: this.nodeWidgetValue(node, "pose_diversity", "High"),
      content_level: this.nodeWidgetValue(node, "content_level", "L0"),
      level_ratios: String(this.nodeWidgetValue(node, "level_ratios", "") || ""),
      use_pose_memory: Boolean(this.nodeWidgetValue(node, "use_pose_memory", true)),
      project_key: String(this.nodeWidgetValue(node, "project_key", "default") || "default"),
      output_format: this.nodeWidgetValue(node, "output_format", "default"),
      custom_description: String(this.nodeWidgetValue(node, "custom_description", "") || ""),
      exclusions: String(this.nodeWidgetValue(node, "exclusions", "") || ""),
      preset_id: String(this.nodeWidgetValue(node, "preset_id", "") || ""),
      character_ids: characterIds.length ? characterIds : ["char_generic"],
    };
  }

  nodeInstance(node) {
    if (!node) return "";
    const widget = node.widgets?.find((value) => value.name === "instance_uuid");
    if (!widget) return node.properties?.prompt_generator_instance_uuid || "";
    if (!widget.value) widget.value = uuid();
    node.properties = { ...(node.properties || {}), prompt_generator_instance_uuid: widget.value };
    return widget.value;
  }

  syncNodeRevision() {
    const node = this.generatorNode();
    if (!node) return null;
    this.nodeInstance(node);
    const widget = node.widgets?.find((value) => value.name === "draft_revision");
    if (widget) widget.value = Number(widget.value || 0) + 1;
    app.graph?.setDirtyCanvas(true, true);
    return node;
  }

  resetNodeRevision() {
    const node = this.generatorNode();
    if (!node) {
      this.notify("画布中未找到 PromptGenerator 主节点", true);
      return;
    }
    const widget = node.widgets?.find((value) => value.name === "draft_revision");
    if (widget) widget.value = 0;
    app.graph?.setDirtyCanvas(true, true);
    this.renderHeaderNodePicker();
    this.notify(`已将主节点 #${node.id} 的 draft_revision 重置为 0（下次运行将重新随机）`);
  }

  syncEditorToNode() {
    const node = this.syncNodeRevision();
    if (!node) {
      this.notify("画布中未找到 PromptGenerator 主节点，无法同步", true);
      return;
    }
    this.renderHeaderNodePicker();
    this.notify(`已更新主节点 #${node.id} 的 instance_uuid 与 draft_revision；下次显式运行将恢复该草稿批次`);
  }

  open(tab = this.tab, sourceNode = null) {
    if (sourceNode?.type === "PromptGenerator") {
      this.activeNode = sourceNode;
    } else if (!this.activeNode) {
      this.generatorNode();
    }
    this.tab = tab;
    if (!this.mask) {
      this.mask = document.createElement("div");
      this.mask.className = "pg-mask";
      this.mask.addEventListener("click", (event) => {
        if (event.target === this.mask) this.close();
      });
      document.body.appendChild(this.mask);
      this._keyHandler = (event) => {
        if (event.key === "Escape") {
          const dialog = this.mask?.querySelector(".pg-dialog-mask");
          if (dialog) dialog.querySelector("[data-dialog-cancel]")?.click();
          else this.close();
        }
      };
      document.addEventListener("keydown", this._keyHandler);
    }
    this.render();
    this.refresh();
  }

  close() {
    viewEpoch += 1;
    if (this._keyHandler) {
      document.removeEventListener("keydown", this._keyHandler);
      this._keyHandler = null;
    }
    this.mask?.remove();
    this.mask = null;
  }

  notify(message, error = false) {
    const bar = this.mask?.querySelector(".pg-status");
    const text = this.mask?.querySelector(".pg-status-text");
    if (bar && text) {
      bar.className = `pg-status ${error ? "pg-error" : "pg-ok"}`;
      text.textContent = message;
    }
  }

  async action(callback) {
    try {
      this.notify("正在处理…");
      await callback();
    } catch (error) {
      if (error.name === "AbortError") return;
      this.notify(error.message, true);
      console.error(error);
    }
  }

  confirmDialog({ title, message, confirmText = "确认", danger = false }) {
    return new Promise((resolve) => {
      if (!this.mask) return resolve(false);
      const layer = document.createElement("div");
      layer.className = "pg-dialog-mask";
      layer.innerHTML = `<div class="pg-dialog"><h4>${esc(title)}</h4><p>${esc(message)}</p><div class="pg-dialog-actions"><button class="pg-btn" data-dialog-cancel>取消</button><button class="pg-btn ${danger ? "danger" : "primary"}" data-dialog-ok>${esc(confirmText)}</button></div></div>`;
      const finish = (value) => { layer.remove(); resolve(value); };
      layer.querySelector("[data-dialog-cancel]").onclick = () => finish(false);
      layer.querySelector("[data-dialog-ok]").onclick = () => finish(true);
      layer.addEventListener("click", (e) => { if (e.target === layer) finish(false); });
      this.mask.appendChild(layer);
      layer.querySelector("[data-dialog-ok]").focus();
    });
  }

  promptDialog({ title, message = "", fields = [], confirmText = "确定" }) {
    return new Promise((resolve) => {
      if (!this.mask) return resolve(null);
      const layer = document.createElement("div");
      layer.className = "pg-dialog-mask";
      layer.innerHTML = `<div class="pg-dialog"><h4>${esc(title)}</h4>${message ? `<p>${esc(message)}</p>` : ""}<div style="display:flex;flex-direction:column;gap:10px">${fields.map((f) => `<div class="pg-field"><label>${esc(f.label)}</label><input class="pg-input" data-field="${esc(f.key)}" value="${esc(f.defaultValue ?? "")}" placeholder="${esc(f.placeholder || "")}"></div>`).join("")}</div><div class="pg-dialog-actions"><button class="pg-btn" data-dialog-cancel>取消</button><button class="pg-btn primary" data-dialog-ok>${esc(confirmText)}</button></div></div>`;
      const finish = (value) => { layer.remove(); resolve(value); };
      layer.querySelector("[data-dialog-cancel]").onclick = () => finish(null);
      layer.querySelector("[data-dialog-ok]").onclick = () => {
        const result = {};
        fields.forEach((f) => { result[f.key] = layer.querySelector(`[data-field="${f.key}"]`).value.trim(); });
        finish(result);
      };
      layer.addEventListener("click", (e) => { if (e.target === layer) finish(null); });
      this.mask.appendChild(layer);
      layer.querySelector("input")?.focus();
    });
  }

  renderHeaderNodePicker() {
    const picker = this.mask?.querySelector("#pg-node-picker");
    if (!picker) return;
    const nodes = this.allGeneratorNodes();
    const current = this.generatorNode();
    if (!nodes.length) {
      picker.innerHTML = `<span class="pg-node-dot none"></span><span class="pg-muted">未绑定主节点（独立模式）</span>`;
      return;
    }
    const opts = nodes.map((node) => {
      const model = this.nodeWidgetValue(node, "target_model", "Anima");
      const batch = this.nodeWidgetValue(node, "batch_size", 1);
      const rev = this.nodeWidgetValue(node, "draft_revision", 0);
      return `<option value="${esc(node.id)}" ${node === current ? "selected" : ""}>主节点 #${esc(node.id)} · ${esc(model)} · ${batch}条 · r${rev}</option>`;
    }).join("");
    picker.innerHTML = `<span class="pg-node-dot"></span><select class="pg-node-select" title="切换绑定的 PromptGenerator 主节点">${opts}</select>`;
    picker.querySelector("select").onchange = (e) => {
      this.activeNode = nodes.find((n) => String(n.id) === String(e.target.value)) || current;
      if (this.tab === "editor") this.renderEditor();
      this.notify(`已切换绑定至主节点 #${this.activeNode?.id}`);
    };
  }

  render() {
    if (!this.mask) return;
    viewEpoch += 1;
    const groups = [
      {
        title: "创作工作台",
        tabs: [
          ["editor", "编辑器", ICONS.editor],
          ["catalog", "素材库", ICONS.catalog],
          ["vocabulary", "词库", ICONS.vocabulary],
          ["characters", "角色", ICONS.characters],
          ["presets", "预设", ICONS.presets],
          ["history", "历史", ICONS.history],
        ],
      },
      {
        title: "系统与配置",
        tabs: [
          ["ai", "AI / 适配器", ICONS.ai],
          ["status", "状态日志", ICONS.status],
          ["data", "数据管理", ICONS.data],
        ],
      },
    ];
    this.mask.innerHTML = `
      <section class="pg-panel" role="dialog" aria-modal="true" aria-label="ComfyUI AI Prompt Generator">
        <header class="pg-head">
          <div class="pg-brand">
            <div class="pg-brand-icon">${ICONS.spark}</div>
            <div>
              <h2>ComfyUI AI Prompt Generator</h2>
              <div class="pg-head-sub">本地优先 · API ${API_VERSION}${this.pluginVersion ? ` · v${esc(this.pluginVersion)}` : ""}</div>
            </div>
          </div>
          <div class="pg-head-spacer"></div>
          <div id="pg-node-picker" class="pg-node-picker"></div>
          <button class="pg-close" data-close title="关闭面板 (ESC)">${ICONS.close} 关闭</button>
        </header>
        <div class="pg-body">
          <nav class="pg-nav">
            ${groups.map((g) => `<div class="pg-nav-group">${g.title}</div>${g.tabs.map(([id, name, icon]) => `<button data-tab="${id}" class="${id === this.tab ? "active" : ""}">${icon}<span>${name}</span></button>`).join("")}`).join("")}
          </nav>
          <main class="pg-main" id="pg-content"><span class="pg-muted">加载中…</span></main>
        </div>
        <div class="pg-status"><span class="pg-status-dot"></span><span class="pg-status-text">就绪</span><span class="pg-muted">ESC 关闭 · 双击主节点可快捷打开编辑器</span></div>
      </section>
    `;
    this.renderHeaderNodePicker();
    this.mask.querySelector("[data-close]").onclick = () => this.close();
    this.mask.querySelectorAll("[data-tab]").forEach((button) => {
      button.onclick = () => {
        this.tab = button.dataset.tab;
        this.render();
        this.refresh();
      };
    });
  }

  async refresh() {
    if (this.connectionError) {
      this.content(`
        <div class="pg-banner">
          <div>
            <strong>后端服务未连接</strong>
            <div class="pg-muted">${esc(this.connectionError)}</div>
          </div>
          <button class="pg-btn primary" onclick="promptGeneratorPanel.retryConnection()">重新检测连接</button>
        </div>
      `);
      this.notify(this.connectionError, true);
      return;
    }
    const loaders = {
      catalog: "loadCatalog",
      vocabulary: "loadVocabulary",
      characters: "loadResources",
      presets: "loadResources",
      editor: "renderEditor",
      history: "loadHistory",
      ai: "loadAI",
      status: "loadStatus",
      data: "loadData",
    };
    return this.action(async () => {
      await this[loaders[this.tab]]();
      this.notify("已加载");
    });
  }

  async retryConnection() {
    try {
      const version = await apiRequest("/version");
      if (version.api_version.split(".")[0] !== API_VERSION.split(".")[0]) {
        throw new Error(`前后端版本不兼容：前端 ${API_VERSION}，后端 ${version.api_version}`);
      }
      this.connectionError = null;
      this.pluginVersion = version.plugin_version || "";
      this.render();
      await this.refresh();
    } catch (error) {
      this.connectionError = error.message;
      this.notify(error.message, true);
    }
  }

  content(html) {
    const element = this.mask?.querySelector("#pg-content");
    if (element) element.innerHTML = html;
  }

  levelBadge(level) {
    const map = { L0: "ok", L1: "info", L2: "warn", L3: "danger" };
    return `<span class="pg-badge ${map[level] || ""}">${esc(level || "L0")}</span>`;
  }

  stateBadge(state) {
    const map = { generated: "info", edited: "accent", locked: "warn", validation_failed: "danger", failed: "danger", archived: "" };
    return `<span class="pg-badge ${map[state] || ""}">${esc(state || "unknown")}</span>`;
  }

  async copyWithNotice(text, label = "内容") {
    await copyText(text);
    this.notify(`已复制${label}到剪贴板`);
  }

  /* ==================== 素材库（MIT 扩展库） ==================== */
  async loadCatalog(resetPage = false) {
    const qEl = this.mask?.querySelector("#pg-cq");
    const cEl = this.mask?.querySelector("#pg-ccat");
    if (qEl) {
      if (qEl.value !== this.state.catalogQuery) resetPage = true;
      this.state.catalogQuery = qEl.value;
    }
    if (cEl) {
      if (cEl.value !== this.state.catalogCategory) resetPage = true;
      this.state.catalogCategory = cEl.value;
    }
    if (resetPage) this.state.catalogOffset = 0;

    if (!this.state.catalogMeta) {
      this.state.catalogMeta = await apiRequest("/catalog/meta");
    }
    const meta = this.state.catalogMeta;
    const limit = 60;
    const params = new URLSearchParams({
      category: this.state.catalogCategory,
      query: this.state.catalogQuery,
      limit: String(limit),
      offset: String(this.state.catalogOffset),
    });
    const data = await apiRequest(`/catalog?${params.toString()}`);
    this.state.catalogItems = data.items;
    const boundNode = this.generatorNode();
    const page = Math.floor(data.offset / limit) + 1;
    const totalPages = Math.max(1, Math.ceil(data.total / limit));

    this.content(`
      <div class="pg-toolbar grow">
        <input id="pg-cq" class="pg-input" placeholder="搜索画师、角色、作品、中文或标签…" value="${esc(this.state.catalogQuery)}">
        <select id="pg-ccat" class="pg-select">
          <option value="" ${this.state.catalogCategory === "" ? "selected" : ""}>全部素材 (${meta.total})</option>
          ${meta.categories.map((c) => `<option value="${esc(c.id)}" ${c.id === this.state.catalogCategory ? "selected" : ""}>${esc(c.label)} (${c.count})</option>`).join("")}
        </select>
        <button class="pg-btn" onclick="promptGeneratorPanel.loadCatalog(true)">搜索</button>
        <button class="pg-btn primary" onclick="promptGeneratorPanel.randomCatalogItem()">🎲 随机抽一条</button>
        <span class="pg-badge pg-mono">${data.total} 条 · ${page}/${totalPages} 页</span>
      </div>
      <div id="pg-catalog-random"></div>
      <div class="pg-table-wrap" style="max-height:500px">
        <table class="pg-table">
          <thead><tr><th>名称 / 分类</th><th>提示词标签</th><th style="width:240px">快捷操作</th></tr></thead>
          <tbody>
            ${data.items.map((item, idx) => `
              <tr>
                <td>
                  <strong>${esc(item.name)}</strong>${item.name_zh ? ` <span class="pg-muted">(${esc(item.name_zh)})</span>` : ""}
                  <div class="pg-row" style="margin:3px 0 0;gap:4px">
                    <span class="pg-badge accent">${esc(item.category)}</span>
                    ${item.subcategory ? `<span class="pg-badge">${esc(item.subcategory)}</span>` : ""}
                    ${item.post_count ? `<span class="pg-badge pg-mono">热度 ${item.post_count}</span>` : ""}
                  </div>
                  ${item.note ? `<div class="pg-muted" style="margin-top:3px">${esc(item.note)}</div>` : ""}
                </td>
                <td class="pg-mono" style="font-size:12px;word-break:break-word">${esc(item.tags)}</td>
                <td>
                  <div class="pg-row" style="margin:0;gap:5px">
                    <button class="pg-btn sm" onclick="promptGeneratorPanel.catalogCopy(${idx})" title="复制标签">${ICONS.copy}</button>
                    <button class="pg-btn sm" onclick="promptGeneratorPanel.catalogAppendToNode(${idx})" ${!boundNode ? "disabled" : ""} title="追加到主节点自定义描述">写入主节点</button>
                    <button class="pg-btn sm" onclick="promptGeneratorPanel.catalogAddToEditor(${idx})" title="添加到当前编辑器草稿">进编辑器</button>
                    ${item.category === "character" ? `<button class="pg-btn primary sm" onclick="promptGeneratorPanel.catalogImportCharacter(${idx})">存为角色</button>` : ""}
                  </div>
                </td>
              </tr>
            `).join("") || `<tr><td colspan="3" class="pg-muted" style="text-align:center;padding:28px">没有找到匹配的素材</td></tr>`}
          </tbody>
        </table>
      </div>
      <div class="pg-row" style="justify-content:flex-end;margin-bottom:0">
        <button class="pg-btn sm" onclick="promptGeneratorPanel.pageCatalog(-1)" ${data.offset <= 0 ? "disabled" : ""}>上一页</button>
        <span class="pg-muted pg-mono">第 ${page} / ${totalPages} 页</span>
        <button class="pg-btn sm" onclick="promptGeneratorPanel.pageCatalog(1)" ${data.offset + limit >= data.total ? "disabled" : ""}>下一页</button>
      </div>
    `);
    this.mask.querySelector("#pg-cq").onkeydown = (e) => { if (e.key === "Enter") this.loadCatalog(true); };
    this.mask.querySelector("#pg-ccat").onchange = () => this.loadCatalog(true);
  }

  pageCatalog(delta) {
    this.state.catalogOffset = Math.max(0, (this.state.catalogOffset || 0) + delta * 60);
    this.loadCatalog(false);
  }

  async randomCatalogItem() {
    await this.action(async () => {
      const params = new URLSearchParams({ category: this.state.catalogCategory, query: this.state.catalogQuery });
      const res = await apiRequest(`/catalog/random?${params.toString()}`);
      const item = res.item;
      this.state.catalogRandom = item;
      const boundNode = this.generatorNode();
      const box = this.mask.querySelector("#pg-catalog-random");
      if (box) {
        box.innerHTML = `
          <div class="pg-banner info">
            <div style="min-width:0;flex:1">
              <strong>🎲 随机抽中：${esc(item.name)}</strong>${item.name_zh ? ` <span class="pg-muted">(${esc(item.name_zh)})</span>` : ""}
              <div class="pg-mono" style="font-size:12px;margin-top:3px;word-break:break-word">${esc(item.tags)}</div>
            </div>
            <div class="pg-row" style="margin:0;flex-shrink:0">
              <button class="pg-btn sm" onclick="promptGeneratorPanel.catalogCopy(-1)">${ICONS.copy} 复制</button>
              <button class="pg-btn sm" onclick="promptGeneratorPanel.catalogAppendToNode(-1)" ${!boundNode ? "disabled" : ""}>写入主节点</button>
              <button class="pg-btn sm" onclick="promptGeneratorPanel.catalogAddToEditor(-1)">进编辑器</button>
            </div>
          </div>
        `;
      }
      this.notify(`随机抽中：${item.name}`);
    });
  }

  _catalogItemAt(idx) {
    return idx === -1 ? this.state.catalogRandom : this.state.catalogItems?.[idx];
  }

  async catalogCopy(idx) {
    const item = this._catalogItemAt(idx);
    if (item) await this.copyWithNotice(item.tags, item.name);
  }

  catalogAppendToNode(idx) {
    const item = this._catalogItemAt(idx);
    const node = this.generatorNode();
    if (!item || !node) return;
    const widget = node.widgets?.find((w) => w.name === "custom_description");
    if (!widget) {
      this.notify("主节点未找到 custom_description 控件", true);
      return;
    }
    const existing = String(widget.value || "").trim();
    widget.value = existing ? `${existing}, ${item.tags}` : item.tags;
    app.graph?.setDirtyCanvas(true, true);
    this.notify(`已将「${item.name}」追加到主节点 #${node.id} 的自定义描述`);
  }

  async catalogAddToEditor(idx) {
    const item = this._catalogItemAt(idx);
    if (!item) return;
    await this.action(async () => {
      if (!this.state.editorItem) {
        const history = await apiRequest("/history?limit=1");
        if (history.items.length) {
          this.state.editorItem = (await post("/editor/create", { prompt_data: history.items[0] })).prompt_data;
        } else {
          throw new Error("请先在编辑器生成一条草稿，或直接点击“写入主节点”");
        }
      }
      const catMap = { artist: "style", background: "scene", clothing: "clothing", pose: "pose", composition_style: "style", character: "character" };
      const seg = {
        id: item.id,
        text: item.tags,
        zh: item.tags_zh || item.name_zh || item.name,
        category: catMap[item.category] || "custom",
        slot: item.category,
        weight: 1.0,
        source: "user_specified",
        locked: false,
      };
      const updated = {
        ...this.state.editorItem,
        positive_segments: [...(this.state.editorItem.positive_segments || []), seg],
      };
      await this.updateEditor(this.editorRequest("/editor/edit", { prompt_data: updated }), `已将「${item.name}」加入编辑器草稿`);
    });
  }

  async catalogImportCharacter(idx) {
    const item = this._catalogItemAt(idx);
    if (!item) return;
    await this.action(async () => {
      const res = await post("/catalog/import_character", { item_id: item.id });
      this.notify(`角色已保存：${res.item.character_id}`);
    });
  }

  /* ==================== 词库 ==================== */
  async loadVocabulary() {
    const queryEl = this.mask?.querySelector("#pg-vq");
    const catEl = this.mask?.querySelector("#pg-vcat-filter");
    const enEl = this.mask?.querySelector("#pg-ven-filter");
    if (queryEl) this.state.vocabQuery = queryEl.value;
    if (catEl) this.state.vocabCategory = catEl.value;
    if (enEl) this.state.vocabEnabled = enEl.value;

    const params = new URLSearchParams({ limit: "500" });
    if (this.state.vocabQuery) params.set("query", this.state.vocabQuery);
    if (this.state.vocabCategory) params.set("category", this.state.vocabCategory);
    if (this.state.vocabEnabled === "true" || this.state.vocabEnabled === "false") params.set("enabled", this.state.vocabEnabled);

    const data = await apiRequest(`/vocabulary?${params.toString()}`);
    this.vocab = data.items;
    this.content(`
      <div class="pg-toolbar grow">
        <input id="pg-vq" class="pg-input" placeholder="搜索英文词条或中文释义…" value="${esc(this.state.vocabQuery)}">
        <select id="pg-vcat-filter" class="pg-select">${VOCAB_CATEGORIES.map(([v, label]) => `<option value="${esc(v)}" ${v === this.state.vocabCategory ? "selected" : ""}>${esc(label)}</option>`).join("")}</select>
        <select id="pg-ven-filter" class="pg-select">
          <option value="" ${this.state.vocabEnabled === "" ? "selected" : ""}>全部状态</option>
          <option value="true" ${this.state.vocabEnabled === "true" ? "selected" : ""}>仅已启用</option>
          <option value="false" ${this.state.vocabEnabled === "false" ? "selected" : ""}>仅已停用</option>
        </select>
        <button class="pg-btn" onclick="promptGeneratorPanel.loadVocabulary()">筛选</button>
        <button class="pg-btn primary" onclick="promptGeneratorPanel.editVocabulary()">+ 新增词条</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.showImport('vocabulary')">导入</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.exportVocabulary('json')">JSON</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.exportVocabulary('csv')">CSV</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.exportVocabulary('txt')">TXT</button>
        <span class="pg-badge pg-mono">${data.total} 条 · ${esc(data.manifest.content_sha256.slice(0, 8))}</span>
      </div>
      <div id="pg-import"></div>
      <div class="pg-table-wrap">
        <table class="pg-table">
          <thead><tr><th>词条（EN / ZH）</th><th>类别 / 子类</th><th>等级</th><th>权重</th><th>启用</th><th style="width:140px">操作</th></tr></thead>
          <tbody>
            ${data.items.map((item) => `
              <tr>
                <td><strong>${esc(item.en)}</strong><div class="pg-muted">${esc(item.zh)} · <span class="pg-mono">${esc(item.vocabulary_id)}</span></div></td>
                <td><span class="pg-badge">${esc(item.category)}</span><div class="pg-muted" style="margin-top:3px">${esc(item.subcategory)}</div></td>
                <td>${this.levelBadge(item.content_level)}</td>
                <td class="pg-mono">${item.relative_weight ?? 3}</td>
                <td><label class="pg-switch"><input type="checkbox" ${item.enabled ? "checked" : ""} onchange="promptGeneratorPanel.toggleVocabulary('${esc(item.vocabulary_id)}',this.checked)"></label></td>
                <td>
                  <button class="pg-btn sm" onclick="promptGeneratorPanel.editVocabulary('${esc(item.vocabulary_id)}')">编辑</button>
                  <button class="pg-btn danger sm" onclick="promptGeneratorPanel.deleteVocabulary('${esc(item.vocabulary_id)}')">删除</button>
                </td>
              </tr>
            `).join("") || `<tr><td colspan="6" class="pg-muted" style="text-align:center;padding:28px">没有符合条件的词条</td></tr>`}
          </tbody>
        </table>
      </div>
    `);
    this.mask.querySelector("#pg-vq").onkeydown = (e) => { if (e.key === "Enter") this.loadVocabulary(); };
    this.mask.querySelector("#pg-vcat-filter").onchange = () => this.loadVocabulary();
    this.mask.querySelector("#pg-ven-filter").onchange = () => this.loadVocabulary();
  }

  editVocabulary(id) {
    const old = this.vocab?.find((item) => item.vocabulary_id === id) || {
      vocabulary_id: `voc_custom_${Date.now()}`,
      en: "",
      zh: "",
      category: "appearance_expression",
      subcategory: "custom",
      content_level: "L0",
      relative_weight: 3,
      enabled: true,
      source_type: "custom",
      review_status: "approved",
      version: "1.0.0",
    };
    this.content(`
      <div class="pg-card">
        <div class="pg-card-head">
          <h3>${id ? "编辑词条" : "新增词条"}</h3>
          <button class="pg-btn" onclick="promptGeneratorPanel.loadVocabulary()">返回列表</button>
        </div>
        <div class="pg-form-grid">
          <div class="pg-field"><label>稳定 ID</label><input id="pg-vid" class="pg-input pg-mono" value="${esc(old.vocabulary_id)}" ${id ? "disabled" : ""}></div>
          <div class="pg-field"><label>内容等级</label><select id="pg-vlevel" class="pg-select">${["L0", "L1", "L2", "L3"].map((v) => `<option ${v === old.content_level ? "selected" : ""}>${v}</option>`).join("")}</select></div>
          <div class="pg-field"><label>英文词条</label><input id="pg-ven" class="pg-input" value="${esc(old.en)}"></div>
          <div class="pg-field"><label>中文释义</label><input id="pg-vzh" class="pg-input" value="${esc(old.zh)}"></div>
          <div class="pg-field"><label>类别</label><input id="pg-vcat" class="pg-input" value="${esc(old.category)}" list="pg-vcat-list"><datalist id="pg-vcat-list">${VOCAB_CATEGORIES.filter(([v]) => v).map(([v]) => `<option value="${esc(v)}">`).join("")}</datalist></div>
          <div class="pg-field"><label>子类</label><input id="pg-vsub" class="pg-input" value="${esc(old.subcategory)}"></div>
          <div class="pg-field"><label>相对权重</label><input id="pg-vweight" type="number" class="pg-input" value="${old.relative_weight ?? 3}"></div>
        </div>
        <div class="pg-field full" style="margin-bottom:12px">
          <label>完整 JSON 载荷（保存时以 JSON 为准，可编辑兼容规则、别名等字段）</label>
          <textarea id="pg-vjson" class="pg-input pg-code">${pretty(old)}</textarea>
        </div>
        <div class="pg-row">
          <button class="pg-btn primary" onclick='promptGeneratorPanel.saveVocabulary(${JSON.stringify(id || "")})'>保存词条</button>
          <button class="pg-btn" onclick="promptGeneratorPanel.loadVocabulary()">取消</button>
        </div>
      </div>
    `);
    ["vid", "ven", "vzh", "vcat", "vsub", "vlevel", "vweight"].forEach((key) => {
      const input = this.mask.querySelector(`#pg-${key}`);
      input.onchange = () => {
        try {
          const data = JSON.parse(this.mask.querySelector("#pg-vjson").value);
          const map = { vid: "vocabulary_id", ven: "en", vzh: "zh", vcat: "category", vsub: "subcategory", vlevel: "content_level", vweight: "relative_weight" };
          data[map[key]] = key === "vweight" ? Number(input.value) : input.value;
          this.mask.querySelector("#pg-vjson").value = JSON.stringify(data, null, 2);
        } catch (err) {
          this.notify(`JSON 格式有误：${err.message}`, true);
        }
      };
    });
  }

  async saveVocabulary() {
    await this.action(async () => {
      const entry = JSON.parse(this.mask.querySelector("#pg-vjson").value);
      await post("/vocabulary", { entry });
      await this.loadVocabulary();
      this.notify("词条已保存");
    });
  }
  async toggleVocabulary(id, enabled) {
    await this.action(async () => {
      await post("/vocabulary/enabled", { vocabulary_id: id, enabled });
      this.notify("启用状态已保存");
    });
  }
  async deleteVocabulary(id) {
    const ok = await this.confirmDialog({
      title: "删除词条",
      message: `确定删除词条 ${id}？默认升级不会自动恢复已删除词条，需显式还原。`,
      confirmText: "确认删除",
      danger: true,
    });
    if (!ok) return;
    await this.action(async () => {
      await post("/vocabulary/delete", { vocabulary_id: id, confirmed: true });
      await this.loadVocabulary();
    });
  }
  async exportVocabulary(format) {
    const response = await fetch(`${API_PREFIX}/vocabulary/export?format=${format}`, { headers: { "X-Prompt-Gen-Version": API_VERSION } });
    download(`vocabulary.${format}`, await response.text(), format === "json" ? "application/json" : "text/plain");
  }

  /* ==================== 角色与预设 ==================== */
  async loadResources() {
    const type = this.tab;
    const isChar = type === "characters";
    const data = await apiRequest(`/${type}`);
    this.resources = data.items;
    this.content(`
      <div class="pg-toolbar">
        <button class="pg-btn primary" onclick="promptGeneratorPanel.editResource()">+ 新建${isChar ? "角色" : "预设"}</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.showImport('${type}')">导入</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.exportResource()">导出全部</button>
        <span class="pg-badge pg-mono" style="margin-left:auto">${data.items.length} 个${isChar ? "角色" : "预设"}</span>
      </div>
      <div id="pg-import"></div>
      <div class="pg-grid">
        ${data.items.map((item) => {
          const id = item[isChar ? "character_id" : "preset_id"];
          const tags = isChar
            ? [
                `<span class="pg-badge">${esc(item.adult_status || "unspecified")}${item.age ? ` · ${item.age}岁` : ""}</span>`,
                item.lora?.name ? `<span class="pg-badge accent">LoRA: ${esc(item.lora.name)}</span>` : "",
                `<span class="pg-badge">锁定特征 ${(item.identity_locked_features || []).length}</span>`,
              ]
            : [
                this.levelBadge(item.content_level || "L0"),
                `<span class="pg-badge">${esc(item.output_format || "default")}</span>`,
                (item.scene_preferences || []).length ? `<span class="pg-badge info">场景 ${item.scene_preferences.length}</span>` : "",
              ];
          return `
            <article class="pg-card" style="display:flex;flex-direction:column;justify-content:space-between;margin-bottom:0">
              <div>
                <div class="pg-card-head" style="margin-bottom:6px">
                  <h3>${esc(item.name)}</h3>
                  <span class="pg-badge pg-mono">r${item.revision ?? 1}</span>
                </div>
                <div class="pg-muted pg-mono" style="margin-bottom:8px">${esc(id)} · v${esc(item.version || "1.0.0")}</div>
                <p style="margin:0 0 10px;color:var(--pg-text);opacity:.88;font-size:12.5px">${esc(item.description || item.identity_description || "暂无说明")}</p>
                <div class="pg-row" style="margin:0 0 12px">${tags.filter(Boolean).join("")}</div>
              </div>
              <div class="pg-row" style="margin:0;border-top:1px solid var(--pg-border);padding-top:10px">
                <button class="pg-btn sm" onclick="promptGeneratorPanel.editResource('${esc(id)}')">编辑</button>
                <button class="pg-btn sm" onclick="promptGeneratorPanel.copyResource('${esc(id)}')">复制</button>
                <button class="pg-btn danger sm" style="margin-left:auto" onclick="promptGeneratorPanel.deleteResource('${esc(id)}')">删除</button>
              </div>
            </article>
          `;
        }).join("")}
      </div>
    `);
  }

  editResource(id) {
    const type = this.tab;
    const isChar = type === "characters";
    const idField = isChar ? "character_id" : "preset_id";
    const old = this.resources?.find((item) => item[idField] === id) || (
      isChar
        ? { character_id: `char_custom_${Date.now()}`, name: "新成年角色", description: "", identity_description: "", adult_status: "adult", age: 24, identity_locked_features: [], variable_features: ["clothing", "pose", "expression"], negative_terms: [], lora: { name: "", suggested_weight: 1, inline_enabled: false }, version: "1.0.0" }
        : { preset_id: `preset_custom_${Date.now()}`, name: "新预设", description: "", character_references: [{ character_id: "char_generic", probability: 1.0 }], scene_preferences: [], pose_preferences: [], clothing_preferences: [], style_preferences: [], exclusions: [], content_level: "L0", output_format: "default", version: "1.0.0" }
    );

    const formFields = isChar
      ? `
        <div class="pg-form-grid">
          <div class="pg-field"><label>角色稳定 ID</label><input data-rfield="character_id" class="pg-input pg-mono" value="${esc(old.character_id)}" ${id ? "disabled" : ""}></div>
          <div class="pg-field"><label>显示名称</label><input data-rfield="name" class="pg-input" value="${esc(old.name || "")}"></div>
          <div class="pg-field"><label>成年状态 (adult_status)</label><select data-rfield="adult_status" class="pg-select">${["adult", "unspecified"].map((v) => `<option ${v === old.adult_status ? "selected" : ""}>${v}</option>`).join("")}</select></div>
          <div class="pg-field"><label>年龄（可选）</label><input data-rfield="age" type="number" class="pg-input" value="${old.age ?? ""}"></div>
          <div class="pg-field full"><label>角色说明</label><input data-rfield="description" class="pg-input" value="${esc(old.description || "")}"></div>
          <div class="pg-field full"><label>身份设定 (identity_description)</label><input data-rfield="identity_description" class="pg-input" value="${esc(old.identity_description || "")}"></div>
          <div class="pg-field"><label>LoRA 名称</label><input data-rfield="lora.name" class="pg-input" value="${esc(old.lora?.name || "")}"></div>
          <div class="pg-field"><label>LoRA 建议权重</label><input data-rfield="lora.suggested_weight" type="number" step="0.05" class="pg-input" value="${old.lora?.suggested_weight ?? 1}"></div>
        </div>
      `
      : `
        <div class="pg-form-grid">
          <div class="pg-field"><label>预设稳定 ID</label><input data-rfield="preset_id" class="pg-input pg-mono" value="${esc(old.preset_id)}" ${id ? "disabled" : ""}></div>
          <div class="pg-field"><label>预设名称</label><input data-rfield="name" class="pg-input" value="${esc(old.name || "")}"></div>
          <div class="pg-field"><label>内容等级</label><select data-rfield="content_level" class="pg-select">${["L0", "L1", "L2", "L3"].map((v) => `<option ${v === old.content_level ? "selected" : ""}>${v}</option>`).join("")}</select></div>
          <div class="pg-field"><label>输出格式</label><select data-rfield="output_format" class="pg-select">${["default", "danbooru", "natural_language", "hybrid", "custom"].map((v) => `<option ${v === old.output_format ? "selected" : ""}>${v}</option>`).join("")}</select></div>
          <div class="pg-field full"><label>预设说明</label><input data-rfield="description" class="pg-input" value="${esc(old.description || "")}"></div>
          <div class="pg-field"><label>场景偏好（逗号分隔）</label><input data-rlist="scene_preferences" class="pg-input" value="${esc((old.scene_preferences || []).join(", "))}"></div>
          <div class="pg-field"><label>服装偏好（逗号分隔）</label><input data-rlist="clothing_preferences" class="pg-input" value="${esc((old.clothing_preferences || []).join(", "))}"></div>
          <div class="pg-field"><label>画风偏好（逗号分隔）</label><input data-rlist="style_preferences" class="pg-input" value="${esc((old.style_preferences || []).join(", "))}"></div>
          <div class="pg-field"><label>排除项（逗号分隔）</label><input data-rlist="exclusions" class="pg-input" value="${esc((old.exclusions || []).join(", "))}"></div>
        </div>
      `;

    this.content(`
      <div class="pg-card">
        <div class="pg-card-head">
          <h3>${id ? "编辑" : "新建"}${isChar ? "角色" : "预设"} · 服务端 Schema 校验</h3>
          <button class="pg-btn" onclick="promptGeneratorPanel.loadResources()">返回列表</button>
        </div>
        ${formFields}
        <div class="pg-field full" style="margin-bottom:12px">
          <label>完整结构化 JSON（上方表单同步写入，高级字段可直接修改）</label>
          <textarea id="pg-resource-json" class="pg-input pg-code" style="min-height:340px">${pretty(old)}</textarea>
        </div>
        <div class="pg-row">
          <button class="pg-btn primary" onclick='promptGeneratorPanel.saveResource(${JSON.stringify(id || "")})'>校验并保存</button>
          <button class="pg-btn" onclick="promptGeneratorPanel.loadResources()">取消</button>
        </div>
      </div>
    `);

    const syncJson = (mutator) => {
      try {
        const obj = JSON.parse(this.mask.querySelector("#pg-resource-json").value);
        mutator(obj);
        this.mask.querySelector("#pg-resource-json").value = JSON.stringify(obj, null, 2);
      } catch (err) {
        this.notify(`JSON 解析失败：${err.message}`, true);
      }
    };

    this.mask.querySelectorAll("[data-rfield]").forEach((el) => {
      el.onchange = () => syncJson((obj) => {
        const path = el.dataset.rfield.split(".");
        let val = el.value;
        if (el.type === "number") val = val === "" ? null : Number(val);
        if (path.length === 2) {
          obj[path[0]] = obj[path[0]] || {};
          obj[path[0]][path[1]] = val;
        } else {
          obj[path[0]] = val;
        }
      });
    });

    this.mask.querySelectorAll("[data-rlist]").forEach((el) => {
      el.onchange = () => syncJson((obj) => {
        obj[el.dataset.rlist] = el.value.split(",").map((s) => s.trim()).filter(Boolean);
      });
    });
  }

  async saveResource(id) {
    await this.action(async () => {
      const item = JSON.parse(this.mask.querySelector("#pg-resource-json").value);
      const idField = this.tab === "characters" ? "character_id" : "preset_id";
      const old = this.resources?.find((value) => value[idField] === id);
      await post(`/${this.tab}`, { item, expected_revision: old?.revision });
      await this.loadResources();
      this.notify("资源已保存");
    });
  }

  async copyResource(id) {
    const result = await this.promptDialog({
      title: "复制资源",
      message: `基于 ${id} 创建新副本`,
      fields: [
        { key: "newId", label: "新稳定 ID", defaultValue: `${id}_copy` },
        { key: "newName", label: "新名称", defaultValue: `${id} 副本` },
      ],
      confirmText: "创建副本",
    });
    if (!result || !result.newId) return;
    await this.action(async () => {
      await post(`/${this.tab}/copy`, { resource_id: id, new_id: result.newId, new_name: result.newName || result.newId });
      await this.loadResources();
    });
  }

  async deleteResource(id) {
    const ok = await this.confirmDialog({
      title: "删除资源",
      message: `确定删除 ${id}？已有预设若引用该 ID 将显示缺失警告。`,
      confirmText: "确认删除",
      danger: true,
    });
    if (!ok) return;
    await this.action(async () => {
      await post(`/${this.tab}/delete`, { resource_id: id, confirmed: true });
      await this.loadResources();
    });
  }

  async exportResource() {
    const data = await apiRequest(`/${this.tab}/export`);
    download(`${this.tab}.json`, JSON.stringify(data, null, 2));
  }

  /* ==================== 导入预览 ==================== */
  showImport(kind) {
    this.state.previewKind = kind;
    const container = this.mask.querySelector("#pg-import") || this.mask.querySelector("#pg-content");
    container.innerHTML = `
      <div class="pg-card">
        <div class="pg-card-head">
          <h3>导入 ${esc(kind)} · 先预览冲突，再确认写入</h3>
          <button class="pg-btn sm" onclick="this.closest('.pg-card').remove()">收起</button>
        </div>
        <div class="pg-row">
          <input id="pg-import-file" type="file" class="pg-input" onchange="promptGeneratorPanel.readImportFile(this)">
          <select id="pg-import-format" class="pg-select"><option>json</option><option>csv</option><option>txt</option></select>
          <button class="pg-btn primary" onclick="promptGeneratorPanel.previewImport()">生成冲突预览</button>
        </div>
        <textarea id="pg-import-text" class="pg-input" placeholder="粘贴 JSON / CSV / TXT 内容，或上方选择文件…"></textarea>
        <div id="pg-preview" style="margin-top:10px"></div>
      </div>
    `;
  }
  async readImportFile(input) {
    const file = input.files[0];
    if (file) {
      this.mask.querySelector("#pg-import-text").value = await file.text();
      const ext = file.name.split(".").pop().toLowerCase();
      if (["json", "csv", "txt"].includes(ext)) this.mask.querySelector("#pg-import-format").value = ext;
    }
  }
  async previewImport() {
    const kind = this.state.previewKind;
    const text = this.mask.querySelector("#pg-import-text").value;
    const format = this.mask.querySelector("#pg-import-format").value;
    await this.action(async () => {
      const body = kind === "vocabulary" ? { text, format } : { text };
      this.state.preview = await post(`/${kind}/import_preview`, body);
      this.renderImportPreview();
      this.notify("预览已生成，尚未写入");
    });
  }
  renderImportPreview() {
    const preview = this.state.preview;
    const conflicts = preview.items.filter((item) => item.action === "conflict");
    const adds = preview.items.filter((i) => i.action === "add").length;
    const invalids = preview.items.filter((i) => i.action === "invalid").length;
    this.mask.querySelector("#pg-preview").innerHTML = `
      <div class="pg-row">
        <span class="pg-badge ok">新增 ${adds}</span>
        <span class="pg-badge warn">冲突 ${conflicts.length}</span>
        <span class="pg-badge danger">无效 ${invalids}</span>
      </div>
      ${conflicts.map((item) => `<label class="pg-row"><input type="checkbox" class="pg-overwrite" value="${esc(item.conflict_with || item.history_id || item.resource_id)}"><span>覆盖 ${esc(item.conflict_with || item.history_id || item.resource_id)}</span></label>`).join("")}
      <button class="pg-btn danger" onclick="promptGeneratorPanel.commitImport()">确认提交（未勾选冲突将跳过）</button>
    `;
  }
  async commitImport() {
    const kind = this.state.previewKind;
    const overwriteIds = [...this.mask.querySelectorAll(".pg-overwrite:checked")].map((input) => input.value);
    await this.action(async () => {
      const result = await post(`/${kind}/import_commit`, { preview: this.state.preview, overwrite_ids: overwriteIds, confirmed: true });
      this.state.preview = null;
      this.notify(`导入完成：${JSON.stringify(result)}`);
      await this.refresh();
    });
  }

  /* ==================== 历史 ==================== */
  async loadHistory() {
    const qEl = this.mask?.querySelector("#pg-hq");
    const mEl = this.mask?.querySelector("#pg-hm");
    const lEl = this.mask?.querySelector("#pg-hl");
    const sEl = this.mask?.querySelector("#pg-hs");
    if (qEl) this.state.historyQuery = qEl.value;
    if (mEl) this.state.historyModel = mEl.value;
    if (lEl) this.state.historyLevel = lEl.value;
    if (sEl) this.state.historyState = sEl.value;

    const params = new URLSearchParams({ limit: "200" });
    if (this.state.historyQuery) params.set("query", this.state.historyQuery);
    if (this.state.historyModel) params.set("target_model", this.state.historyModel);
    if (this.state.historyLevel) params.set("content_level", this.state.historyLevel);
    if (this.state.historyState) params.set("state", this.state.historyState);

    const data = await apiRequest(`/history?${params.toString()}`);
    this.state.history = data.items;
    this.content(`
      <div class="pg-toolbar grow">
        <input id="pg-hq" class="pg-input" value="${esc(this.state.historyQuery)}" placeholder="搜索提示词、角色、场景或 ID…">
        <select id="pg-hm" class="pg-select">
          <option value="">全部模型</option>
          ${["Anima", "Krea 2", "MOSS-Image"].map((m) => `<option ${m === this.state.historyModel ? "selected" : ""}>${m}</option>`).join("")}
        </select>
        <select id="pg-hl" class="pg-select">
          <option value="">全部等级</option>
          ${["L0", "L1", "L2", "L3"].map((l) => `<option ${l === this.state.historyLevel ? "selected" : ""}>${l}</option>`).join("")}
        </select>
        <select id="pg-hs" class="pg-select">
          <option value="">全部状态</option>
          ${["generated", "edited", "locked", "validation_failed", "archived"].map((s) => `<option ${s === this.state.historyState ? "selected" : ""}>${s}</option>`).join("")}
        </select>
        <button class="pg-btn" onclick="promptGeneratorPanel.loadHistory()">搜索</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.showImport('history')">导入</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.exportHistory('json')">JSON</button>
        <button class="pg-btn" onclick="promptGeneratorPanel.exportHistory('csv')">CSV</button>
        <span class="pg-badge pg-mono">${data.total} 条</span>
      </div>
      <div id="pg-import"></div>
      <div class="pg-table-wrap">
        <table class="pg-table">
          <thead><tr><th>时间 / ID</th><th>中英文提示词</th><th>模型 / 等级 / 状态</th><th style="width:190px">操作</th></tr></thead>
          <tbody>
            ${data.items.map((item, idx) => `
              <tr>
                <td>
                  <div class="pg-mono" style="font-size:11.5px">${esc((item.history_updated_at || "").replace("T", " ").slice(0, 19))}</div>
                  <div class="pg-muted pg-mono">${esc(item.item_id)} · r${item.revision}</div>
                </td>
                <td>
                  <div style="font-weight:500">${esc((item.positive_prompt_en || "").slice(0, 220))}${(item.positive_prompt_en || "").length > 220 ? "…" : ""}</div>
                  ${item.positive_prompt_zh ? `<div class="pg-muted" style="margin-top:3px">${esc(item.positive_prompt_zh.slice(0, 140))}${item.positive_prompt_zh.length > 140 ? "…" : ""}</div>` : ""}
                </td>
                <td>
                  <div class="pg-row" style="margin:0;gap:4px">
                    <span class="pg-badge accent">${esc(item.target_model)}</span>
                    ${this.levelBadge(item.content_level)}
                    ${this.stateBadge(item.state)}
                  </div>
                </td>
                <td>
                  <div class="pg-row" style="margin:0;gap:5px">
                    <button class="pg-btn sm" onclick="promptGeneratorPanel.copyHistory(${idx})" title="复制正面英文">${ICONS.copy}</button>
                    <button class="pg-btn sm" onclick="promptGeneratorPanel.openHistoryInEditor('${esc(item.history_id)}')">编辑</button>
                    <button class="pg-btn primary sm" onclick="promptGeneratorPanel.reuseHistory('${esc(item.history_id)}')">复用</button>
                    <button class="pg-btn danger sm" onclick="promptGeneratorPanel.deleteHistory('${esc(item.history_id)}')">删除</button>
                  </div>
                </td>
              </tr>
            `).join("") || `<tr><td colspan="4" class="pg-muted" style="text-align:center;padding:28px">暂无符合条件的历史记录</td></tr>`}
          </tbody>
        </table>
      </div>
    `);
    this.mask.querySelector("#pg-hq").onkeydown = (e) => { if (e.key === "Enter") this.loadHistory(); };
    ["#pg-hm", "#pg-hl", "#pg-hs"].forEach((sel) => { this.mask.querySelector(sel).onchange = () => this.loadHistory(); });
  }

  async copyHistory(index) {
    const item = this.state.history?.[index];
    if (item) await this.copyWithNotice(item.positive_prompt_en || "", "正面英文提示词");
  }

  async openHistoryInEditor(id) {
    await this.action(async () => {
      const item = this.state.history.find((value) => value.history_id === id);
      const created = (await post("/editor/create", { prompt_data: item })).prompt_data;
      this.state.editorItem = created;
      this.state.editorItems = [created];
      this.tab = "editor";
      this.render();
      await this.renderEditor();
    });
  }

  async reuseHistory(id) {
    await this.action(async () => {
      const node = this.generatorNode();
      const reused = (await post("/history/reuse", {
        history_id: id,
        workflow_id: activeWorkflowId(),
        node_id: String(node?.id || 0),
        instance_uuid: this.nodeInstance(node),
      })).prompt_data;
      const created = (await post("/editor/create", { prompt_data: reused })).prompt_data;
      this.state.editorItem = created;
      this.state.editorItems = [created];
      this.tab = "editor";
      this.render();
      await this.renderEditor();
      this.notify("已复用历史记录为新草稿");
    });
  }

  async deleteHistory(id) {
    const ok = await this.confirmDialog({
      title: "删除历史记录",
      message: "确定删除该历史记录？此操作不会影响同批次的其他条目。",
      confirmText: "确认删除",
      danger: true,
    });
    if (!ok) return;
    await this.action(async () => {
      await post("/history/delete", { history_id: id, confirmed: true });
      await this.loadHistory();
    });
  }

  async exportHistory(format) {
    const response = await fetch(`${API_PREFIX}/history/export?format=${format}`, { headers: { "X-Prompt-Gen-Version": API_VERSION } });
    download(`prompt_history.${format}`, await response.text(), format === "json" ? "application/json" : "text/csv");
  }

  /* ==================== 编辑器 ==================== */
  async renderEditor() {
    let item = this.state.editorItem;
    if (!item) {
      const history = await apiRequest("/history?limit=1");
      if (history.items.length) {
        item = (await post("/editor/create", { prompt_data: history.items[0] })).prompt_data;
        this.state.editorItem = item;
        this.state.editorItems = [item];
      }
    }

    const boundNode = this.generatorNode();
    const nodeCfg = this.readNodeSettings(boundNode);
    const defaultBatch = boundNode ? nodeCfg.batch_size : 4;
    const defaultModel = nodeCfg.target_model || item?.target_model || "Anima";
    const defaultLevel = nodeCfg.content_level || item?.content_level || "L0";

    const previewControls = `
      <div class="pg-card">
        <div class="pg-card-head" style="margin-bottom:10px">
          <h3>${ICONS.spark} 轻量批次预览与草稿同步</h3>
          <span class="pg-muted">${boundNode ? `已读取主节点 #${esc(boundNode.id)} 参数 (${esc(nodeCfg.target_model)} · ${esc(nodeCfg.content_level)})` : "未连接主节点，使用面板参数"}</span>
        </div>
        <div class="pg-row" style="margin:0">
          <label class="pg-muted">预览条数</label>
          <input id="pg-preview-batch" type="number" min="1" max="100" value="${defaultBatch}" class="pg-input pg-mono" style="width:82px" title="预览批次">
          <label class="pg-muted">目标模型</label>
          <select id="pg-preview-model" class="pg-select">${["Anima", "Krea 2", "MOSS-Image"].map((m) => `<option ${m === defaultModel ? "selected" : ""}>${m}</option>`).join("")}</select>
          <label class="pg-muted">等级上限</label>
          <select id="pg-preview-level" class="pg-select">${["L0", "L1", "L2", "L3"].map((l) => `<option ${l === defaultLevel ? "selected" : ""}>${l}</option>`).join("")}</select>
          <label class="pg-row" style="margin:0;gap:5px;cursor:pointer" title="从 4.2 万 MIT 画师库随机附加一位画师">
            <input id="pg-preview-artist" type="checkbox" ${this.state.randomArtist ? "checked" : ""}>
            <span class="pg-muted">随机画师</span>
          </label>
          <button class="pg-btn primary" onclick="promptGeneratorPanel.generateOffline()">生成真实批次预览并保存草稿</button>
          <button class="pg-btn" onclick="promptGeneratorPanel.syncEditorToNode()" ${!boundNode ? "disabled" : ""}>同步到选中节点</button>
          <button class="pg-btn ghost sm" onclick="promptGeneratorPanel.resetNodeRevision()" ${!boundNode ? "disabled" : ""} title="将主节点的 draft_revision 重置为 0">归零修订</button>
        </div>
        <div class="pg-muted" style="margin-top:8px;font-size:11.5px">提示：主节点“自定义描述”支持 <span class="pg-mono">{选项A|选项B}</span> 与权重 <span class="pg-mono">{3::稀有|普通}</span> 随机展开，可在“素材库”一键追加画师/服装/场景。</div>
      </div>
    `;

    const planSummary = this.state.lastPlan ? `
      <div class="pg-banner info">
        <div>
          <strong>真实批次预览已保存：${this.state.lastPlan.actual_count} / ${this.state.lastPlan.planned_count} 条草稿</strong>
          <div class="pg-muted pg-mono">摘要 ${esc((this.state.lastPlan.preview_digest || "").slice(0, 16))}… · 取消 ${this.state.lastPlan.cancelled ? "是" : "否"} · 拦截 ${this.state.lastPlan.blocked_count || 0}</div>
        </div>
        <span class="pg-badge ok">draft_revision 已更新</span>
      </div>
    ` : "";

    if (!item) {
      this.content(`
        ${previewControls}
        ${planSummary}
        <div class="pg-card" style="text-align:center;padding:40px 20px">
          <h3 style="justify-content:center;margin-bottom:8px">还没有提示词草稿</h3>
          <p class="pg-muted" style="margin:0 0 14px">点击上方“生成真实批次预览并保存草稿”，或前往“历史”页复用已有提示词。</p>
          <button class="pg-btn primary" onclick="promptGeneratorPanel.generateOffline()">立即生成预览</button>
        </div>
      `);
      return;
    }

    const items = this.state.editorItems?.length ? this.state.editorItems : [item];
    const batchStrip = items.length > 1 ? `
      <div class="pg-batch-strip">
        ${items.map((entry, idx) => `<button class="pg-batch-pill ${entry.item_id === item.item_id ? "active" : ""}" onclick="promptGeneratorPanel.selectBatchItem(${idx})">#${idx + 1} · ${esc(entry.content_level || "L0")} · r${entry.revision}</button>`).join("")}
      </div>
    ` : "";

    const segments = item.positive_segments || [];
    const categories = [...new Set(segments.map((s) => s.category).filter(Boolean))];
    const lockSuggestions = [
      ...categories,
      ...segments.map((s) => s.id).filter(Boolean),
      ...(item.characters || []).map((c) => c.character_id).filter(Boolean),
    ];

    const segmentView = this.state.editorRawMode
      ? `
        <textarea id="pg-edit-segments" class="pg-input pg-code" style="min-height:330px">${pretty(segments)}</textarea>
        <div class="pg-row" style="margin-bottom:0">
          <button class="pg-btn primary" onclick="promptGeneratorPanel.saveEditorStructured()">保存结构化 JSON 编辑</button>
        </div>
      `
      : `
        <div class="pg-seg-list">
          ${segments.map((seg, idx) => {
            const isLocked = Boolean(
              seg.locked ||
              (item.locks || []).some((l) =>
                l.scope === "item" ||
                (l.scope === "segment" && l.target_id === seg.id) ||
                (l.scope === "category" && l.target_id === seg.category)
              )
            );
            return `
            <div class="pg-seg-item ${isLocked ? "locked" : ""}">
              <span class="pg-badge accent">${esc(seg.category || "custom")}</span>
              <div class="pg-seg-body">
                <div class="pg-seg-en">${esc(seg.text)} ${seg.weight && seg.weight !== 1 ? `<span class="pg-badge pg-mono">×${seg.weight}</span>` : ""}</div>
                ${seg.zh && seg.zh !== seg.text ? `<div class="pg-seg-zh">${esc(seg.zh)}</div>` : ""}
              </div>
              <button class="pg-btn sm ${isLocked ? "primary" : ""}" onclick="promptGeneratorPanel.toggleSegmentLock(${idx})" title="锁定/解锁此片段">${ICONS.lock}</button>
            </div>
          `;
          }).join("") || `<div class="pg-muted" style="padding:18px;text-align:center">暂无结构化片段</div>`}
        </div>
        <div class="pg-row" style="margin-bottom:0;margin-top:10px">
          <button class="pg-btn primary sm" onclick="promptGeneratorPanel.saveVisualSegments()">保存片段状态</button>
          <span class="pg-muted">点击片段右侧锁图标可快速锁定</span>
        </div>
      `;

    this.content(`
      ${previewControls}
      ${planSummary}
      ${batchStrip}
      <div class="pg-toolbar" style="justify-content:space-between">
        <div class="pg-row" style="margin:0">
          <span class="pg-badge pg-mono">${esc(item.item_id)}</span>
          <span class="pg-badge accent">revision ${item.revision}</span>
          ${this.stateBadge(item.state)}
          <span class="pg-badge">${esc(item.target_model)}</span>
          ${this.levelBadge(item.content_level)}
        </div>
        <button class="pg-btn sm" onclick="promptGeneratorPanel.reloadEditor()">重新加载持久化版本</button>
      </div>

      <div class="pg-split">
        <div class="pg-card">
          <div class="pg-card-head">
            <h3>正面提示词（EN）</h3>
            <div class="pg-row" style="margin:0">
              <span class="pg-muted pg-mono">${(item.positive_prompt_en || "").length} 字符</span>
              <button class="pg-btn sm" onclick="promptGeneratorPanel.copyEditorText('positive_en')">${ICONS.copy} 复制</button>
            </div>
          </div>
          <textarea id="pg-edit-positive" class="pg-input" style="min-height:135px">${esc(item.positive_prompt_en)}</textarea>
          <div class="pg-card-head" style="margin-top:12px">
            <h3>负面提示词（EN）</h3>
            <button class="pg-btn sm" onclick="promptGeneratorPanel.copyEditorText('negative_en')">${ICONS.copy} 复制</button>
          </div>
          <textarea id="pg-edit-negative" class="pg-input" style="min-height:85px">${esc(item.negative_prompt_en)}</textarea>
          <div class="pg-row" style="margin-bottom:0;margin-top:10px">
            <button class="pg-btn primary" onclick="promptGeneratorPanel.saveEditorText()">保存整段文本</button>
          </div>
        </div>

        <div class="pg-card">
          <div class="pg-card-head">
            <h3>结构化片段（${segments.length} 项）</h3>
            <button class="pg-btn sm" onclick="promptGeneratorPanel.toggleEditorRawMode()">${this.state.editorRawMode ? "切换可视化视图" : "高级 JSON 编辑"}</button>
          </div>
          ${segmentView}
        </div>
      </div>

      <div class="pg-split">
        <div class="pg-card">
          <div class="pg-card-head"><h3>锁定与局部重生成</h3></div>
          <div class="pg-row">
            <select id="pg-lock-scope" class="pg-select">
              <option value="item">整条</option>
              <option value="category">类别</option>
              <option value="segment">词条</option>
              <option value="character">角色</option>
            </select>
            <input id="pg-lock-target" class="pg-input" style="flex:1;min-width:150px" list="pg-lock-targets" placeholder="选择或输入 category / segment / character ID">
            <datalist id="pg-lock-targets">${lockSuggestions.map((s) => `<option value="${esc(s)}">`).join("")}</datalist>
            <button class="pg-btn" onclick="promptGeneratorPanel.lockEditor()">${ICONS.lock} 添加锁定</button>
          </div>
          <div class="pg-row">
            <button class="pg-btn" onclick="promptGeneratorPanel.regenerateEditor('item')">整条重生成</button>
            <select id="pg-regen-category" class="pg-select">${["clothing", "pose", "scene", "style", "lighting", "character"].map((c) => `<option>${c}</option>`).join("")}</select>
            <button class="pg-btn" onclick="promptGeneratorPanel.regenerateEditor('category')">仅重生成此类别</button>
          </div>
          <div class="pg-row" style="margin-bottom:0">
            ${(item.locks || []).map((lock) => `<span class="pg-badge warn">${ICONS.lock} ${esc(lock.lock_id)} <button class="pg-btn ghost sm" style="padding:0 4px;color:inherit" onclick="promptGeneratorPanel.unlockEditor('${esc(lock.lock_id)}')" title="解锁">×</button></span>`).join("") || `<span class="pg-muted">当前无锁定项</span>`}
          </div>
        </div>

        <div class="pg-card">
          <div class="pg-card-head">
            <h3>中文对照与校验 / AI 增强</h3>
            <button class="pg-btn sm" onclick="promptGeneratorPanel.copyEditorText('positive_zh')">${ICONS.copy} 复制中文</button>
          </div>
          <p style="margin:0 0 12px;padding:10px;background:var(--pg-well);border:1px solid var(--pg-border);border-radius:8px;font-size:12.5px">${esc(item.positive_prompt_zh || "（暂无中文输出）")}</p>
          <div class="pg-row">
            <button class="pg-btn" onclick="promptGeneratorPanel.validateEditor()">校验并修复</button>
            <button class="pg-btn" onclick="promptGeneratorPanel.aiEditor('polish')">AI 润色</button>
            <button class="pg-btn" onclick="promptGeneratorPanel.aiEditor('translate')">AI 翻译</button>
            <button class="pg-btn primary" onclick="promptGeneratorPanel.syncEditorToNode()" ${!boundNode ? "disabled" : ""}>同步到选中节点</button>
          </div>
          <pre id="pg-editor-report" class="pg-diff">${pretty(item.validation)}</pre>
        </div>
      </div>
    `);
  }

  selectBatchItem(index) {
    const picked = this.state.editorItems?.[index];
    if (!picked) return;
    this.state.editorItem = picked;
    this.renderEditor();
  }

  toggleEditorRawMode() {
    this.state.editorRawMode = !this.state.editorRawMode;
    this.renderEditor();
  }

  async copyEditorText(which) {
    const item = this.state.editorItem;
    if (!item) return;
    const map = {
      positive_en: [item.positive_prompt_en, "正面英文"],
      negative_en: [item.negative_prompt_en, "负面英文"],
      positive_zh: [item.positive_prompt_zh, "正面中文"],
    };
    const [val, label] = map[which] || ["", "内容"];
    await this.copyWithNotice(val, label);
  }

  async toggleSegmentLock(idx) {
    const seg = this.state.editorItem?.positive_segments?.[idx];
    if (!seg) return;
    if (seg.id) {
      const existing = (this.state.editorItem.locks || []).find((l) => l.scope === "segment" && l.target_id === seg.id);
      if (existing) {
        await this.unlockEditor(existing.lock_id);
        return;
      }
      await this.updateEditor(this.editorRequest("/editor/lock", { scope: "segment", target_id: seg.id }), `已锁定片段 ${seg.id}`);
    } else {
      seg.locked = !seg.locked;
      await this.saveVisualSegments();
    }
  }

  async saveVisualSegments() {
    await this.updateEditor(this.editorRequest("/editor/edit", { prompt_data: this.state.editorItem }), "片段状态已持久化");
  }

  editorRequest(path, extra = {}) {
    const item = this.state.editorItem;
    return post(path, {
      context: { workflow_id: item.workflow_id, node_id: String(item.node_id), instance_uuid: item.instance_uuid || "", generation_id: item.generation_id },
      item_id: item.item_id,
      expected_revision: item.revision,
      ...extra,
    });
  }

  async updateEditor(promise, message) {
    await this.action(async () => {
      const updated = (await promise).prompt_data;
      this.state.editorItem = updated;
      if (Array.isArray(this.state.editorItems)) {
        const idx = this.state.editorItems.findIndex((i) => i.item_id === updated.item_id);
        if (idx >= 0) this.state.editorItems[idx] = updated;
      }
      this.syncNodeRevision();
      this.renderHeaderNodePicker();
      await this.renderEditor();
      this.notify(message);
    });
  }

  async reloadEditor() {
    await this.updateEditor(this.editorRequest("/editor/load"), "已加载持久化版本");
  }
  async saveEditorText() {
    const positive = this.mask.querySelector("#pg-edit-positive").value;
    const negative = this.mask.querySelector("#pg-edit-negative").value;
    await this.updateEditor(this.editorRequest("/editor/edit_text", { positive_text: positive, negative_text: negative }), "整段编辑已持久化");
  }
  async saveEditorStructured() {
    await this.action(async () => {
      const item = { ...this.state.editorItem, positive_segments: JSON.parse(this.mask.querySelector("#pg-edit-segments").value) };
      this.state.editorItem = (await this.editorRequest("/editor/edit", { prompt_data: item })).prompt_data;
      this.syncNodeRevision();
      await this.renderEditor();
      this.notify("结构化编辑已持久化");
    });
  }
  async lockEditor() {
    const scope = this.mask.querySelector("#pg-lock-scope").value;
    const target = this.mask.querySelector("#pg-lock-target").value.trim() || "item";
    await this.updateEditor(this.editorRequest("/editor/lock", { scope, target_id: target }), "锁定已保存");
  }
  async unlockEditor(id) {
    await this.updateEditor(this.editorRequest("/editor/unlock", { lock_id: id }), "已解锁");
  }
  async regenerateEditor(mode) {
    await this.updateEditor(this.editorRequest("/editor/regenerate", { mode, category: this.mask.querySelector("#pg-regen-category").value }), "局部重生成完成，其他条目未改变");
  }
  async validateEditor() {
    await this.action(async () => {
      const result = await post("/validator", { operation: "repair", prompt_data: this.state.editorItem, auto_correct: true });
      this.state.editorItem = result.prompt_data;
      await this.updateEditor(this.editorRequest("/editor/edit", { prompt_data: this.state.editorItem }), "校验结果已持久化");
      const reportEl = this.mask.querySelector("#pg-editor-report");
      if (reportEl) reportEl.textContent = JSON.stringify(result, null, 2);
    });
  }
  async aiEditor(task) {
    await this.action(async () => {
      const result = await post("/ai/assist", { prompt_data: this.state.editorItem, task, instruction: "保持所有锁定内容，改善连贯性" });
      this.state.editorItem = result.prompt_data;
      await this.updateEditor(
        this.editorRequest("/editor/edit", { prompt_data: this.state.editorItem }),
        result.operation.success ? "AI 结果已校验并持久化" : "AI 失败，原始草稿未改变",
      );
      const reportEl = this.mask.querySelector("#pg-editor-report");
      if (reportEl) reportEl.textContent = JSON.stringify(result.operation, null, 2);
    });
  }

  async generateOffline() {
    await this.action(async () => {
      const node = this.generatorNode();
      const nodeCfg = this.readNodeSettings(node);
      const batchSize = Math.max(1, Math.min(100, Number(this.mask.querySelector("#pg-preview-batch")?.value || nodeCfg.batch_size || 1)));
      const targetModel = this.mask.querySelector("#pg-preview-model")?.value || nodeCfg.target_model || "Anima";
      const contentLevel = this.mask.querySelector("#pg-preview-level")?.value || nodeCfg.content_level || "L0";
      const randomArtist = Boolean(this.mask.querySelector("#pg-preview-artist")?.checked);
      this.state.randomArtist = randomArtist;
      const settings = {
        ...nodeCfg,
        target_model: targetModel,
        content_level: contentLevel,
        batch_size: batchSize,
        random_artist: randomArtist,
        master_seed: nodeCfg.seed_mode === "fixed" && node ? nodeCfg.master_seed : (Date.now() % 1000000),
        workflow_id: activeWorkflowId(),
        node_id: String(node?.id || 0),
        instance_uuid: this.nodeInstance(node),
      };
      const result = await post("/generate", { settings });
      const createdItems = [];
      for (const item of result.items) {
        const res = await post("/editor/create", { prompt_data: item });
        createdItems.push(res.prompt_data || item);
      }
      this.state.editorItems = createdItems;
      this.state.editorItem = createdItems[0] || null;
      this.state.lastPlan = result.generation_plan;
      this.syncNodeRevision();
      this.renderHeaderNodePicker();
      await this.renderEditor();
      this.notify(`已生成并保存 ${createdItems.length} 条草稿`);
    });
  }

  /* ==================== AI / 适配器 ==================== */
  async loadAI() {
    const [providers, adapters] = await Promise.all([apiRequest("/providers"), apiRequest("/adapters")]);
    this.state.providers = providers.providers;
    this.providerId = providers.providers[providers.active_provider_id] ? providers.active_provider_id : (Object.keys(providers.providers)[0] || "default");
    const current = providers.providers[this.providerId] || { enabled: false, name: "默认 Provider", base_url: "http://127.0.0.1:11434/v1", model: "", timeout_seconds: 30, max_tokens: 2048, retries: 1 };
    const options = Object.keys(providers.providers).length
      ? Object.keys(providers.providers).map((id) => `<option value="${esc(id)}" ${id === this.providerId ? "selected" : ""}>${esc(providers.providers[id].name || id)} (${esc(id)})</option>`).join("")
      : `<option value="default">默认 Provider</option>`;

    this.content(`
      <div class="pg-split">
        <div class="pg-card">
          <div class="pg-card-head">
            <h3>OpenAI-compatible Provider 档案</h3>
            <span class="pg-badge ${current.enabled ? "ok" : ""}">${current.enabled ? "已启用" : "默认关闭（离线回退）"}</span>
          </div>
          <div class="pg-row" style="margin-top:0">
            <select id="pg-ai-profile" class="pg-select" style="flex:1" onchange="promptGeneratorPanel.switchProvider(this.value)">${options}</select>
            <button class="pg-btn" onclick="promptGeneratorPanel.newProvider()">+ 新建档案</button>
          </div>
          <div class="pg-form-grid">
            <div class="pg-field"><label>显示名称</label><input id="pg-ai-name" class="pg-input" value="${esc(current.name || this.providerId)}"></div>
            <div class="pg-field"><label>启用 AI 增强</label><div style="padding-top:6px"><label class="pg-switch"><input id="pg-ai-enabled" type="checkbox" ${current.enabled ? "checked" : ""}></label></div></div>
            <div class="pg-field full"><label>Base URL</label><input id="pg-ai-url" class="pg-input pg-mono" value="${esc(current.base_url)}"></div>
            <div class="pg-field"><label>模型名称</label><input id="pg-ai-model" class="pg-input pg-mono" value="${esc(current.model)}"></div>
            <div class="pg-field"><label>API Key ${current.api_key_configured ? '<span class="pg-badge ok">DPAPI 已保存</span>' : ""}</label><input id="pg-ai-key" type="password" class="pg-input" placeholder="${current.api_key_configured ? "留空保持现有密文" : "不写入明文配置"}"></div>
            <div class="pg-field"><label>超时（秒）</label><input id="pg-ai-timeout" type="number" class="pg-input" value="${current.timeout_seconds}"></div>
            <div class="pg-field"><label>重试次数</label><input id="pg-ai-retries" type="number" class="pg-input" value="${current.retries}"></div>
            <div class="pg-field"><label>Max Tokens</label><input id="pg-ai-tokens" type="number" class="pg-input" value="${current.max_tokens}"></div>
          </div>
          <div class="pg-row">
            <button class="pg-btn primary" onclick="promptGeneratorPanel.saveProvider()">加密保存配置</button>
            <button class="pg-btn" onclick="promptGeneratorPanel.testProvider()">真实连接测试</button>
          </div>
          <pre id="pg-ai-test" class="pg-diff">点击“真实连接测试”后才会访问配置的 /models 端点。</pre>
          <p class="pg-muted" style="margin:10px 0 0">密钥使用 Windows DPAPI 加密；不会写入历史、日志、工作流、备份或图片元数据。</p>
        </div>

        <div class="pg-card">
          <div class="pg-card-head"><h3>模型 Adapter 配置（${adapters.items.length}）</h3></div>
          <div style="display:flex;flex-direction:column;gap:10px">
            ${adapters.items.map((item) => `
              <article class="pg-card" style="background:var(--pg-well);margin-bottom:0">
                <div class="pg-card-head" style="margin-bottom:6px">
                  <strong>${esc(item.target_model)}</strong>
                  <span class="pg-badge accent">${esc(item.organization || "Adapter")}</span>
                </div>
                <div class="pg-row" style="margin:0 0 6px">
                  <span class="pg-badge pg-mono">权重 ${esc(item.weight_syntax)}</span>
                  <span class="pg-badge pg-mono">上限 ${item.max_characters} 字符</span>
                </div>
                <div class="pg-warn" style="font-size:12px">${esc(item.official_verification)}</div>
              </article>
            `).join("")}
          </div>
        </div>
      </div>
    `);
  }

  async saveProvider() {
    const value = (id) => this.mask.querySelector(id).value;
    const config = {
      enabled: this.mask.querySelector("#pg-ai-enabled").checked,
      name: value("#pg-ai-name"),
      base_url: value("#pg-ai-url"),
      model: value("#pg-ai-model"),
      timeout_seconds: Number(value("#pg-ai-timeout")),
      retries: Number(value("#pg-ai-retries")),
      max_tokens: Number(value("#pg-ai-tokens")),
    };
    await this.action(async () => {
      await post("/providers", { provider_id: this.providerId, config, api_key: value("#pg-ai-key") || null });
      await post("/providers/switch", { provider_id: this.providerId });
      await this.loadAI();
      this.notify("Provider 档案已保存并切换；明文密钥未回显");
    });
  }

  async switchProvider(id) {
    await this.action(async () => {
      await post("/providers/switch", { provider_id: id });
      this.providerId = id;
      await this.loadAI();
      this.notify(`当前 AI 档案：${id}`);
    });
  }

  async newProvider() {
    const result = await this.promptDialog({
      title: "新建 Provider 档案",
      fields: [{ key: "id", label: "新档案 ID（字母、数字、._-）", defaultValue: `provider_${Date.now()}` }],
      confirmText: "创建档案",
    });
    if (!result || !result.id) return;
    await this.action(async () => {
      await post("/providers", {
        provider_id: result.id,
        config: { enabled: false, name: result.id, base_url: "http://127.0.0.1:11434/v1", model: "", timeout_seconds: 30, max_tokens: 2048, retries: 1 },
      });
      await post("/providers/switch", { provider_id: result.id });
      this.providerId = result.id;
      await this.loadAI();
    });
  }

  async testProvider() {
    await this.action(async () => {
      const result = await post("/providers/test", { provider_id: this.providerId });
      this.mask.querySelector("#pg-ai-test").textContent = JSON.stringify(result, null, 2);
      this.notify(result.success ? "真实 Provider 连接成功" : `连接测试未通过：${result.status}`, !result.success);
    });
  }

  /* ==================== 状态日志 ==================== */
  async loadStatus() {
    const levelEl = this.mask?.querySelector("#pg-log-level");
    const queryEl = this.mask?.querySelector("#pg-log-query");
    if (levelEl) this.state.logLevel = levelEl.value;
    if (queryEl) this.state.logQuery = queryEl.value;

    const logParams = new URLSearchParams({ limit: "300" });
    if (this.state.logLevel) logParams.set("level", this.state.logLevel);
    if (this.state.logQuery) logParams.set("query", this.state.logQuery);

    const [sessions, logs] = await Promise.all([apiRequest("/status/sessions"), apiRequest(`/logs?${logParams.toString()}`)]);
    this.content(`
      <div class="pg-card">
        <div class="pg-card-head">
          <h3>真实运行会话（${sessions.items.length}）</h3>
          <button class="pg-btn sm" onclick="promptGeneratorPanel.loadStatus()">刷新</button>
        </div>
        <div class="pg-table-wrap" style="max-height:220px">
          <table class="pg-table">
            <thead><tr><th>隔离键（workflow / node / generation）</th><th>状态</th><th>进度</th><th>错误</th><th style="width:90px">操作</th></tr></thead>
            <tbody>
              ${sessions.items.map((item) => `
                <tr>
                  <td class="pg-mono">${esc(item.workflow_id)} / ${esc(item.node_id)}<div class="pg-muted">${esc(item.generation_id)}</div></td>
                  <td><span class="pg-badge ${item.status === "failed" ? "danger" : item.status === "completed" ? "ok" : "info"}">${esc(item.status || "idle")}${item.cancelled ? " / cancelled" : ""}</span></td>
                  <td class="pg-mono">${item.completed_count || 0} / ${item.planned_count || 0}</td>
                  <td class="pg-error">${esc(item.error || "")}</td>
                  <td><button class="pg-btn danger sm" onclick='promptGeneratorPanel.cancelSession(${JSON.stringify([item.workflow_id, item.node_id, item.generation_id])})'>取消</button></td>
                </tr>
              `).join("") || `<tr><td colspan="5" class="pg-muted" style="text-align:center;padding:20px">当前没有活动或保留的会话</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="pg-card">
        <div class="pg-card-head">
          <h3>状态日志 ${logs.write_error ? `<span class="pg-badge danger">${esc(logs.write_error)}</span>` : ""}</h3>
          <span class="pg-badge pg-mono">${logs.items.length} 条</span>
        </div>
        <div class="pg-toolbar grow">
          <input id="pg-log-query" class="pg-input" value="${esc(this.state.logQuery)}" placeholder="搜索事件或日志详情…">
          <select id="pg-log-level" class="pg-select">
            <option value="">全部级别</option>
            ${["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((v) => `<option ${v === this.state.logLevel ? "selected" : ""}>${v}</option>`).join("")}
          </select>
          <button class="pg-btn" onclick="promptGeneratorPanel.filterLogs()">筛选</button>
          <button class="pg-btn" onclick="promptGeneratorPanel.exportLogs('json')">JSON</button>
          <button class="pg-btn" onclick="promptGeneratorPanel.exportLogs('txt')">TXT</button>
        </div>
        <div id="pg-log-list" class="pg-scroll" style="background:var(--pg-well);border:1px solid var(--pg-border);border-radius:8px">
          ${this.renderLogRows(logs.items)}
        </div>
      </div>
    `);
    this.mask.querySelector("#pg-log-query").onkeydown = (e) => { if (e.key === "Enter") this.filterLogs(); };
    this.mask.querySelector("#pg-log-level").onchange = () => this.filterLogs();
  }

  renderLogRows(items) {
    if (!items.length) return `<div class="pg-muted" style="text-align:center;padding:24px">暂无日志记录</div>`;
    const lvlClass = { INFO: "info", WARNING: "warn", ERROR: "danger", CRITICAL: "danger", DEBUG: "" };
    return items.map((item) => `
      <div class="pg-log-row">
        <div class="pg-row" style="margin:0 0 3px">
          <span class="pg-badge ${lvlClass[item.level] || ""}">${esc(item.level)}</span>
          <span class="pg-muted pg-mono">${esc(item.timestamp)}</span>
          <strong>${esc(item.event)}</strong>
        </div>
        <div class="pg-muted pg-mono" style="word-break:break-all">${esc(JSON.stringify(item.details))}</div>
      </div>
    `).join("");
  }

  async cancelSession(args) {
    await this.action(async () => {
      await post("/status/cancel", { workflow_id: args[0], node_id: args[1], generation_id: args[2] });
      await this.loadStatus();
    });
  }

  async filterLogs() {
    const level = this.mask.querySelector("#pg-log-level").value;
    const query = this.mask.querySelector("#pg-log-query")?.value || "";
    this.state.logLevel = level;
    this.state.logQuery = query;
    const params = new URLSearchParams({ limit: "300" });
    if (level) params.set("level", level);
    if (query) params.set("query", query);
    const data = await apiRequest(`/logs?${params.toString()}`);
    this.mask.querySelector("#pg-log-list").innerHTML = this.renderLogRows(data.items);
  }

  async exportLogs(format) {
    const response = await fetch(`${API_PREFIX}/logs/export?format=${format}`, { headers: { "X-Prompt-Gen-Version": API_VERSION } });
    download(`prompt_generator_logs.${format}`, await response.text(), format === "json" ? "application/json" : "text/plain");
  }

  /* ==================== 数据管理 ==================== */
  async loadData() {
    const [health, backups, settings] = await Promise.all([apiRequest("/data/health"), apiRequest("/data/backups"), apiRequest("/settings")]);
    this.content(`
      <div class="pg-grid">
        <div class="pg-card">
          <div class="pg-card-head">
            <h3>SQLite 数据库健康</h3>
            <span class="pg-badge ${health.healthy ? "ok" : "danger"}">${health.healthy ? "健康" : "异常"}</span>
          </div>
          <div class="pg-metrics">
            <div class="pg-metric"><div class="pg-metric-k">状态</div><div class="pg-metric-v ${health.healthy ? "pg-ok" : "pg-error"}">${health.healthy ? "Healthy" : "Unhealthy"}</div></div>
            <div class="pg-metric"><div class="pg-metric-k">校验结果</div><div class="pg-metric-v pg-mono">${esc(health.result || "ok")}</div></div>
            <div class="pg-metric"><div class="pg-metric-k">日志模式</div><div class="pg-metric-v pg-mono">${esc(health.journal_mode || "wal")}</div></div>
          </div>
          <div class="pg-row" style="margin-bottom:0">
            <button class="pg-btn primary" onclick="promptGeneratorPanel.createBackup(false)">创建完整备份</button>
            <button class="pg-btn" onclick="promptGeneratorPanel.createBackup(true)">含缓存备份</button>
          </div>
        </div>

        <div class="pg-card">
          <div class="pg-card-head"><h3>全局默认设置</h3></div>
          <div class="pg-form-grid">
            <div class="pg-field"><label>随机程度</label><select id="pg-set-random" class="pg-select">${["Low", "Medium", "High"].map((v) => `<option ${v === settings.randomness ? "selected" : ""}>${v}</option>`).join("")}</select></div>
            <div class="pg-field"><label>姿势多样性</label><select id="pg-set-pose" class="pg-select">${["Low", "Medium", "High"].map((v) => `<option ${v === settings.pose_diversity ? "selected" : ""}>${v}</option>`).join("")}</select></div>
            <div class="pg-field"><label>姿势相似度阈值 (0~1)</label><input id="pg-set-threshold" type="number" step="0.01" min="0" max="1" class="pg-input" value="${settings.pose_similarity_threshold}"></div>
            <div class="pg-field"><label>资源提示批次</label><input id="pg-set-warning" type="number" min="1" max="2000" class="pg-input" value="${settings.resource_warning_batch_size}"></div>
            <div class="pg-field"><label>日志保留天数</label><input id="pg-set-log-days" type="number" min="1" max="3650" class="pg-input" value="${settings.log_retention_days}"></div>
            <div class="pg-field"><label>单日志上限 (MiB)</label><input id="pg-set-log-mb" type="number" min="1" max="64" class="pg-input" value="${Math.round(settings.log_max_bytes / 1048576)}"></div>
          </div>
          <button class="pg-btn primary" onclick="promptGeneratorPanel.saveSettings()">保存默认设置</button>
        </div>
      </div>

      <div class="pg-card">
        <div class="pg-card-head">
          <h3>备份完整性校验与恢复</h3>
          <span class="pg-badge pg-mono">${backups.items.length} 个备份</span>
        </div>
        <div class="pg-table-wrap" style="max-height:300px">
          <table class="pg-table">
            <thead><tr><th>备份文件名</th><th>大小</th><th>校验状态</th><th style="width:120px">操作</th></tr></thead>
            <tbody>
              ${backups.items.map((item) => `
                <tr>
                  <td class="pg-mono">${esc(item.name)}</td>
                  <td class="pg-mono">${(item.size / 1024).toFixed(1)} KiB</td>
                  <td><span class="pg-badge ${item.verified ? "ok" : "danger"}">${item.verified ? "校验完整" : "已损坏"}</span></td>
                  <td><button class="pg-btn danger sm" onclick='promptGeneratorPanel.restoreBackup(${JSON.stringify(item.path)})'>确认恢复</button></td>
                </tr>
              `).join("") || `<tr><td colspan="4" class="pg-muted" style="text-align:center;padding:24px">尚无备份，可点击上方“创建完整备份”</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `);
  }

  async createBackup(includeCache) {
    await this.action(async () => {
      const result = await post("/data/backup", { include_cache: includeCache });
      await this.loadData();
      this.notify(`备份完成并通过校验：${result.backup_id}`);
    });
  }

  async restoreBackup(path) {
    const ok = await this.confirmDialog({
      title: "恢复备份数据",
      message: "恢复会替换备份内包含的数据文件。系统会先自动创建当前数据的安全备份。确定继续？",
      confirmText: "确认恢复",
      danger: true,
    });
    if (!ok) return;
    await this.action(async () => {
      await post("/data/restore", { path, confirmed: true });
      await this.loadData();
      this.notify("恢复完成且数据库健康");
    });
  }

  async saveSettings() {
    const body = {
      randomness: this.mask.querySelector("#pg-set-random").value,
      pose_diversity: this.mask.querySelector("#pg-set-pose").value,
      pose_similarity_threshold: Number(this.mask.querySelector("#pg-set-threshold").value),
      resource_warning_batch_size: Number(this.mask.querySelector("#pg-set-warning").value),
      log_retention_days: Number(this.mask.querySelector("#pg-set-log-days").value),
      log_max_bytes: Number(this.mask.querySelector("#pg-set-log-mb").value) * 1048576,
    };
    await this.action(async () => {
      await post("/settings", body);
      this.notify("默认设置已保存");
    });
  }
}

function ensurePanel() {
  if (!window.promptGeneratorPanel) {
    new PromptGeneratorPanel();
  }
  return window.promptGeneratorPanel;
}

const NODE_TAB_MAP = {
  PromptGenerator: "editor",
  PromptEditor: "editor",
  CharacterProfile: "characters",
  PromptPreset: "presets",
  VocabularyLoader: "vocabulary",
  AIPromptAssistant: "ai",
  StatusMonitor: "status",
  Logger: "status",
};

app.registerExtension({
  name: "comfyui_ai_prompt_generator.core",
  async setup() {
    const panel = ensurePanel();
    try {
      const version = await apiRequest("/version");
      if (version.api_version.split(".")[0] !== API_VERSION.split(".")[0]) {
        throw new Error(`前后端版本不兼容：前端 ${API_VERSION}，后端 ${version.api_version}`);
      }
      panel.pluginVersion = version.plugin_version || "";
      panel.connectionError = null;
      console.info(`ComfyUI AI Prompt Generator ${version.plugin_version} 已连接`);
    } catch (error) {
      panel.connectionError = error.message;
      console.error("[ComfyUI AI Prompt Generator] 连接失败:", error);
      app.extensionManager?.toast?.add?.({
        severity: "warn",
        summary: "提示词生成器后端未连接",
        detail: error.message,
        life: 5000,
      });
    }
  },
  async afterRegisterNodeDef(nodeType, nodeData) {
    const defaultTab = NODE_TAB_MAP[nodeData.name];
    if (!defaultTab) return;

    const origMenu = nodeType.prototype.getExtraMenuOptions;
    nodeType.prototype.getExtraMenuOptions = function (_, options) {
      origMenu?.apply(this, arguments);
      options.push(null, {
        content: "提示词生成器工作台",
        has_submenu: true,
        submenu: {
          options: [
            { content: "编辑器（预览与锁定）", callback: () => ensurePanel().open("editor", this) },
            { content: "素材库（6万+离线词条）", callback: () => ensurePanel().open("catalog", this) },
            { content: "词库管理", callback: () => ensurePanel().open("vocabulary", this) },
            { content: "角色模板", callback: () => ensurePanel().open("characters", this) },
            { content: "提示词预设", callback: () => ensurePanel().open("presets", this) },
            { content: "生成历史", callback: () => ensurePanel().open("history", this) },
            { content: "AI / 适配器", callback: () => ensurePanel().open("ai", this) },
            { content: "状态日志", callback: () => ensurePanel().open("status", this) },
            { content: "数据管理", callback: () => ensurePanel().open("data", this) },
            ...(nodeData.name === "PromptGenerator"
              ? [null, {
                  content: "重置草稿修订 (draft_revision = 0)",
                  callback: () => {
                    const widget = this.widgets?.find((w) => w.name === "draft_revision");
                    if (widget) {
                      widget.value = 0;
                      app.graph?.setDirtyCanvas(true, true);
                    }
                  },
                }]
              : []),
          ],
        },
      });
    };

    if (nodeData.name !== "PromptGenerator") return;

    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      created?.apply(this, args);
      const uuidWidget = this.widgets?.find((value) => value.name === "instance_uuid");
      if (uuidWidget && !uuidWidget.value) uuidWidget.value = uuid();
      this.properties = { ...(this.properties || {}), prompt_generator_instance_uuid: uuidWidget?.value || uuid() };

      if (!this.widgets?.some((w) => w._pgLauncher)) {
        const btn = this.addWidget(
          "button",
          "打开提示词工作台",
          null,
          () => ensurePanel().open("editor", this),
          { serialize: false, label: "✨ 打开提示词工作台" },
        );
        if (btn) btn._pgLauncher = true;
      }

      const minSize = this.computeSize?.();
      if (minSize && this.size && this.size[1] < minSize[1]) {
        this.setSize?.([Math.max(this.size[0], minSize[0]), minSize[1]]);
      }

      const origDbl = this.onDblClick;
      this.onDblClick = function (...dblArgs) {
        const handled = origDbl?.apply(this, dblArgs);
        if (handled) return handled;
        const panel = ensurePanel();
        panel.state.editorItem = null;
        panel.open("editor", this);
        return true;
      };
    };

    const configured = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function (...args) {
      configured?.apply(this, args);
      const minSize = this.computeSize?.();
      if (minSize && this.size && this.size[1] < minSize[1]) {
        this.setSize?.([this.size[0], minSize[1]]);
      }
    };
  },
});
