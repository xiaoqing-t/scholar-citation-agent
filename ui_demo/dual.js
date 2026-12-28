"use strict";
let dualLive=null, dualSource="snapshot", dualKey="", dualFilter="disagree", dualSearch="", dualExclude=false, dualUnique=false, dualScholar="";
const dualNames={chenlu:"陈露", kaiyu:"俞凯", wangrui:"王瑞"};
const dualStates={disagree:"标签分歧",agree:"标签一致",missing_text:"缺少原句",missing_model:"模型不可用",fallback:"规则回退"};
const dualSplit={train:"训练样本",overlap:"与训练论文重复",other:"训练集外",unknown:"训练归属未知"};
const dualLabels={A:"方法采用",B:"基线比较",R:"资源复用"};
const dualData=()=>dualSource==="live"&&dualLive?dualLive:DATA.dual;
const dualText=v=>!v?"未判定":v==="-"?"无 A/B/R 标签":[...v].map(k=>dualLabels[k]).join("、");
const dualChips=v=>!v||v==="-"?`<small>${dualText(v)}</small>`:[...v].map(k=>`<span class="dchip d${k}">${k} ${dualLabels[k]}</span>`).join(" ");
function dualBanner(){
 const s=DATA.dual?.summary;
 return s?`<button class="dbanner" data-dual-snapshot><b>双模型审核</b><span>${s.total} 条记录 · ${s.comparable} 条可比较 · ${s.disagree} 条分歧，其中 ${s.high_conflict} 条原判高置信正向</span><strong>查看分歧 →</strong></button>`:"";
}
function dualSummaryForRows(rows){
 const count=k=>rows.filter(r=>r.state===k).length;
 const agree=count("agree"),disagree=count("disagree");
 return {total:rows.length,comparable:agree+disagree,agree,disagree,
  high_conflict:rows.filter(r=>r.was_confirmed&&r.state==="disagree").length,
  joint_added:rows.filter(r=>r.joint&&r.joint.added!=="-").length,
  pending:rows.filter(r=>r.needs_review).length};
}
function dualShortcut(r){
 const x=DATA.dual?.rows.find(a=>a.key===r.g.id+"-"+r.id);
 return x?`<div class="part"><button class="text" data-dual-key="${esc(x.key)}">双模型审核 · ${dualStates[x.state]} →</button>
 <p>主方案　${dualChips(x.role)}</p><p>SciBERT　${dualChips(x.cls)}</p></div>`:"";
}
function dualOpen(source,key=""){
 dualSource=source;dualKey=key;dualSearch="";dualExclude=dualUnique=false;dualScholar="";
 dualFilter=key?"all":dualData().summary.disagree?"disagree":"all";show("dual");
}
function dualView(){
 const data=dualData();
 if(!data){main.innerHTML='<div class="blank">尚未生成审核记录</div>';return}
 const scopeRows=data.rows.filter(r=>!dualScholar||r.scholar===dualScholar);
 const s=dualSummaryForRows(scopeRows);
 const scholarOpts='<option value="">全部学者 · 三位合计</option>'+[...new Set(data.rows.map(r=>r.scholar))].map(k=>`<option value="${esc(k)}" ${k===dualScholar?"selected":""}>${esc(dualNames[k]||k)}</option>`).join("");
 const tabs=[["disagree","标签分歧",s.disagree],["high","高置信分歧",s.high_conflict],["agree","标签一致",s.agree],["absent","无法比较",s.total-s.comparable],["joint","联合补判",s.joint_added||0],["pending","所有待复核",s.pending],["all","全部记录",s.total]];
 main.innerHTML=`<div class="heading"><div><h1>双模型审核</h1>
 <p>陈露 / 俞凯 / 王瑞 · 逐条对照主方案与 SciBERT 的预测，保留原始判定；选择俞凯可查看快照 125 条。</p></div>
 <div class="dtools">${dualLive?`<select id="dsource" aria-label="数据来源"><option value="snapshot">历史快照</option><option value="live" ${dualSource==="live"?"selected":""}>最近一次实时运行</option></select>`:`<small>历史快照</small>`}
 <button id="dexport" class="primary">导出筛选结果 ↓</button></div></div>
 <div class="dtabs">${tabs.map(([k,t,n])=>`<button data-dfilter="${k}" aria-pressed="${k===dualFilter}">${t}<b>${n}</b></button>`).join("")}</div>
 <div class="dtools dbar">
 <select id="dscholar" aria-label="学者">${scholarOpts}</select>
 <input type="search" placeholder="搜索证据编号、论文或引文" aria-label="搜索证据" id="dsearch" value="${esc(dualSearch)}">
 <label><input type="checkbox" id="dexclude" ${dualExclude?"checked":""}> 排除训练论文</label>
 <label><input type="checkbox" id="dunique" ${dualUnique?"checked":""}> 按论文对去重</label>
 <small id="dcount"></small></div>
 <div class="dgrid"><section id="dlist" aria-label="审核记录"></section><section id="dpane" aria-label="判定详情"></section></div>
 <p class="hint dhelp">顶部数字按证据记录统计，筛选仅作用于下方列表。去重以被引工作与施引标题为准，保留优先级最高的记录。待复核含原有存疑、上下文不足、模型分歧、联合补判、否定语境及无法比较的记录。</p>`;
 if($("#dsource"))$("#dsource").onchange=e=>dualOpen(e.target.value);
 $("#dscholar").onchange=e=>{dualScholar=e.target.value;dualKey="";dualView()};
 $("#dsearch").oninput=e=>{dualSearch=e.target.value;dualList()};
 $("#dexclude").onchange=e=>{dualExclude=e.target.checked;dualList()};
 $("#dunique").onchange=e=>{dualUnique=e.target.checked;dualList()};
 dualList();
}
function dualList(){
 const seen=new Set();
 const order=r=>r.state==="disagree"?(r.was_confirmed?0:1):r.needs_review?2:3;
 const items=dualData().rows.filter(r=>{
  if(dualScholar&&r.scholar!==dualScholar)return false;
  if(dualExclude&&r.split!=="other")return false;
  if(dualSearch&&![r.key,r.work,r.title,...r.quotes.map(q=>q.text)].join(" ").toLowerCase().includes(dualSearch.trim().toLowerCase()))return false;
  return dualFilter==="joint"&&r.joint&&r.joint.added!=="-"||dualFilter==="all"||r.state===dualFilter||dualFilter==="high"&&r.state==="disagree"&&r.was_confirmed||dualFilter==="pending"&&r.needs_review||dualFilter==="absent"&&!["agree","disagree"].includes(r.state);
 }).sort((a,b)=>order(a)-order(b)||a.key.localeCompare(b.key)).filter(r=>{
  const id=r.work+"|"+(r.title||r.key).toLowerCase().replace(/[^\p{L}\p{N}]/gu,"");
  if(dualUnique&&seen.has(id))return false;seen.add(id);return true;
 });
 $("#dcount").textContent=`当前 ${items.length} 条`;
 $("#dexport").disabled=!items.length;
 $("#dexport").onclick=()=>{
  const url=URL.createObjectURL(new Blob([JSON.stringify({source:dualSource,version:dualData().version,filter:dualFilter,rows:items},null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download=`dual-${dualSource}-${dualFilter}-${items.length}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
 };
 const list=$("#dlist");
 list.innerHTML=items.map((r,i)=>`<button data-ditem="${i}"><small>${dualNames[r.scholar]||esc(r.scholar)} · ${esc(r.key.split("-").pop())}　${esc(r.work)}</small>
 <strong>${esc(r.title)}</strong><span>${esc(r.role??"—")}　/　${esc(r.cls??"—")}</span> <small>${dualStates[r.state]}${r.was_confirmed&&r.state==="disagree"?" · 高置信":""}</small></button>`).join("")||'<div class="blank">没有匹配记录</div>';
 function pick(index,scroll){
  const r=items[index],pane=$("#dpane");
  if(!r){pane.innerHTML='<div class="blank">请调整筛选条件</div>';return}
  dualKey=r.key;
  list.querySelectorAll("button").forEach((b,i)=>b.setAttribute("aria-pressed",String(i===index)));
  const active=list.children[index];
  if(active.offsetTop<list.scrollTop||active.offsetTop+active.offsetHeight>list.scrollTop+list.clientHeight)list.scrollTop=active.offsetTop;
  const message={missing_text:"没有提取到可用原句，需先补充正文。",fallback:"LLM 未完成判定，左侧仅为规则结果，不计入双模型比较。",missing_model:"本地 SciBERT 不可用，已保留原判并标为待查。",agree:"两边标签相同，不代表引用事实已获独立验证。",disagree:`${[r.role_only!=="-"?"仅主方案判为"+dualText(r.role_only):"",r.cls_only!=="-"?"仅 SciBERT 判为"+dualText(r.cls_only):""].filter(Boolean).join("　·　")}`};
  const ix=dualSource==="snapshot"?rows.find(x=>x.g.id+"-"+x.id===r.key)?.index:undefined;
  pane.innerHTML=`<div class="dline"><small>${esc(r.key)}　·　${esc(r.work)}　·　${dualSplit[r.split]}</small>
  <div><button id="dprev" ${index===0?"disabled":""} aria-label="上一条">←</button> ${index+1} / ${items.length} <button id="dnext" ${index===items.length-1?"disabled":""} aria-label="下一条">→</button></div></div>
  <h2>${esc(r.title)}</h2>
  ${badge(dualStates[r.state],r.state==="agree"?"ok":"warn")} ${badge(status[r.text_status]||r.text_status)} ${r.was_confirmed?badge("原判高置信正向"):""} ${r.needs_review?badge("待复核","warn"):""}
  <div class="dmodels"><div><small>${r.mode==="llm"?"主方案 · LLM + 规则":"规则 / 原判"}</small><p>${dualChips(r.role)}</p></div>
  <div><small>SciBERT · CLS ${r.source==="cache"?" · 本地缓存":r.source==="inference"?" · 本地推理":""}</small><p>${dualChips(r.cls)}</p></div></div>
  <p class="dnote">${message[r.state]}</p>
  ${r.joint?jointSummary(r.joint):""}
  ${r.cls?`<div class="dscores">${Object.entries(r.scores).map(([k,v])=>`<div><small>${dualLabels[k]}</small><b>${v.toFixed(3)}</b><meter min="0" max="1" value="${v}"></meter></div>`).join("")}</div><small>各标签独立打分，阈值 0.5。分数未经校准。</small>`:""}
  <div class="dline"><h3>引用原句</h3><div>${ix!==undefined?`<button class="text" data-open="${ix}">证据详情 ↗</button>`:""} ${r.doi?link("https://doi.org/"+r.doi,"原文"):""}</div></div>
  ${r.quotes.map((q,i)=>`<article><small>${[i+1,q.section,q.page?"第 "+q.page+" 页":""].filter(Boolean).map(esc).join("　")}</small><p>${esc(q.text)}</p></article>`).join("")||'<small>暂无原句</small>'}
  <h3>原系统判定 · ${esc(impact[r.impact]||r.impact)}</h3><p>${esc(r.rationale||"未记录判定理由")}</p>`;
  pane.scrollTop=0;
  $("#dprev").onclick=()=>pick(index-1);
  $("#dnext").onclick=()=>pick(index+1);
  if(scroll&&matchMedia("(max-width:800px)").matches)pane.scrollIntoView();
 }
 list.onclick=e=>{const b=e.target.closest("[data-ditem]");if(b)pick(+b.dataset.ditem,true)};
 pick(Math.max(0,items.findIndex(x=>x.key===dualKey)));
}
document.addEventListener("click",e=>{
 const b=e.target.closest("button");if(!b)return;
 const d=b.dataset;
 if(d.dualKey||d.dualSnapshot!==undefined)dualOpen("snapshot",d.dualKey);
 if(d.dualLive!==undefined)dualOpen("live");
 if(d.dfilter){dualFilter=d.dfilter;dualKey="";dualView()}
});
