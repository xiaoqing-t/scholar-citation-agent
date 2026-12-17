"use strict";
const jointPct=n=>(100*n).toFixed(2)+"%";
const jointTitle={added:"建议补判",conflict:"存在否定语境",supported:"有直接依据",unchanged:"保留原判",insufficient:"材料不足"};
function jointMetrics(){
 return DATA.joint.metrics.filter(x=>x.subset==="all");
}
function jointBanner(){
 if(!DATA.joint)return "";
 const [a,b,c]=jointMetrics();
 return `<button class="jhero" data-page="joint"><span><strong>正文与表格联合判断</strong><small>俞凯 · ${a.n} 篇独立施引论文 · 五折预测回放</small></span>
 <span class="jtrend"><span><small>SciBERT</small>${jointPct(a.f1)}</span><i>→</i><span><small>多段正文</small>${jointPct(b.f1)}</span><i>→</i><span><small>加入表格</small>${jointPct(c.f1)}</span></span>
 <span class="jaction">查看补判依据　→</span></button>`;
}
function jointExample(){
 const r=DATA.joint?.rows.find(x=>x.joint.tables&&x.joint.added.includes("B"));
 if(!r)return "";
 return `<button class="case c1" data-example-joint="${esc(r.key)}">
 <div class="meta">俞凯　/　${esc(r.work)}　${badge(r.key)}<span class="arrow">↗</span></div>
 <h3>${esc(r.title.split(":")[0])}</h3><div class="aff">正文定位采用与复用，回查实验表中的基线结果</div>
 <div class="casefoot">${badge(r.baseline+" → "+r.after)}<span>联合判断</span><b>查看正文与表格　→</b></div></button>`;
}
document.addEventListener("click",e=>{
 const b=e.target.closest("[data-example-joint]");
 if(b){jointID=b.dataset.exampleJoint;jointMode="added";jointWork=jointQuery="";show("joint")}
});
function jointTable(e){
 if(!e.columns?.length)return `<p>${esc(e.text)}</p>`;
 return `<div class="jcols"><table><thead><tr>${e.columns.map(c=>`<th>${esc(c[0])}</th>`).join("")}</tr></thead>
 <tbody><tr>${e.columns.map(c=>`<td>${esc(c[1])}</td>`).join("")}</tr></tbody></table></div>`;
}
function jointSummary(j){
 return `<div class="jsummary"><strong>联合核查 · ${jointTitle[j.status]}</strong><p>${j.base_source==="role"?"主方案":"SciBERT"} ${esc(j.before)}　→　建议 ${esc(j.after)}　·　检查 ${j.checked} 段，匹配 ${j.tables} 行对照数据</p>
 ${j.evidence.map(e=>`<details><summary>${esc(e.reason)}</summary><p>${esc(e.text)}</p>${e.context?`<p>${esc(e.context)}</p>`:""}</details>`).join("")}
 <small>仅核查本次可用的原文与表格，未覆盖的内容保留待查。</small></div>`;
}
let jointID="", jointMode="added", jointWork="", jointQuery="";
const jointTest={added:r=>r.joint.added!=="-",table:r=>r.joint.tables>0,conflict:r=>r.joint.blocked,miss:r=>r.after!==r.reference,all:()=>true};
function jointRepeats(d){
 if(!d.repeated?.length)return "";
 const pairs=d.repeated.filter(x=>x.method==="baseline").map(base=>{
   const get=method=>Number(d.repeated.find(x=>x.seed===base.seed&&x.method===method).f1);
   return {seed:base.seed,base:+base.f1,body:get("body"),after:get("after")};
 });
 const avg=k=>pairs.reduce((s,r)=>s+r[k],0)/pairs.length;
 return `<div class="jrepeat"><strong>重复五折验证</strong>　${pairs.length} 组划分中，${pairs.filter(x=>x.after>x.base).length} 组的 Micro-F1 提高。平均值从 ${jointPct(avg("base"))} 提高到 ${jointPct(avg("after"))}。各组共享同一批论文。
 <div class="jcols"><table><thead><tr><th>随机种子</th><th>SciBERT</th><th>加正文</th><th>加表格</th></tr></thead><tbody>${pairs.map(x=>`<tr><td>${x.seed}</td><td>${jointPct(x.base)}</td><td>${jointPct(x.body)}</td><td>${jointPct(x.after)}</td></tr>`).join("")}</tbody></table></div></div>`;
}
function jointView(){
 const d=DATA.joint;
 if(!d){main.innerHTML='<p class="blank">尚未生成联合判断实验。请运行 evaluate_joint.py 后重建页面。</p>';return}
 const [a,b,c]=jointMetrics();
 const tabs={added:"建议补判",table:"命中表格",conflict:"否定语境",miss:"仍有分歧",all:"全部论文"};
 const data=d.rows;
 main.innerHTML=`<div class="heading"><div><h1>正文与表格联合判断</h1>
 <p>俞凯 · ${a.n} 篇独立施引论文　/　五折实验回放，单独统计，不计入原调研的正向结论</p></div>
 <button id="jexport" class="primary">导出筛选结果 ↓</button></div>
 <section class="jmetrics">${[["Micro-F1",jointPct(a.f1),jointPct(c.f1)],["精确率",jointPct(a.precision),jointPct(c.precision)],["召回率",jointPct(a.recall),jointPct(c.recall)],["完全匹配",a.exact+" / "+a.n,c.exact+" / "+c.n]].map(([k,x,y])=>`<div><small>${k}</small><b>${x} <i>→</i> <strong>${y}</strong></b></div>`).join("")}</section>
 <details class="jmethod"><summary>实验口径与重复验证　·　SciBERT 折外预测 + 证据规则　·　AI 参考标签</summary>
 <p>固定同一批论文的五折预测。仅用 SciBERT 的 Micro-F1 为 ${jointPct(a.f1)}，核查多段原文后为 ${jointPct(b.f1)}，再结合表格后为 ${jointPct(c.f1)}。补判建议不覆盖模型原始输出。</p>
 <p>112 篇原有论文与 94 篇扩充论文已去重。95 篇有 PDF 页级材料，其余 111 篇只用原项目存档片段。规则开发参考过本批错例，未做独立盲测。AI 参考标签未经人工确认。</p>${jointRepeats(d)}</details>
 <div class="jtabs">${Object.entries(tabs).map(([k,v])=>`<button data-jtab="${k}" aria-pressed="${jointMode===k}">${v} <b>${data.filter(jointTest[k]).length}</b></button>`).join("")}</div>
 <div class="jgrid"><section class="jside"><div class="jsearch"><input aria-label="检索论文" id="jq" type="search" placeholder="搜索标题、编号或原句" value="${esc(jointQuery)}">
 <select aria-label="筛选代表作" id="jwork"><option value="">全部代表作</option>${[...new Set(data.map(x=>x.work))].map(w=>`<option ${w===jointWork?"selected":""}>${esc(w)}</option>`).join("")}</select></div>
 <div id="jcount"></div><div id="jlist"></div></section><section id="jpane" aria-live="polite"></section></div>`;
 main.querySelectorAll("[data-jtab]").forEach(b=>b.onclick=()=>{jointID="";jointMode=b.dataset.jtab;jointView()});
 $("#jq").oninput=e=>{jointQuery=e.target.value;jointList()};
 $("#jwork").onchange=e=>{jointWork=e.target.value;jointList()};
 jointList();
}
function jointList(){
 const filtered=DATA.joint.rows.filter(r=>jointTest[jointMode](r)&&(!jointWork||r.work===jointWork)&&[r.title,r.key,r.work,...r.quotes.map(q=>q.text)].join(" ").toLowerCase().includes(jointQuery.trim().toLowerCase()));
 const rank=r=>r.joint.added!=="-"?(r.joint.tables&&r.joint.added.includes("B")?0:1):2;
 filtered.sort((a,b)=>rank(a)-rank(b)||a.key.localeCompare(b.key));
 $("#jcount").textContent=filtered.length+" 篇论文";
 $("#jexport").disabled=!filtered.length;
 $("#jexport").onclick=()=>{
  const url=URL.createObjectURL(new Blob([JSON.stringify({scholar:"俞凯",labels:"AI 参考",rows:filtered},null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download="kaiyu-joint-"+filtered.length+".json";a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
 };
 $("#jlist").innerHTML=filtered.map((r,i)=>`<button data-jrow="${i}"><small>${esc(r.work)}　·　${esc(r.key)}<b>${esc(r.baseline)} → ${esc(r.after)}</b></small><span>${esc(r.title)}</span></button>`).join("")||'<p class="blank">没有匹配的论文</p>';
 function pick(i,scroll){
  const r=filtered[i],pane=$("#jpane");
  if(!r){pane.innerHTML='<p class="blank">调整搜索关键词或代表作筛选</p>';return}
  jointID=r.key;
  $("#jlist").querySelectorAll("button").forEach((b,n)=>b.setAttribute("aria-pressed",String(n===i)));
  const j=r.joint, url=n=>r.url+(n?"#page="+n:"");
  const bodies=j.evidence.filter(e=>e.kind!=="table"),tables=j.evidence.filter(e=>e.kind==="table");
  const position=e=>e.page?link(url(e.page),"PDF 第 "+e.page+" 页"):esc(e.section||"存档片段");
  pane.innerHTML=`<div class="jline"><small>${esc(r.work)}　/　${esc(r.key)}　·　第 ${r.fold} 折　·　${j.scope==="pages"?"PDF 核查":"原文存档"}</small>${link(r.url,"查看原文")}</div>
  <h2>${esc(r.title)}</h2><div class="jresult">${[["SciBERT",r.baseline],["联合建议",r.after],["AI 参考",r.reference]].map(([k,v])=>`<div><small>${k}</small><strong>${esc(v)}</strong></div>`).join("")}</div>
  <p class="jkey">A 方法采用　·　B 基线对比　·　R 资源复用　·　– 未识别到三类行为</p>
  <h3>01　核对多段正文</h3>
  ${bodies.map(e=>`<article><div class="jline"><b>${esc(e.reason)}</b>${position(e)}</div><p>${esc(e.text)}</p></article>`).join("")||`<p>本次检查 ${j.checked} 段材料，未发现足以自动补判的正文措辞。</p>`}
  <h3>02　交叉核查实验表格</h3>
  ${tables.map(e=>`<article class="jtable"><div class="jline"><b>${esc(r.work)} 与对照结果同表出现</b>${position(e)}</div>${jointTable(e)}<details><summary>展开表头、邻行与表注</summary><p>${esc(e.context)}</p></details></article>`).join("")||'<p>可用材料中未匹配到足够的对照数据，不能据此排除基线对比。</p>'}
  <h3>03　记录决策</h3>
  <div class="jsummary">${j.blocked?"存在否定语境，暂停自动补判，转入复核。":j.added!=="-"?`建议补充 <b>${esc(dualText(j.added))}</b>，保留原预测并提交复核。`:"没有新增标签，保留原预测。"} ${r.after===r.reference?"与 AI 参考一致。":"与 AI 参考仍有分歧。"}</div>
  <details class="jraw"><summary>全部原始片段（${r.quotes.length}）与参考文献</summary>${r.quotes.map(q=>`<article>${position(q)}<p>${esc(q.text)}</p></article>`).join("")}<article>${r.refpage?link(url(r.refpage),"参考文献页"):"参考文献"}<p>${esc(r.ref)}</p></article></details>`;
  pane.scrollTop=0;
  if(scroll&&matchMedia("(max-width:800px)").matches)pane.scrollIntoView();
 }
 $("#jlist").onclick=e=>{const b=e.target.closest("[data-jrow]");if(b)pick(+b.dataset.jrow,true)};
 pick(Math.max(0,filtered.findIndex(r=>r.key===jointID)),false);
}
