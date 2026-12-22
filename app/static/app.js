"use strict";
const $ = id => document.getElementById(id);
const esc = val => String(val ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const displayDate = v => v ? new Date(v).toLocaleString() : "";
let currentView="workspace", mode="auto", currentRun=null, toastTimer;
const titles={workspace:"Agent workspace",documents:"Knowledge base",graph:"Knowledge map",actions:"Human review",history:"Run history",evaluation:"Evaluation lab",audit:"Audit trail"};
function error(e){$("error").textContent=e.message||String(e);$("error").classList.remove("hidden")}
function clearError(){$("error").classList.add("hidden")}
async function api(url,options={}){
  const r=await fetch(url,options);
  if(!r.ok){let data;try{data=await r.json()}catch{};throw new Error(typeof data?.detail==="string"?data.detail:`Request failed (${r.status})`)}
  return r.json()
}
function post(url,body){return api(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)})}
function toast(msg){clearTimeout(toastTimer);$("toast").textContent=msg;$("toast").classList.remove("hidden");toastTimer=setTimeout(()=>$("toast").classList.add("hidden"),3500)}
function badge(status){const cls=["grounded","approved","complete"].includes(status)?"good":status==="pending"?"pending":"rejected";return `<span class="pill ${cls}">${esc(status.replaceAll("_"," "))}</span>`}
function empty(title,detail){return `<div class="empty"><h3>${esc(title)}</h3><p>${esc(detail)}</p></div>`}
async function refreshMetrics(){
  const data=await api("/api/dashboard");
  for(const [key,id] of Object.entries({documents:"metric-docs",chunks:"metric-chunks",runs:"metric-runs",pending:"metric-pending"})) $(id).textContent=data[key];
  $("review-count").textContent=data.pending;
}
async function navigate(view){
  if(!titles[view])return;
  currentView=view;clearError();
  document.querySelectorAll(".view").forEach(el=>el.classList.toggle("active",el.id===view));
  document.querySelectorAll(".nav-item").forEach(el=>el.classList.toggle("active",el.dataset.view===view));
  $("crumb").textContent=titles[view];
  try{
    if(view==="documents")await loadDocs();
    if(view==="graph")await loadGraph();
    if(view==="actions")await loadActions();
    if(view==="history")await loadHistory();
    if(view==="evaluation")await loadEval();
    if(view==="audit")await loadAudit();
    await refreshMetrics();
  }catch(e){error(e)}
}
document.querySelectorAll(".nav-item").forEach(el=>el.addEventListener("click",()=>navigate(el.dataset.view)));
function selectMode(next){mode=next;document.querySelectorAll(".mode-toggle button").forEach(b=>b.classList.toggle("selected",b.dataset.mode===next))}
document.querySelectorAll(".mode-toggle button").forEach(b=>b.addEventListener("click",()=>selectMode(b.dataset.mode)));
document.querySelectorAll("[data-prompt]").forEach(b=>b.addEventListener("click",()=>{$("question").value=b.dataset.prompt;selectMode(b.dataset.promptMode);$("question").focus()}));
$("run-form").addEventListener("submit",async e=>{
  e.preventDefault();clearError();const btn=$("run-button");btn.disabled=true;btn.textContent="Running…";
  try{const run=await post("/api/runs",{question:$("question").value,mode});renderRun(run);await refreshMetrics();$("run-result").scrollIntoView({behavior:"smooth",block:"start"})}catch(e){error(e)}finally{btn.disabled=false;btn.innerHTML="Run agents <span>↗</span>"}
});
function renderRun(run){
  currentRun=run;
  const sources=Object.fromEntries(run.sources.map(s=>[s.id,s]));
  const claims=run.claims.map((c,i)=>{
    const s=sources[c.evidence_id];
    return `<div class="claim"><div class="subhead">Evidence ${i+1}</div><q>${esc(c.quote)}</q><button class="source-link" data-doc="${esc(s.doc_id)}">${esc(s.title)} · Lines ${s.start_line}–${s.end_line} · Score ${s.score.toFixed(2)} ↗</button></div>`
  }).join("");
  $("run-result").innerHTML=`<div class="panel"><div class="result-header"><h2>Run result</h2>${badge(run.status)}</div><p>${esc(run.question)}</p><div class="meta">${esc(run.id)} · ${esc(run.engine)}</div><div class="source-count">${run.metrics.validated_excerpt_count} validated excerpts · ${run.metrics.retrieved_count} retrieved passages</div>${claims||empty("Insufficient evidence","No source-grounded result could be produced.")}<div class="result-note">${esc(run.notice)}</div>${run.action?`<div class="list-row"><div><h3>Human review record</h3><p>${esc(run.action.summary)}</p></div>${badge(run.action.status)}<button class="secondary" data-goto="actions">Review →</button></div>`:""}</div>
  <div class="panel"><div class="panel-top"><h2>Execution trace</h2><span class="tag">${run.trace.length} stages</span></div>${run.trace.map(t=>`<div class="trace-row"><b>${esc(t.agent)}</b><span>${esc(t.detail)}</span><span>${t.duration_ms.toFixed(1)} ms</span></div>`).join("")}</div>`;
  $("run-result").classList.remove("hidden");
}
async function loadDocs(){
  const docs=await api("/api/documents");$("docs-total").textContent=`${docs.length} sources`;
  $("docs-list").innerHTML=docs.map(d=>`<div class="list-row"><div><h3>${esc(d.title)}</h3><small>${esc(d.category)} · ${esc(d.origin)} · ${d.chunks} passages</small></div><button class="secondary" data-doc="${esc(d.id)}">View source</button></div>`).join("")||empty("No documents","Upload a source to begin.");
}
$("upload-form").addEventListener("submit",async e=>{
  e.preventDefault();clearError();const button=e.target.querySelector("button");button.disabled=true;
  try{const f=$("file").files[0];if(!f)throw Error("Choose a document.");const data=new FormData();data.append("file",f);data.append("category",$("category").value);
    const result=await api("/api/documents",{method:"POST",body:data});$("upload-status").textContent=result.created?"Document indexed successfully.":"This document is already indexed.";e.target.reset();await loadDocs();await refreshMetrics();toast("Knowledge base updated");
  }catch(e){error(e)}finally{button.disabled=false}
});
async function showDoc(id){
  const d=await api("/api/documents/"+encodeURIComponent(id));$("doc-title").textContent=d.title;$("doc-text").textContent=d.text.split("\n").map((line,i)=>String(i+1).padStart(3," ")+"  "+line).join("\n");$("doc-dialog").showModal();
}
$("close-dialog").addEventListener("click",()=>$("doc-dialog").close());
async function loadGraph(){
  const g=await api("/api/graph"), cats=g.nodes.filter(n=>n.type==="category"), docs=Object.fromEntries(g.nodes.filter(n=>n.type==="document").map(n=>[n.id,n]));
  $("graph-content").innerHTML=`<div class="panel-top"><div><h2>Indexed knowledge relationships</h2><p>Rule-based category map, not a semantic ontology.</p></div><span class="tag">${g.nodes.length} nodes · ${g.edges.length} edges</span></div><div class="graph-grid">${cats.map(c=>`<div class="graph-row"><div class="graph-category">${esc(c.label)}</div><div class="graph-edge"></div><div class="graph-docs">${g.edges.filter(e=>e.source===c.id).map(e=>`<button data-doc="${esc(e.target)}"><b>${esc(docs[e.target].label)}</b><small>${docs[e.target].chunks} passages</small></button>`).join("")}</div></div>`).join("")}</div>`
}
async function loadActions(){
  const rows=await api("/api/actions");
  $("action-list").innerHTML=rows.length?rows.map(a=>`<article class="panel review-card"><div class="panel-top"><div><h3>${esc(a.summary)}</h3><p>${esc(a.id)} · ${esc(displayDate(a.created))}</p></div>${badge(a.status)}</div><button class="secondary" data-run="${esc(a.run_id)}">View grounded run</button>${a.status==="pending"?`<form data-action="${esc(a.id)}"><label>Reviewer display name<input name="reviewer" required minlength="2" maxlength="80"></label><label>Decision rationale<input name="note" required minlength="3" maxlength="500"></label><div class="decision-buttons"><button class="secondary" type="submit" value="rejected">Reject</button><button class="primary" type="submit" value="approved">Approve</button></div></form>`:`<div class="result-note">Reviewed by ${esc(a.reviewer)}: ${esc(a.decision_note)}. No external action was executed.</div>`}</article>`).join(""):`<div class="panel">${empty("No review requests","Create an agent run in Prepare review mode.")}</div>`
}
$("action-list").addEventListener("submit",async e=>{
  e.preventDefault();const form=e.target;if(!form.dataset.action)return;clearError();const data=new FormData(form);const decision=e.submitter?.value;
  if(!decision)return;
  try{await post("/api/actions/"+form.dataset.action+"/decision",{reviewer:data.get("reviewer"),note:data.get("note"),decision});await loadActions();await refreshMetrics();toast("Review decision recorded")}catch(e){error(e)}
});
async function loadHistory(){
  const rows=await api("/api/runs");
  $("history-list").innerHTML=rows.map(r=>`<div class="list-row"><div><h3>${esc(r.question)}</h3><small>${esc(displayDate(r.created))} · ${esc(r.mode)} · ${esc(r.id)}</small></div>${badge(r.status)}<button class="secondary" data-run="${esc(r.id)}">Open</button></div>`).join("")||empty("No agent runs yet","Run a task to see its execution history.");
}
async function openRun(id){const r=await api("/api/runs/"+encodeURIComponent(id));await navigate("workspace");renderRun(r);$("run-result").scrollIntoView({behavior:"smooth"})}
async function loadEval(){
  const r=await api("/api/evaluations/latest");renderEval(r)
}
function renderEval(r){
  $("evaluation-content").innerHTML=r?`<div class="report-metrics"><div><span>Pass rate</span><strong>${Math.round(r.pass_rate*100)}%</strong><span>Expected evidence verified</span></div><div><span>Retrieval recall</span><strong>${Math.round(r.retrieval_recall*100)}%</strong><span>Expected passage retrieved</span></div><div><span>Cases</span><strong>${r.count}</strong><span>Synthetic test queries</span></div></div><p class="muted">${esc(r.method)}</p>${r.cases.map(c=>`<div class="list-row"><div><h3>${esc(c.question)}</h3><small>Expected: ${esc(c.expected_document||"Abstain without evidence")} · ${esc(c.expected_quote||"No quote")}</small></div><span class="pill ${c.passed?"good":"rejected"}">${c.passed?"PASS":"FAIL"}</span></div>`).join("")}`:empty("Benchmark not run yet","Run the fixed evidence-retrieval test suite.");
}
$("benchmark-button").addEventListener("click",async e=>{clearError();const b=e.target;b.disabled=true;b.textContent="Running…";try{renderEval(await post("/api/evaluations",{}));toast("Benchmark completed")}catch(e){error(e)}finally{b.disabled=false;b.textContent="Run benchmark"}});
async function loadAudit(){
  const rows=await api("/api/audit");
  $("audit-list").innerHTML=rows.length?rows.map(a=>`<div class="list-row"><div class="audit-detail"><details><summary><b>${esc(a.event)}</b> · ${esc(a.run_id||"system")}</summary><pre>${esc(JSON.stringify(a.payload,null,2))}</pre></details><small>${esc(displayDate(a.created))} · Event #${a.seq}</small></div></div>`).join(""):empty("No events yet","Run an agent or upload a document to create audit events.");
}
document.addEventListener("click",async e=>{
  const b=e.target.closest("[data-doc],[data-run],[data-goto]");if(!b)return;try{if(b.dataset.doc)await showDoc(b.dataset.doc);if(b.dataset.run)await openRun(b.dataset.run);if(b.dataset.goto)await navigate(b.dataset.goto)}catch(e){error(e)}
});
(async()=>{try{
  const data=await api("/api/status");$("provider").textContent=data.provider;$("engine-tag").textContent=data.provider;
  $("pipeline-stages").innerHTML=data.agents.map((a,i)=>`<div class="stage"><div class="stage-circle">${i===4?"✓":String(i+1).padStart(2,"0")}</div><div><h3>${esc(a.name)}${i===4?" (optional)":""}</h3><p>${esc(a.description)}</p></div></div>`).join("");
  await refreshMetrics()
}catch(e){error(e)}})();
