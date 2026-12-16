"use strict";
const $ = s => document.querySelector(s);
const esc = s => String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const link = (url,label) => /^https?:\/\//i.test(url||"") ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>` : "";
const impact={method_adoption:"方法采用",method_extension:"方法扩展",dataset_or_resource_reuse:"数据或资源复用",baseline_comparison:"基线对比",background_mention:"背景提及",negative_critique:"负向批评",off_topic:"领域不符",unclear:"未判定"};
const pol={positive:"正向",neutral:"中性",negative:"负向",unclear:"未判定"};
const status={fulltext_located:"正文定位",context_only:"仅有上下文",not_cited:"正文未引用",reference_only:"仅参考文献"};
const identity={partial:"部分核验",unverified:"未核验",verified:"已核验",verified_manual:"人工核验"};
const audit={confirmed:"原判高置信",needs_human:"建议降级",uncertain:"系统待复核"};
const check={verified_team:"团队已核实",stop:"停止补查",unresolved:"身份待查"};
const groups=DATA.runs;
const rows=groups.flatMap(g=>g.works.flatMap(w=>w.rows.map(r=>({...r,g,w}))));
rows.forEach((r,i)=>r.index=i);
const cases=rows.filter(r=>r.check?.status==="verified_team");
const filters={
 all:["全部证据",()=>true],located:["正文定位",r=>r.text_status==="fulltext_located"],
 positive:["LLM 正向",r=>r.polarity==="positive"],confirmed:["原判高置信",r=>r.audit?.status==="confirmed"],
 needs_human:["建议降级",r=>r.audit?.status==="needs_human"],uncertain:["复核存疑",r=>r.audit?.status==="uncertain"],
 team:["团队已核实",r=>r.check?.status==="verified_team"],unresolved:["身份待查",r=>r.check?.status==="unresolved"],
 review:["系统待复核",r=>r.needs_review],context:["仅有上下文",r=>r.text_status==="context_only"],
 notcited:["正文未引用",r=>r.text_status==="not_cited"],reference:["仅参考文献",r=>r.text_status==="reference_only"]
};
const percent=(a,b)=>b?(100*a/b).toFixed(1)+"%":"—";
const badge=(t,cls="")=>`<span class="tag ${cls}">${esc(t)}</span>`;
const stateTag=r=>r.audit?.status?badge(audit[r.audit.status],r.audit.status==="confirmed"?"ok":"warn"):badge(pol[r.polarity]);
const main=$("#main");
let page="home", group="", work="", filter="all", query="", selected=null, example=cases[0], stage=0;
let activeRun=DATA.runs[1]||DATA.runs[0], runStage=0, runDone=false, runTimer=null, runFocus="";
let live=null, liveTimer=null;
function show(p){
 page=p;
 document.querySelectorAll("[data-page]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.page===p)));
 if(p==="start") start();
 if(p==="run") runView();
 if(p==="home") home(runFocus);
 if(p==="library") library();
 if(p==="story") story();
 if(p==="dual") dualView();
 window.scrollTo(0,0);
}
function clearRunTimer(){if(runTimer){clearInterval(runTimer);runTimer=null}}
function findRun(v){
 const q=String(v||"").trim().toLowerCase();
 return DATA.runs.find(g=>[g.label,g.scholar?.name,g.scholar?.name_en,g.scholar?.institution].some(x=>String(x||"").toLowerCase()===q));
}
function start(){
 clearRunTimer(); runDone=false; runStage=0;
 const example=activeRun||DATA.runs[0], liveMode=location.protocol==="http:"||location.protocol==="https:";
 main.innerHTML=`<div class="heading"><div><h1>新建调研</h1><p>只填学者与范围，代表作、引用、全文、分类和报告由系统完成。</p></div>${badge(liveMode?"实时服务已连接":"本地快照演示",liveMode?"ok":"")}</div>
 <div class="startgrid">
  <form id="startForm" class="startcard">
   <div class="sectionTitle"><h2>调研对象</h2><small>必填：姓名、机构</small></div>
   <div class="formgrid">
    <label>姓名<input name="name" required placeholder="例如：俞凯" value=""></label>
    <label>英文名<input name="name_en" placeholder="例如：Kai Yu" value=""></label>
    <label class="wide">机构<input name="institution" required placeholder="例如：上海交通大学" value=""></label>
    <label class="wide">主页<input name="homepage" placeholder="https://..." value=""></label>
    <label class="wide">ORCID<input name="orcid" placeholder="0000-0000-0000-0000" value=""></label>
   </div>
   <div class="sectionTitle separate"><h2>调查范围</h2><small>只影响取样，不预设结论</small></div>
   <div class="formgrid four">
    <label>起始年份<input name="year_from" type="number" value="2015"></label>
    <label>结束年份<input name="year_to" type="number" value="2026"></label>
    <label>代表作数<input name="max_works" type="number" value="3" min="1" max="5"></label>
    <label>每篇施引<input name="max_citing" type="number" value="12" min="1" max="50"></label>
   </div>
   <div class="sourcebox"><b>数据源</b><span>OpenAlex</span><span>Semantic Scholar</span><span>arXiv / PDF / HTML</span><span>Crossref / Unpaywall</span></div>
   <p class="formnote">实时演示使用三位学者已定位的证据，重新判定引用意图并对照本地 SciBERT。</p>
   <details class="llmcfg">
    <summary>LLM 接口（可选，实时模式；留空使用服务端环境）</summary>
    <div class="formgrid">
     <label class="wide">Base URL<input name="llm_base_url" autocomplete="off" placeholder="留空：使用服务端 ANTHROPIC_BASE_URL"></label>
     <label>Model<input name="llm_model" autocomplete="off" placeholder="留空：使用服务端 HAIKU_MODEL"></label>
     <label>Token<input name="llm_token" type="password" autocomplete="new-password" placeholder="留空：使用服务端 TOKEN"></label>
    </div>
    <p class="formnote">Token 只随本次请求发给本机 live_server，不写 data.js、不写日志、不落盘；静态快照模式不会使用这些字段。</p>
   </details>
   <div class="formfoot"><button type="button" class="text" data-fill-example>填入示例：${esc(example.label)}</button><button class="primary" type="submit">${liveMode?"开始实时调研　→":"开始调研　→"}</button></div>
  </form>
  <aside class="startside">
   <section><div class="sectionTitle"><h2>系统会做什么</h2></div>
    <ol class="steps-list">
     <li><i>1</i><div><strong>身份门</strong><span>姓名、机构、ORCID、主题四项交叉，先排除同名作者。</span></div></li>
     <li><i>2</i><div><strong>代表作</strong><span>按被引排序，再用软多样性保证方法/模型/数据集都有覆盖。</span></div></li>
     <li><i>3</i><div><strong>读施引论文</strong><span>解析参考文献，回到正文找引用句，不读目标论文的 reference list 代替。</span></div></li>
     <li><i>4</i><div><strong>LLM 逐段判定</strong><span>把原句和所在段落一起读，判采用、扩展、资源复用、基线或背景。</span></div></li>
     <li><i>5</i><div><strong>双模型审核</strong><span>逐项比对方法采用、基线比较和资源复用，保留有分歧的原句。</span></div></li>
     <li><i>6</i><div><strong>身份复核</strong><span>对关键共同作者回读 PDF 首页、机构主页与荣誉名单。</span></div></li>
     <li><i>7</i><div><strong>出报告</strong><span>中文报告 + JSON/CSV 证据表 + 过程记录，数字从证据现算。</span></div></li>
    </ol></section>
   <section class="boundary"><div class="sectionTitle"><h2>不做什么</h2></div>
    <p>不替你选代表作，不把一次引用当成总体影响力，不把 baseline 对比写成正向，不在证据不足时硬判。</p></section>
  </aside>
 </div>`;
 $("#startForm").onsubmit=e=>{
  e.preventDefault();
  const fd=new FormData(e.target);
  const name=String(fd.get("name")||"").trim(), inst=String(fd.get("institution")||"").trim();
  if(!name||!inst){alert("请填写姓名和机构。");return}
  if(location.protocol==="http:"||location.protocol==="https:"){
   fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({
    scholar:name, name_en:String(fd.get("name_en")||""), institution:inst,
    llm_base_url:String(fd.get("llm_base_url")||""), llm_model:String(fd.get("llm_model")||""),
    llm_token:String(fd.get("llm_token")||"")
   })}).then(r=>r.json()).then(x=>{
    if(x.error){alert("后端没有接受这次运行："+x.error);return}
    clearRunTimer(); live={run_id:x.run_id,scholar:x.scholar,label:x.label,events:[],counts:{},done:false,error:""};
    show("run"); pollLive();
   }).catch(()=>{
    alert("没有连上本地实时服务。请用 PYTHONUTF8=1 python ui_demo/live_server.py 启动，再打开 http://127.0.0.1:8765/");
   });
   return;
  }
  const hit=findRun(name)||findRun(fd.get("name_en"))||findRun(inst)||DATA.runs.find(g=>name&&g.label.includes(name));
  if(!hit){alert("静态快照只覆盖 "+DATA.runs.map(g=>g.label).join("、")+"。实时运行请启动 ui_demo/live_server.py。");return}
  activeRun=hit; runFocus=hit.id; runStage=0; runDone=false; show("run");
 };
 document.querySelector("[data-fill-example]").onclick=()=>{
  const f=$("#startForm"), g=example, e=f.elements;
  e.name.value=g.label; e.name_en.value=g.scholar?.name_en||""; e.institution.value=g.scholar?.institution||"";
  e.homepage.value=g.scholar?.homepage||""; e.orcid.value=g.scholar?.orcid||"";
  e.year_from.value=g.scope?.year_from||2015; e.year_to.value=g.scope?.year_to||2026;
  e.max_works.value=g.scope?.max_works||3; e.max_citing.value=g.scope?.max_citing_per_work||12;
 };
}
function runStages(r){
 const s=r.stats, ids=(r.scholar?.author_ids||[]).length||1;
 return [
  ["身份门","姓名 + 机构 + ORCID + 主题",`${ids} 个候选 → 1 个锚定`],
  ["代表作选择","被引排序 + 软多样性",`${s.pool||s.works*3||9} 篇候选 → ${s.works||r.works.length} 篇`],
  ["引用框","S2 / OpenAlex 被引 + 引用上下文",`${s.selected} 条选样`],
  ["全文获取","arXiv / PDF / HTML / 来源降级",`${s.located} 条正文 · ${s.context_only} 条仅上下文`],
  ["引用定位","参考文献条目 → 正文 marker",`${s.located} 条定位 · alias 仅回退`],
  ["LLM 分类","原句 + 所在段落，判影响类型",`${s.evidence} 条证据 → ${s.positive} 条正向`],
  ["双模型审核","主方案与 SciBERT 对照",`${DATA.dual.rows.filter(x=>x.scholar===r.id&&x.state==="disagree").length} 条分歧`],
  ["身份核验","署名 → 机构 → 荣誉名单",`${s.team||0} 篇团队核实`],
  ["生成报告","中文报告 + 证据表 + 过程记录",`${s.confirmed} 条确认`],
 ];
}
function runView(){
 if(live){liveView();return}
 if(!activeRun){main.innerHTML='<div class="blank">还没有运行记录。<button class="text" data-page="start">新建调研</button></div>';return}
 const r=activeRun, st=runStages(r), n=st.length, pct=runDone?100:Math.round((runStage+1)/n*100);
 const seen=i=>runDone||i<=runStage;
 const logs=st.slice(0,runDone?n:runStage+1).map((x,i)=>`<div class="logline"><span>${String(i+1).padStart(2,"0")}</span>${esc(x[0])}　${esc(x[2])}</div>`).join("");
 const metric=(label,value,at)=>`<div><span>${label}</span><b>${seen(at)?value:"—"}</b></div>`;
 main.innerHTML=`<div class="heading"><div><h1>运行过程</h1><p>${esc(r.label)} · ${esc(r.scholar?.institution||"")} · ${esc(r.scholar?.orcid||"未填 ORCID")} · 本地运行记录回放</p></div><button class="text" data-page="start">修改输入 ↻</button></div>
 <div class="runhead"><div><b>${runDone?"调研完成":"正在调研"}</b><span>${runDone?"报告与证据表已生成":"系统按阶段读取；未到的阶段不展示结果"}</span></div><strong>${pct}%</strong></div>
 <div class="progress"><i style="width:${pct}%"></i></div>
 <div class="rungrid">
  <section class="stagecard">${st.map((x,i)=>`<div class="pstage ${i<runStage||runDone?"done":i===runStage?"active":"todo"}"><b>${i<runStage||runDone?"✓":i+1}</b><div><strong>${esc(x[0])}</strong><span>${esc(x[1])}</span></div><em>${seen(i)?esc(x[2]):"待执行"}</em></div>`).join("")}</section>
  <section class="console"><div class="sectionTitle"><h2>过程记录</h2><small>仅显示已到达阶段</small></div><div class="log">${logs}${runDone?`<div class="logline okline"><span>✓</span>报告已写入 out/phaseG_llm/${esc(r.id)}/report.md</div>`:""}</div>
  <div class="runmetrics">${metric("选样",r.stats.selected,2)}${metric("正文",r.stats.located,3)}${metric("正向",r.stats.positive,5)}${metric("确认",r.stats.confirmed,8)}</div>
  <div class="runfoot">${runDone?`<button class="primary" data-finish>查看调研结果　→</button>`:`<button class="text" data-skip>跳过动画　→</button>`}</div></section>
 </div>`;
 if(!runDone&&!runTimer){
  runTimer=setInterval(()=>{
   if(page!=="run"){clearRunTimer();return}
   if(runStage<n-1){runStage++;runView()}
   else{runDone=true;clearRunTimer();runView()}
  },1500);
 }
}

function liveStageState(live){
 const done=new Set((live.events||[]).filter(e=>e.event==="stage"&&e.status==="done").map(e=>e.stage));
 const started=new Set((live.events||[]).filter(e=>e.event==="stage"&&e.status==="start").map(e=>e.stage));
 const order=["identity","works","citations","fulltext","locate","classify","dual","identity_check","report"];
 const idx=order.findIndex(k=>!done.has(k));
 return {done,started,order,active:idx<0?order.length-1:idx};
}
function liveValue(events,stage,fallback="运行中"){
 const done=(events||[]).find(e=>e.event==="stage"&&e.stage===stage&&e.status==="done");
 return done?fallback: "运行中";
}
function liveView(){
 const l=live||{}, ev=l.events||[], state=liveStageState(l);
 const stageDefs=[
  ["身份门","姓名 + 机构 + ORCID + 主题"],
  ["代表作选择","被引排序 + 软多样性"],
  ["引用框","S2 / OpenAlex 被引 + 引用上下文"],
  ["全文获取","arXiv / PDF / HTML / 来源降级"],
  ["引用定位","参考文献条目 → 正文 marker"],
  ["LLM 分类","原句 + 所在段落，判影响类型"],
  ["双模型审核","对照 SciBERT 与引用意图标签"],
  ["身份核验","署名 → 机构 → 荣誉名单"],
  ["生成报告","中文报告 + 证据表 + 过程记录"],
 ];
 const done=(stage)=>state.done.has(stage);
 const val=(stage,text)=>done(stage)?text:(state.started.has(stage)?"运行中":"待执行");
 const lastStage=ev.filter(e=>e.event==="stage"&&e.status==="done").slice(-1)[0]||{};
 const citation=[...ev].reverse().find(e=>e.event==="stage"&&e.stage==="citations"&&e.status==="done")||{};
 const full=[...ev].reverse().find(e=>e.event==="stage"&&e.stage==="fulltext"&&e.status==="done")||{};
 const cls=[...ev].reverse().find(e=>e.event==="stage"&&e.stage==="classify"&&e.status==="done")||{};
 const rep=[...ev].reverse().find(e=>e.event==="stage"&&e.stage==="report"&&e.status==="done")||{};
 const rowEvents=ev.filter(e=>e.event==="row");
 const lastRow=rowEvents.slice(-1)[0]||{};
 const selected=citation.count||l.counts?.selected||0;
 const located=full.located||l.counts?.located||0;
 const positive=cls.positive||l.counts?.positive||lastRow.positive||0;
 const confirmed=rep.confirmed||l.counts?.confirmed||0;
 const pct=Math.round((state.done.size/state.order.length)*100);
 const logs=ev.slice(-9).map(e=>{
  if(e.event==="row") return `<div class="logline"><span>LLM</span>分类 ${e.done}/${e.total} 条 · 当前正向 ${e.positive}</div>`;
  if(e.event==="done") return `<div class="logline okline"><span>✓</span>完成：${e.counts?.positive||0} 正向 / ${e.counts?.confirmed||0} 确认</div>`;
  const label=stageDefs[state.order.indexOf(e.stage)]?.[0]||e.stage;
  return `<div class="logline"><span>${e.status==="done"?"✓":"›"}</span>${esc(label)} · ${e.status==="done"?"完成":"开始"}</div>`;
 }).join("");
 const st=stageDefs.map((x,i)=>{
  const key=state.order[i], status=done(key)?"done":state.started.has(key)?"active":"todo";
  let v="待执行";
  if(done("identity")&&key==="identity") v=`${(DATA.runs.find(g=>g.id===l.scholar)?.scholar?.author_ids||[]).length||1} 个候选 → 1 个锚定`;
  if(done("works")&&key==="works") v="候选池 → 3 篇";
  if(key==="citations") v=val("citations",`${selected} 条选样`);
  if(key==="fulltext") v=val("fulltext",`${located} 条正文`);
  if(key==="locate") v=val("locate",`${located} 条定位`);
  if(key==="classify") v=done("classify")?`${lastRow.total||0} 条证据 → ${positive} 条正向`:val("classify",`${lastRow.done||0}/${lastRow.total||0} 条`);
  if(key==="dual") v=val("dual",(ev.find(e=>e.stage==="dual"&&e.status==="done")?.disagree??0)+" 条分歧");
  if(key==="identity_check") v=done("identity_check")?"团队核验完成":"运行中";
  if(key==="report") v=val("report",`${confirmed} 条确认`);
  return `<div class="pstage ${status}"><b>${status==="done"?"✓":i+1}</b><div><strong>${x[0]}</strong><span>${x[1]}</span></div><em>${esc(v)}</em></div>`;
 }).join("");
 main.innerHTML=`<div class="heading"><div><h1>运行过程</h1><p>${esc(l.label||"")} · 实时运行（本地服务）</p></div><button class="text" data-page="start">修改输入 ↻</button></div>
 <div class="runhead"><div><b>${l.done?"调研完成":l.error?"运行失败":"正在调研"}</b><span>${l.done?"报告与证据表已生成":l.error?esc(l.error.slice(0,160)):"LLM 正在逐条读取证据；未到的阶段不展示结果"}</span></div><strong>${pct}%</strong></div>
 <div class="progress"><i style="width:${pct}%"></i></div>
 <div class="rungrid">
  <section class="stagecard">${st}</section>
  <section class="console"><div class="sectionTitle"><h2>过程记录</h2><small>实时事件流</small></div><div class="log">${logs||'<div class="logline"><span>›</span>启动中…</div>'}</div>
  <div class="runmetrics"><div><span>选样</span><b>${done("citations")?selected:"—"}</b></div><div><span>正文</span><b>${done("fulltext")?located:"—"}</b></div><div><span>正向</span><b>${done("classify")?positive:(lastRow.positive??"—")}</b></div><div><span>确认</span><b>${done("report")?confirmed:"—"}</b></div></div>
  <div class="runfoot">${l.done?`${l.dual?'<button class="primary" data-dual-live>本次双模型审核 →</button>':""} <button class="text" data-live-finish>历史快照</button>`:l.error?`<button class="text" data-page="start">返回修改 ↻</button>`:""}</div></section>
 </div>`;
 if(!l.done&&!l.error&&!liveTimer){liveTimer=setInterval(pollLive,700)}
}
function pollLive(){
 if(!live||live.done||live.error)return;
 fetch("/api/status/"+encodeURIComponent(live.run_id)).then(r=>r.json()).then(x=>{
  if(x.error){live.error=x.error;clearInterval(liveTimer);liveTimer=null;if(page==="run")liveView();return}
  live.events=x.events||[]; live.counts=x.counts||{}; live.done=!!x.done; live.error=x.error||"";
  if(x.dual){live.dual=x.dual;dualLive=x.dual;if(page==="run")dualSource="live"}
  if(live.done||live.error){clearInterval(liveTimer);liveTimer=null}
  if(page==="run")liveView();
 }).catch(()=>{});
}

function explore(k="all",g="",w="",id=null){
 filter=k; group=g; work=w; selected=id; query=""; show("library");
}
function play(i){
 example=rows[i];stage=0;show("story");
}
function home(focus=""){
 const focusRun=DATA.runs.find(g=>g.id===focus);
 const selectedN=groups.reduce((n,g)=>n+g.stats.selected,0);
 const count=k=>rows.filter(filters[k][1]).length;
 const nums=[selectedN,rows.length,count("located"),count("positive"),count("confirmed")];
 const keys=["sample","all","located","positive","confirmed"];
 const names=["选样记录","证据记录","正文定位","LLM 正向","原判高置信"];
 const points=nums.map(n=>48*(n/(selectedN||1)));
 const colors=["#b4e4de","#83d5c6","#4ac0ab","#149d8c","#06786e"];
 const stream=points.map((a,i)=>{
   const l=i?(points[i-1]+a)/2:a, r=i===4?a:(points[i+1]+a)/2;
   return `<path d="M0 ${50-l} C23 ${50-l} 23 ${50-a} 50 ${50-a} S77 ${50-r} 100 ${50-r} V${50+r} C77 ${50+r} 77 ${50+a} 50 ${50+a} S23 ${50+l} 0 ${50+l}Z" fill="${colors[i]}"/>`;
 });
 const confirmed=nums[4], positive=nums[3], down=count("needs_human");
 const angle=n=>360*n/(positive||1);
 main.innerHTML=`<div class="heading"><div><h1>学术影响力总览</h1><p>${groups.length} 位学者　/　${groups.reduce((n,g)=>n+g.works.length,0)} 项代表作记录　/　${rows.length} 条引用证据</p></div>
 <button class="primary" data-go="all">浏览全部证据　→</button></div>
 ${focusRun?`<div class="focusbar"><span>本次调研完成</span><b>${esc(focusRun.label)}</b><em>${focusRun.stats.selected} 条选样 · ${focusRun.stats.located} 条正文 · ${focusRun.stats.positive} 条正向 · ${focusRun.stats.confirmed} 条确认</em><button data-go="all" data-group="${esc(focusRun.id)}">只看这位学者　→</button></div>`:""}
 ${dualBanner()}
 <div class="overview">
 <section><div class="sectionTitle"><h2>引用核查流程</h2><small>正文定位率　<b>${percent(nums[2],selectedN)}</b></small></div>
 <div class="flow">${nums.map((n,i)=>`<button data-go="${keys[i]}" title="${i?"查看对应证据":"查看各学者选样数"}"><span>${names[i]}</span><strong>${n}</strong><svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">${stream[i]}</svg></button>`).join("")}</div>
 <div class="hint">按学者和代表作分别计数，含重复施引论文。定位率以全部选样为分母。</div></section>
 <section><div class="sectionTitle"><h2>正向证据判定</h2><small>${positive} 条正向</small></div>
 <div class="audit"><button class="donut" data-go="confirmed" style="background:conic-gradient(#108e81 0deg ${angle(confirmed)}deg,#ed9c57 0deg ${angle(confirmed+down)}deg,#8b99b9 0deg)"><span><strong>${percent(confirmed,positive)}</strong>确认占比</span></button>
 <div class="legend">${["confirmed","needs_human","uncertain"].map((k,i)=>`<button data-go="${k}"><i style="background:${["#108e81","#ed9c57","#8b99b9"][i]}"></i>${filters[k][0]}<b>${count(k)}</b> ›</button>`).join("")}</div></div>
 <div class="hint">按复核状态统计，标签仍需人工核对。</div></section></div>
 <div class="sectionTitle separate"><h2>共同作者核验案例</h2><button data-go="unresolved" class="text">查看身份待查记录　→</button></div>
 <div class="cards">${cases.map((r,i)=>`<button class="case c${i%2}" data-play="${r.index}">
 <div class="meta">${esc(r.g.label)}　/　${esc(r.work)}　${badge(r.id)}<span class="arrow">↗</span></div>
 <h3>${esc(r.check.matches.map(m=>m.author).join("、"))}</h3>
 <div class="aff">${esc(r.check.matches[0].institution)} · ${esc(r.check.matches[0].honors.join(" / "))}</div>
 <div class="casefoot">${badge(impact[r.impact],"ok")}<span>${r.check.steps.some(s=>s.includes("回读 PDF"))?"转查 PDF 首页":"核对署名机构"}</span><b>回放决策　→</b></div>
 </button>`).join("")||"当前没有核实的案例。"}</div>
 <section id="compare"><div class="sectionTitle"><h2>学者与代表作</h2><small>点击学者展开代表作，点击绿色数字查看证据</small></div>
 <div class="tablewrap"><table><thead><tr><th>调研对象</th><th>选样</th><th>证据</th><th>正文定位率</th><th>LLM 正向</th><th>原判高置信</th></tr></thead>
 ${groups.map(g=>compareRow(g,g.stats)+g.works.map(w=>compareRow(g,w,w)).join("")).join("")}</table></div>
 <details class="part"><summary>原名单核验与重复记录</summary>${groups.map(g=>{
   const ro=g.roster||{},t=ro.tiers||{};
   return `<p>${esc(g.label)}　${ro.status==="done"?`候选 ${ro.candidates} 人　·　T1 / T2 / T3 分别为 ${t.T1||0} / ${t.T2||0} / ${t.T3||0} 人　·　命中 ${ro.hits} 行`:"未运行"}
   ${(g.duplicates||[]).map(d=>`<br>跨代表作重复　${esc(d.title)} · ${esc(d.works.join(" / "))}`).join("")}</p>`;
 }).join("")}<small>原名单命中与团队补查采用不同条件，分开计数。</small></details></section>`;
}
function compareRow(g,s,w){
 const cell=(k,v)=>`<button data-go="${k}" data-group="${g.id}" data-work="${esc(w?.key||"")}">${v}</button>`;
 const rate=percent(s.located,s.selected);
 return `<tr ${w?`hidden class="child ${g.id}"`:""}><td>${w?cell("all",esc(w.key)):`<button data-expand="${g.id}" aria-expanded="false"><b>${esc(g.label)}</b>　${esc(g.domain)}</button>`}</td>
 <td>${s.selected}</td><td>${cell("all",s.evidence)}</td><td>${cell("located",`<span class="track"><i style="width:${rate}"></i></span>${rate}`)}</td><td>${cell("positive",s.positive)}</td><td>${cell("confirmed",w?w.rows.filter(filters.confirmed[1]).length:s.confirmed)}</td></tr>`;
}

function library(){
 main.innerHTML=`<div class="heading"><h1>引用证据库</h1><button class="text" data-go="all">重置筛选 ↻</button></div>
 <div class="tools"><input type="search" id="q" value="${esc(query)}" aria-label="搜索" placeholder="搜索编号、论文、作者或原句">
 <select id="group" aria-label="学者"><option value="">全部学者</option>${groups.map(g=>`<option value="${g.id}">${esc(g.label)}</option>`).join("")}</select>
 <select id="work" aria-label="代表作"><option value="">全部代表作</option></select>
 <select id="filter" aria-label="核查状态"></select></div>
 <div class="panes"><section class="results"><div class="sectionTitle"><h2 id="total" aria-live="polite"></h2><small>按原始记录排列</small></div><div id="list"></div></section>
 <section id="detail"></section></div>`;
 $("#group").value=group;
 $("#group").onchange=e=>{group=e.target.value;work="";updateWorks();list()};
 $("#work").onchange=e=>{work=e.target.value;list()};
 $("#filter").onchange=e=>{filter=e.target.value;list()};
 $("#q").oninput=e=>{query=e.target.value;list()};
 updateWorks();list(true);
}
function updateWorks(){
 const titles=new Map(groups.filter(g=>!group||g.id===group).flatMap(g=>g.works.map(w=>[w.key,w.title])));
 $("#work").innerHTML=`<option value="">全部代表作</option>`+[...titles].map(([key,title])=>`<option title="${esc(title)}" value="${esc(key)}">${esc(key)}</option>`).join("");
 $("#work").value=work;
}
function list(keep=false){
 const q=query.trim().toLowerCase();
 const base=rows.filter(r=>(!group||r.g.id===group)&&(!work||r.w.key===work)&&(!q||
 [r.g.label,r.id,r.work,r.w.title,r.title,r.authors.join(" "),r.quotes.map(t=>t.text).join(" "),r.identity.author,r.doi,r.arxiv,...(r.check?.matches||[]).flatMap(m=>[m.author,m.institution,...m.honors])].join(" ").toLowerCase().includes(q)));
 $("#filter").innerHTML=Object.entries(filters).map(([k,[name,fn]])=>`<option value="${k}">${name} · ${base.filter(fn).length}</option>`).join("");
 $("#filter").value=filter;
 const arr=base.filter(filters[filter][1]);
 if(!keep||!arr.some(r=>r.index===selected))selected=arr[0]?.index;
 $("#total").textContent=arr.length+" 条证据";
 $("#list").innerHTML=arr.map(r=>`<button class="row" data-row="${r.index}" aria-pressed="${r.index===selected}">
 <div class="meta">${esc(r.g.label)}　·　${esc(r.work)}　/　${esc(r.id)}</div>
 <div class="rtitle">${esc(r.title)}</div>
 ${stateTag(r)} ${badge(impact[r.impact]||r.impact)} ${r.check?.status==="verified_team"?badge("团队已核实","ok"):""}
 </button>`).join("")||`<div class="blank">找不到匹配记录。<button data-go="all" class="text">清除筛选</button></div>`;
 $("#list").scrollTop=0;
 const active=$("#list [aria-pressed=true]");
 if(active&&keep) $("#list").scrollTop=active.getBoundingClientRect().top-$("#list").getBoundingClientRect().top;
 detail();
}
function quote(r){
 const text=t=>t.split(r.work).map(esc).join(`<mark>${esc(r.work)}</mark>`);
 return r.quotes.map(q=>`<blockquote>${text(q.text||"")}<div class="sub">${esc(q.section||"未识别章节")} ${q.page?" · p."+esc(q.page):""} · ${esc(q.matched_by||"")} ${q.span?.length?" · "+esc(q.span.join("–")):""}</div></blockquote>`).join("")||`<p>这条记录没有可展示的原句。</p>`;
}
function sources(r){
 const c=r.check;
 return `<div class="links">${link(r.source_url,"施引原文")} ${link(r.doi&&"https://doi.org/"+r.doi,"DOI")}
 ${c?.bib?link(c.url+"#"+c.marker,"参考条目"):""}
 ${r.arxiv?link("https://arxiv.org/abs/"+r.arxiv,"论文署名")+link("https://arxiv.org/pdf/"+r.arxiv,"PDF"):""}
 ${(c?.matches||[]).map(m=>link(m.profile,"机构主页")+m.society.map(s=>link(s.url,s.honor+" "+s.year)).join("")).join("")}</div>`;
}
function decision(r){
 const c=r.check;
 if(!c)return "";
 return `<div class="sectionTitle"><h3>共同作者补查</h3>${badge(check[c.status],c.matches.length?"ok":"")}</div>
 ${c.matches.map(m=>`<p><b>${esc(m.author)}</b> · ${esc(m.institution)} · ${esc(m.honors.join(" / "))}</p>`).join("")}
 <p>${esc(c.steps.at(-1))}</p>
 <details><summary>查看完整决策记录（${c.steps.length} 步）</summary><ol>${c.steps.map(s=>`<li>${esc(s)}</li>`).join("")}</ol></details>`;
}
function detail(){
 const r=rows[selected], box=$("#detail");
 if(!r){box.innerHTML='<div class="blank">暂无可展示的证据</div>';return}
 const id=r.identity;
 box.innerHTML=`<div class="sectionTitle"><div class="meta">${esc(r.g.label)}　/　${esc(r.work)}　/　${esc(r.id)}</div>
 ${r.check?`<button class="text" data-play="${r.index}">决策回放　→</button>`:""}</div>
 <h2>${esc(r.title)}</h2><p class="sub">${esc([r.year,r.venue,r.authors.join(", ")].filter(Boolean).join("　·　"))}</p>
 ${stateTag(r)} ${badge(impact[r.impact]||r.impact)} ${badge(status[r.text_status]||r.text_status)} ${r.needs_review?badge("系统待复核","warn"):""}
 ${dualShortcut(r)}
 <div class="part"><h3>引用原句</h3>${quote(r)}${sources(r)}</div>
 ${r.audit?.reason?`<div class="part"><h3>判定依据　${stateTag(r)}</h3><p>${esc(r.audit.reason)}</p></div>`:""}
 <div class="part">${decision(r)}</div>
 <div class="part"><h3>原系统的判定依据</h3>
 <p>${esc(pol[r.polarity])} · ${esc(r.confidence||"—")} · ${esc(r.location_method)} ${esc(r.marker)} ${esc(r.target_ref)} · ${esc(r.fulltext_source)}</p>
 <p>${esc(r.claim)}</p><p class="sub">${esc(r.non_claim)}</p></div>
 <div class="part"><h3>原系统核验的末位作者</h3><p>${esc(id.author||"—")} · ${esc(identity[id.status]||id.status)} ${esc(id.institution)} ${id.orcid?link("https://orcid.org/"+id.orcid,"ORCID"):""}</p>
 <p class="sub">${esc(id.evidence)}</p>${(r.roster||[]).map(x=>`<p>${esc(x.tier)} · ${esc(x.name)} · ${esc(x.honor)}</p>`).join("")}</div>
 <div class="part"><h3>对应代表作</h3><p>${esc(r.w.title)} · ${esc(r.w.year)}</p></div>`;
 box.scrollTop=0;
}
function chapters(r){
 const c=r.check, m=c.matches[0], pdf=c.steps.find(s=>s.includes("回读 PDF"));
 const parts=[["定位引用",r.g.label+" · "+r.work,r.title,
 `${quote(r)}${sources(r)}`]];
 if(!m)return parts.concat([["判断是否继续",check[c.status],c.steps.at(-1),
   `${r.audit?.reason?`<h3>复核意见</h3><p>${esc(r.audit.reason)}</p>`:""}
    <details><summary>查看完整决策记录</summary><ol>${c.steps.map(s=>`<li>${esc(s)}</li>`).join("")}</ol></details>${sources(r)}`]]);
 const previous=c.steps.find(s=>s.startsWith(m.alias+" · 原核查记录"));
 parts.push(["核对署名",m.alias+" → "+m.author,previous||"从论文作者名单中匹配完整姓名。",
 `<h3>施引论文署名</h3><p>${r.authors.map(a=>a===m.alias?`<mark>${esc(a)}</mark>`:esc(a)).join("　")}</p>
 <p>缩写或姓名相近只能产生候选。继续比对原文中的机构。</p>${sources(r)}`]);
 parts.push(["核对机构",pdf?"HTML 信息不足，转查 PDF 首页":"从 HTML 核对作者机构",pdf||c.steps.find(s=>s.startsWith("核对署名绑定"))||m.institution,
 `<h3>${esc(m.institution)}</h3><blockquote>${esc(pdf?c.steps.find(s=>s.startsWith("PDF 首页 ·")):m.author+" · "+m.institution)}</blockquote>${sources(r)}`]);
 parts.push(["核对荣誉",m.honors.join(" / "),m.author+" · "+m.institution,
 `<p>机构主页同时列出姓名与荣誉。${m.society.map(s=>esc(s.honor)+" 名单收录年份为 "+esc(s.year)+" 年。").join("")}</p>
 ${sources(r)}<p class="sub">荣誉以采集时的主页为准，不能据此推断发文时的头衔。</p>`]);
 parts.push(["限定结论",r.work+" · "+impact[r.impact],c.steps.at(-1),
 `<p>该论文的共同作者包括 ${esc(m.author)}。${esc(r.audit?.reason||"")}</p>${decision(r)}${sources(r)}`]);
 return parts;
}
function story(){
 const r=example;
 if(!r){main.innerHTML='<h1>暂无可回放的案例</h1>';return}
 const steps=chapters(r), [,title,desc,body]=steps[stage];
 const others=rows.filter(t=>t.check&&t.audit?.status==="uncertain").slice(0,1);
 const menu=[...new Set([...cases,...others,r])];
 main.innerHTML=`<div class="heading"><div><h1>决策回放</h1><p>依据已保存的核查记录分步展示</p></div>
 <button class="text" data-open="${r.index}">查看完整证据　→</button></div>
 <div class="options">${menu.map(t=>`<button aria-pressed="${r===t}" data-play="${t.index}">${esc(t.g.label)} · ${esc(t.id)}　${esc(t.check.matches[0]?.author||check[t.check.status])}</button>`).join("")}</div>
 <section class="replay"><div class="steps">${steps.map(([s],i)=>`<button data-stage="${i}" class="${i===stage?"current":i<stage?"past":""}"><b>${i<stage?"✓":i+1}</b>${s}</button>`).join("")}</div>
 <div class="frame"><div class="meta">${esc(r.work)}　/　${esc(r.id)}　·　第 ${stage+1} 步，共 ${steps.length} 步</div><h2>${esc(title)}</h2><p>${esc(desc)}</p>
 <div class="material">${body}</div></div>
 <div class="controls"><button data-stage="${stage-1}" ${!stage?"disabled":""}>← 上一步</button><small>可用键盘 ← → 切换</small><button class="primary" data-stage="${(stage+1)%steps.length}">${stage+1<steps.length?"下一步　→":"重新回放　↻"}</button></div></section>`;
}
document.addEventListener("click",e=>{
 const b=e.target.closest("button"); if(!b)return;
 const d=b.dataset;
 if(d.page)show(d.page);
 if(d.go==="sample")$("#compare").scrollIntoView();
 else if(d.go)explore(d.go,d.group,d.work);
 if(d.expand){
   const on=b.getAttribute("aria-expanded")==="true";
   b.setAttribute("aria-expanded",String(!on));
   document.querySelectorAll(".child."+CSS.escape(d.expand)).forEach(tr=>tr.hidden=on);
 }
 if(d.play!==undefined)play(+d.play);
 if(d.open!==undefined)explore("all",rows[d.open].g.id,rows[d.open].work,+d.open);
 if(d.row!==undefined){
   selected=+d.row;
   document.querySelectorAll("[data-row]").forEach(el=>el.setAttribute("aria-pressed",String(el===b)));
   detail();
   if(matchMedia("(max-width:800px)").matches)$("#detail").scrollIntoView();
 }
 if(d.stage!==undefined){stage=+d.stage;story();window.scrollTo(0,0)}
 if(d.skip!==undefined){runDone=true;runStage=runStages(activeRun).length-1;clearRunTimer();runView()}
 if(d.finish!==undefined){runFocus=activeRun.id;show("home")}
 if(d.liveFinish!==undefined){runFocus="";live=null;dualSource="snapshot";show("home")}
});
document.addEventListener("keydown",e=>{
 if(page!=="story"||e.altKey||e.ctrlKey||e.metaKey)return;
 const diff=e.key==="ArrowLeft"?-1:e.key==="ArrowRight"?1:0;
 if(diff&&example&&stage+diff>=0&&stage+diff<chapters(example).length){
   stage+=diff;story();window.scrollTo(0,0);
 }
});
$("#fs").hidden=!document.fullscreenEnabled;
$("#fs").onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
$("footer").textContent="LLM 逐条判定；共同署名不代表个人评价。　·　"+DATA.source+"　·　生成于 "+DATA.generated_at.slice(0,10);
show(location.hash==="#dual"?"dual":"home");
