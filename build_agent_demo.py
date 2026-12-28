"""Build a self-contained HTML viewer for ReAct traces.

Usage:
    PYTHONUTF8=1 python build_agent_demo.py
Reads docs/agent_runs/*.json, writes ui_demo/agent_demo.html.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "docs" / "agent_runs"
OUT = ROOT / "ui_demo" / "agent_demo.html"

TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ReAct 工具调用回放 · 引用调研智能体</title>
<style>
:root{--bg:#f5f7fb;--card:#fff;--ink:#1e293b;--muted:#64748b;--line:#e2e8f0;--blue:#1d4ed8;--teal:#0f766e;--amber:#b45309}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei","Segoe UI",system-ui,sans-serif;font-size:14px}
header{padding:28px 36px 16px;border-bottom:1px solid var(--line);background:#fff}
header h1{margin:0 0 6px;font-size:22px}
header p{margin:0;color:var(--muted);font-size:13px;line-height:1.6}
.layout{display:grid;grid-template-columns:260px 1fr;gap:18px;padding:20px 36px 60px;max-width:1400px;margin:0 auto}
.side{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px;height:fit-content;position:sticky;top:16px}
.side h2{font-size:12px;color:var(--muted);margin:6px 6px 8px;font-weight:600;letter-spacing:.04em}
button.run{display:block;width:100%;text-align:left;border:1px solid transparent;background:#f8fafc;border-radius:9px;padding:10px 11px;margin-bottom:8px;cursor:pointer;font:inherit;color:var(--ink)}
button.run:hover{background:#eef2ff}
button.run.active{border-color:#93c5fd;background:#eff6ff}
button.run b{display:block;font-size:13px;margin-bottom:3px}
button.run span{font-size:11px;color:var(--muted)}
.main{min-width:0}
.headcard{background:#fff;border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:16px}
.headcard h2{margin:0 0 8px;font-size:17px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
.chip{font-size:12px;border-radius:999px;padding:2px 9px;background:#eef2ff;color:#3730a3}
.chip.teal{background:#ccfbf1;color:#115e59}
.chip.amber{background:#fef3c7;color:#92400e}
.task{color:#334155;line-height:1.65;margin:6px 0 0}
.step{background:#fff;border:1px solid var(--line);border-radius:12px;margin-bottom:12px;overflow:hidden;box-shadow:0 2px 6px rgba(15,23,42,.04)}
.step .bar{display:flex;align-items:center;gap:10px;padding:10px 14px;background:#f8fafc;border-bottom:1px solid var(--line);font-size:12px;color:var(--muted)}
.step .num{background:var(--blue);color:#fff;border-radius:999px;width:22px;height:22px;display:inline-flex;align-items:center;justify-content:center;font-weight:700}
.step.finish .num{background:var(--teal)}
.step .body{padding:14px 16px}
.row{margin-bottom:10px}
.row:last-child{margin-bottom:0}
.label{font-size:11px;font-weight:700;letter-spacing:.05em;color:var(--muted);margin-bottom:4px}
.thought{line-height:1.65}
.action{display:inline-block;background:#1e293b;color:#fff;border-radius:7px;padding:3px 9px;font-family:Consolas,monospace;font-size:12.5px}
.args{color:#475569;font-family:Consolas,monospace;font-size:12px;word-break:break-all;margin-left:6px}
pre.obs{margin:0;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:10px 12px;white-space:pre-wrap;word-break:break-word;font-size:12px;line-height:1.55;max-height:260px;overflow:auto}
details summary{cursor:pointer;color:var(--blue);font-size:12px}
.answer{background:#ecfdf5;border:1px solid #a7f3d0;border-radius:12px;padding:16px 18px;line-height:1.75;white-space:pre-wrap}
.review{background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:10px 14px;margin-top:10px;color:#78350f;font-size:13px;line-height:1.6}
.footer{color:#94a3b8;font-size:12px;text-align:center;padding:10px}
@media(max-width:900px){.layout{grid-template-columns:1fr;padding:14px}.side{position:static}}
</style>
</head>
<body>
<header>
  <h1>ReAct 工具调用回放</h1>
  <p>同一个控制器循环：<b>Thought → Action → Observation → … → Finish</b>。工具底层复用现有确定性证据表、共同作者补查与表格联合规则；模型只决定下一步查什么、何时停止、是否转人工复核。</p>
</header>
<div class="layout">
  <aside class="side"><h2>选择回放</h2><div id="runs"></div></aside>
  <main class="main" id="main"></main>
</div>
<div class="footer">离线自包含页面 · 数据来自 docs/agent_runs/*.json</div>
<script>
const RUNS = __DATA__;
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pretty = o => { try { return JSON.stringify(o, null, 2); } catch(e){ return String(o); } };
let current = 0;

function renderSide(){
  const el = document.getElementById('runs');
  el.innerHTML = RUNS.map((r,i)=>`<button class="run ${i===current?'active':''}" data-i="${i}">
      <b>${esc(r.short_title || r.id)}</b>
      <span>${esc(r.controller === 'llm' ? 'LLM 控制器' : '离线脚本')} · ${r.steps.filter(s=>s.action && s.action!=='finish').length} 次工具调用</span>
    </button>`).join('');
  el.querySelectorAll('button.run').forEach(b=>b.onclick=()=>{current=+b.dataset.i; renderSide(); renderMain();});
}

function renderMain(){
  const r = RUNS[current];
  const toolCount = r.steps.filter(s=>s.action && s.action!=='finish').length;
  let html = `<div class="headcard">
    <h2>${esc(r.short_title || r.id)}</h2>
    <div class="chips">
      <span class="chip">${esc(r.controller === 'llm' ? 'LLM ReAct' : 'Scripted baseline')}</span>
      ${r.model ? `<span class="chip">${esc(r.model)}</span>` : ''}
      <span class="chip teal">${esc(r.status)}</span>
      <span class="chip amber">${toolCount} 次工具调用</span>
      ${r.review_requests && r.review_requests.length ? `<span class="chip amber">${r.review_requests.length} 条转人工复核</span>` : ''}
    </div>
    <p class="task">${esc(r.task)}</p>
  </div>`;
  r.steps.forEach((s, idx)=>{
    if(s.error){ html += `<div class="step"><div class="bar"><span class="num">${esc(s.step||idx+1)}</span>error</div><div class="body"><pre class="obs">${esc(s.error)}</pre></div></div>`; return; }
    const isFinish = s.action === 'finish';
    html += `<div class="step ${isFinish?'finish':''}">
      <div class="bar"><span class="num">${esc(s.step ?? idx+1)}</span>${isFinish ? 'Finish' : 'Tool step'}${s.cached ? ' · cached' : ''}</div>
      <div class="body">
        <div class="row"><div class="label">THOUGHT</div><div class="thought">${esc(s.thought || '（无）')}</div></div>
        <div class="row"><div class="label">ACTION</div><span class="action">${esc(s.action)}</span><span class="args">${esc(JSON.stringify(s.action_input || {}))}</span></div>
        ${isFinish ? '' : `<div class="row"><div class="label">OBSERVATION</div><pre class="obs">${esc(pretty(s.observation))}</pre></div>`}
      </div>
    </div>`;
  });
  if(r.final_answer){
    html += `<div class="label" style="margin:18px 0 6px">FINAL ANSWER</div><div class="answer">${esc(r.final_answer)}</div>`;
  }
  if(r.review_requests && r.review_requests.length){
    html += `<div class="review"><b>转人工复核队列</b><br>${r.review_requests.map(x=>`${esc(x.evidence_id)}：${esc(x.reason)}`).join('<br>')}</div>`;
  }
  document.getElementById('main').innerHTML = html;
}
renderSide(); renderMain();
</script>
</body>
</html>
"""


def main() -> int:
    runs = []
    labels = {
        "f047_llm": ("F047 · Gales 共同作者核验", "llm"),
        "magic_llm": ("MAGIC-TTS · 表格补判与复核", "llm"),
        "f047_scripted": ("F047 · 离线脚本基线", "scripted"),
        "magic_scripted": ("MAGIC-TTS · 离线脚本基线", "scripted"),
    }
    order = ["f047_llm", "magic_llm", "f047_scripted", "magic_scripted"]
    files = {p.stem: p for p in sorted(RUNS.glob("*.json"))}
    ordered = [files[k] for k in order if k in files] + [files[k] for k in sorted(files) if k not in order]
    for path in ordered:
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["id"] = path.stem
        title, controller = labels.get(path.stem, (path.stem, doc.get("controller")))
        doc["short_title"] = title
        if controller:
            doc["controller"] = controller
        runs.append(doc)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(TEMPLATE.replace("__DATA__", json.dumps(runs, ensure_ascii=False)), encoding="utf-8")
    print(f"wrote {OUT} ({len(runs)} traces)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
