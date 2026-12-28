"use strict";
let rxIndex = 0;
const rxEsc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const rxPretty = o => { try { return JSON.stringify(o, null, 2); } catch (e) { return String(o); } };

function reactView() {
  const wrap = document.getElementById("main");
  const runs = (window.DATA && DATA.agent && DATA.agent.runs) || [];
  if (!runs.length) {
    wrap.innerHTML = `<div class="heading"><h1>ReAct 回放</h1></div><div class="rx-empty">尚未生成 trace。请先在项目根目录运行 <code>python agent_loop.py</code> 并重建页面。</div>`;
    return;
  }
  if (rxIndex >= runs.length) rxIndex = 0;
  const run = runs[rxIndex];
  const toolCount = (run.steps || []).filter(s => s.action && s.action !== "finish").length;
  const side = runs.map((r, i) => {
    const n = (r.steps || []).filter(s => s.action && s.action !== "finish").length;
    return `<button class="rx-run" data-rx-i="${i}" aria-pressed="${i === rxIndex}"><b>${rxEsc(r.short_title || r.id)}</b><span>${r.controller === "llm" ? "LLM 控制器" : "离线脚本"} · ${n} 次工具调用</span></button>`;
  }).join("");
  let body = `<div class="rx-head"><h2>${rxEsc(run.short_title || run.id)}</h2>
    <div class="rx-chips">
      <span class="rx-chip">${run.controller === "llm" ? "LLM ReAct" : "Scripted baseline"}</span>
      ${run.model ? `<span class="rx-chip">${rxEsc(run.model)}</span>` : ""}
      <span class="rx-chip teal">${rxEsc(run.status)}</span>
      <span class="rx-chip amber">${toolCount} 次工具调用</span>
      ${(run.review_requests || []).length ? `<span class="rx-chip amber">${run.review_requests.length} 条转人工复核</span>` : ""}
    </div>
    <p class="rx-task">${rxEsc(run.task)}</p></div>`;
  (run.steps || []).forEach((s, idx) => {
    if (s.error) {
      body += `<div class="rx-step"><div class="rx-bar"><span class="rx-num">${rxEsc(s.step || idx + 1)}</span>error</div><div class="rx-body"><pre class="rx-obs">${rxEsc(s.error)}</pre></div></div>`;
      return;
    }
    const finish = s.action === "finish";
    body += `<div class="rx-step ${finish ? "finish" : ""}">
      <div class="rx-bar"><span class="rx-num">${rxEsc(s.step ?? idx + 1)}</span>${finish ? "Finish" : "Tool step"}${s.cached ? " · cached" : ""}</div>
      <div class="rx-body">
        <div class="rx-row"><div class="rx-label">THOUGHT</div><div class="rx-thought">${rxEsc(s.thought || "（无）")}</div></div>
        <div class="rx-row"><div class="rx-label">ACTION</div><span class="rx-action">${rxEsc(s.action)}</span><span class="rx-args">${rxEsc(JSON.stringify(s.action_input || {}))}</span></div>
        ${finish ? "" : `<div class="rx-row"><div class="rx-label">OBSERVATION</div><pre class="rx-obs">${rxEsc(rxPretty(s.observation))}</pre></div>`}
      </div></div>`;
  });
  if (run.final_answer) body += `<div class="rx-label" style="margin:16px 0 6px">FINAL ANSWER</div><div class="rx-answer">${rxEsc(run.final_answer)}</div>`;
  if ((run.review_requests || []).length) {
    body += `<div class="rx-review"><b>转人工复核队列</b><br>${run.review_requests.map(x => `${rxEsc(x.evidence_id)}：${rxEsc(x.reason)}`).join("<br>")}</div>`;
  }
  wrap.innerHTML = `<div class="heading"><div><h1>ReAct 工具调用回放</h1><p>Thought → Action → Observation → … → Finish。控制器只决定调用顺序、停止条件与是否转人工复核；底层工具复用证据表、共同作者补查和联合规则。</p></div></div>
    <div class="rx-layout"><aside class="rx-side"><h2>选择回放</h2>${side}</aside><section>${body}</section></div>`;
  wrap.querySelectorAll("[data-rx-i]").forEach(b => {
    b.onclick = () => { rxIndex = Number(b.dataset.rxI) || 0; reactView(); };
  });
}
