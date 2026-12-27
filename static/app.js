"use strict";
const $ = id => document.getElementById(id);
const customer = document.body.classList.contains("chat");
const paths = {
  parcel:"M12 2 22 7v10l-10 5-10-5V7z M2 7l10 5 10-5 M12 12v10 M7 4.5l10 5V13",
  back:"M14 5l-7 7 7 7", plus:"M12 4v16M4 12h16",
  send:"m3 3 19 9-19 9 3-9z M6 12h16",
  filter:"M3 7h4m4 0h10M3 17h10m4 0h4 M7 5h4v4H7zM13 15h4v4h-4z",
  search:"M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0 M16 16l6 6",
  open:"M14 3h7v7m0-7L10 14 M10 5H4v15h15v-6",
  clock:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M12 6v6l4 2",
  coin:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M8 7h8M8 10h8M8 7h2a3 3 0 0 1 0 6H8l6 5",
  chat:"M3 4h18v13H9l-6 4z M8 9h8M8 13h4",
  check:"M21 10a9 9 0 1 1-6-7 M8 11l4 4L22 4",
  route:"M8 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0 M8 6h8a3 3 0 0 1 0 6H7a3 3 0 0 0 0 6h14m-4-4 4 4-4 4"
};
for (const i of document.querySelectorAll("i[data-icon]")) {
  // Only the fixed icon paths above are used in this markup.
  i.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[i.dataset.icon]}"/></svg>`;
}
const reasons = {
  CUSTOMER_NOT_REACHABLE:"Customer unreachable", ADDRESS_ISSUE:"Address issue",
  FUTURE_DELIVERY_REQUESTED:"Future delivery requested", CUSTOMER_REFUSED:"Customer refused",
  COD_NOT_READY:"COD not ready"
};
const statuses = {
  waiting:"Waiting", human:"Human review", uncertain:"Unverified", reattempt:"Reattempt",
  address_update:"Address updated", prepaid:"Prepaid", rto:"Return to origin", opt_out:"Opted out", closed:"Closed"
};
const outreachStates = {
  queued:"Queued",accepted:"Accepted by provider",failed:"Failed",unconfigured:"Not configured",
  expired:"Expired",cancelled:"Cancelled",uncertain:"Unverified",retry:"Retry scheduled",
  sending:"Sending",delivered:"Delivered"
};
function outreach(c) {
  if(c.channel!=="pilot" || !c.outreach) return "";
  return (outreachStates[c.outreach] || c.outreach) +
    (c.outreach_late ? " · No WhatsApp delivery receipt within 30 min" : "");
}
const languages = {en:"English",hi:"Hindi",ta:"Tamil",hinglish:"Hinglish",auto:"Automatic",unknown:"Unknown"};
const label = (key,v) => ({reason:reasons,status:statuses,lang:languages,owner:{bot:"Assistant",human:"Agent"}}[key]?.[v] || v);
const clock = new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",hour:"2-digit",minute:"2-digit"});
const date = new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",day:"numeric",month:"short"});
const time = at => clock.format(at*1000);
const stamp = at => date.format(at*1000)+" · "+time(at);
const age = c => Math.max(0,Math.floor((Date.now()/1000-c.started)/60));
function el(tag, content, cls) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (content != null) node.textContent = content;
  return node;
}
const base = customer ? "/api/chat/" : "/api/ops/";
let id = customer ? location.pathname.split("/").filter(Boolean).pop() : null;
let model, busy=false, generation=0, online=false, listKey, threadKey, revision, draftRevision;
let operationError="";
const filters = {};
const endpoint = () => base+encodeURIComponent(id);
async function request(url,data) {
  const res=await fetch(url,{cache:"no-store",signal:AbortSignal.timeout(30000),
    ...(data && {method:"POST"}),
    ...(data && Object.keys(data).length && {body:JSON.stringify(data),headers:{"Content-Type":"application/json"}})});
  if (!res.ok) {
    const error=new Error(res.status);
    if(res.status===422) error.detail=(await res.json().catch(()=>null))?.detail;
    throw error;
  }
  return res.status===204 ? {} : res.json();
}
function connection(state) {
  online=state;
  $("sync").textContent=customer ? (state?copy.live:copy.offline) : (state?"Live":"Reconnecting");
  $("sync").classList.toggle("live",state);
  controls();
}
function controls() {
  $("send").disabled=busy || !online || !$("text").value.trim();
  $("text").readOnly=busy;
  if(customer) {
    $("stop").disabled=busy || !online;
    for(const button of $("thread").querySelectorAll("button")) button.disabled=busy || !online;
    for(const input of $("thread").querySelectorAll("input")) input.readOnly=busy;
  }
  else {
    $("quick").disabled=busy;
    for(const key of ["takeover","confirm","demo","start","ring","guided"]) $(key).disabled=busy || !online;
    $("cases").inert=busy;
  }
}
function showError(message, transient=false) {
  if(!transient) operationError=message;
  $("error").textContent=message;
  $("error").hidden=!message;
}
function renderThread(c) {
  const guide=customer && c.status==="waiting" ? c.guide : null;
  if(customer) localizeChat(guide?.lang || c.lang);
  else {
    const choices=JSON.stringify(c.templates);
    const quick=$("quick");
    if(quick.dataset.choices!==choices){
      quick.dataset.choices=choices;
      quick.replaceChildren(new Option("Insert quick reply…",""),...Object.values(c.templates).map(t=>new Option(t,t)));
    }
  }
  revision=c.revision;
  // After a conflict, bind the retry to this refresh only.
  if(draftRevision===null) draftRevision=revision;
  if(customer) $("stop").hidden=c.status==="opt_out";
  $("brand").textContent=c.brand;
  $("awb").textContent="AWB "+c.awb;
  const closed = !["waiting","human","uncertain"].includes(c.status);
  const locked = closed || (!customer && (c.owner!=="human" || c.status==="uncertain"));
  $("compose").hidden=locked;
  $("warning").hidden=!locked;
  $("warning").textContent=closed ? (c.status==="opt_out"?"Messaging stopped.":"This conversation is closed.") :
    c.status==="uncertain"?"Verify the shipment before continuing.":"Take over to reply as an agent.";
  if(customer && closed) $("warning").textContent=c.status==="opt_out" ? copy.stopped : copy.closed;
  const box=$("thread"), key=JSON.stringify([id,c.messages,c.revision,guide]);
  if(threadKey===key) return;
  const scroll=!threadKey || box.scrollHeight-box.clientHeight-box.scrollTop<80 || box.querySelector(".panel");
  threadKey=key;
  const nodes=c.messages.map((m,index)=>{
    const mine=customer === (m.role==="customer");
    const item=el("article",null,mine?"mine":"");
    const name=customer ? copy[m.role] : {customer:"Customer",bot:"Delivery assistant",human:"Support agent"}[m.role];
    const active=guide && index===c.messages.length-1 && m.role==="bot";
    item.append(el("small",name+" · "+time(m.at)+" IST"),
      active && guide.review ? reviewCard(guide.review) : el("p",m.text));
    if(active) renderGuide(item,guide,c.revision);
    return item;
  });
  box.replaceChildren(...nodes);
  if(scroll) box.scrollTop=box.scrollHeight;
}
function detail(c) {
  $("detail").hidden=false;
  $("empty").hidden=true;
  $("takeover").hidden=!["waiting","human"].includes(c.status);
  $("takeover").textContent=c.owner==="human"?"Resume bot":"Take over";
  $("takeover").onclick=()=>post(endpoint()+(c.owner==="human"?"/resume":"/takeover"),{revision});
  $("ring").hidden=!c.can_call;
  $("ring").onclick=()=>post(endpoint()+"/call",{revision});
  $("customer").hidden=!c.customer_id;
  if(!$("customer").hidden) $("customer").href="/chat/"+encodeURIComponent(c.customer_id);
  else $("customer").removeAttribute("href");
  $("owner").textContent=label("owner",c.owner)+" · "+label("status",c.status);
  for(const k of ["status","reason","lang"]) $(k).textContent=label(k,c[k]||"unknown");
  $("started").textContent=stamp(c.started)+" IST";
  $("outreach").textContent=outreach(c);
  $("outreach").hidden=$("outreachLabel").hidden=!$("outreach").textContent;
  $("outreach").classList.toggle("late",!!c.outreach_late);
  $("timeline").replaceChildren(...c.timeline.map(t=>{
    const li=el("li",t.text);
    li.append(el("small",stamp(t.at)));
    return li;
  }));
  renderThread(c);
}
function updateFilters() {
  for(const key in filters) {
    const input=filters[key];
    const vals=key==="age"?["Under 30 min","30–119 min","2 hours or more"]:
      [...new Set(model.cases.map(c=>c[key]||"unknown"))].sort();
    const existing=input.value;
    if(existing&&!vals.includes(existing)) vals.push(existing);
    if(input.dataset.options===JSON.stringify(vals)) continue;
    input.dataset.options=JSON.stringify(vals);
    input.length=1;
    for(const val of vals) input.add(new Option(label(key,val),val));
    input.value=existing;
  }
}
function inbox() {
  if(!model || busy) return;
  const q=$("search").value.trim().toLowerCase();
  const rows=model.cases.filter(c=>String(c.awb).toLowerCase().includes(q) &&
    Object.entries(filters).every(([key,input])=>{
      if(!input.value) return true;
      if(key==="age") return input.selectedIndex===(age(c)<30?1:age(c)<120?2:3);
      return input.value===(c[key]||"unknown");
    }));
  $("toggle").classList.toggle("active",Object.values(filters).some(f=>f.value));
  const priority=c=>({uncertain:0,human:1,waiting:2}[c.status]??3);
  rows.sort((a,b)=>priority(a)-priority(b)||b.updated-a.updated);
  $("count").textContent=rows.length;
  if(!rows.some(c=>c.id===id)) {
    select(matchMedia("(max-width: 760px)").matches ? null : rows[0]?.id);
  }
  const key=JSON.stringify([rows,id]);
  if(listKey===key) return;
  listKey=key;
  const focus=document.activeElement.dataset.case;
  const nodes=rows.map(c=>{
    const btn=el("button");
    btn.dataset.case=c.id;
    btn.setAttribute("aria-pressed",c.id===id);
    btn.append(el("b",c.brand),el("small",time(c.updated)+" IST"),el("span",c.awb,"code"),
      el("span",label("status",c.status),"badge "+c.status),el("span",label("reason",c.reason),"issue"));
    const state=outreach(c);
    if(state) btn.append(el("span","Outreach · "+state,c.outreach_late?"issue late":"issue"));
    btn.onclick=()=>{
      if(busy) return;
      document.body.classList.add("viewing");
      if(id!==c.id) {select(c.id); inbox(); refresh();}
    };
    return btn;
  });
  $("cases").replaceChildren(...nodes);
  if(focus) nodes.find(n=>n.dataset.case===focus)?.focus({preventScroll:true});
  if(!nodes.length) $("cases").append(el("p",model.cases.length?"No matches. Try clearing filters.":"No cases yet."));
  $("emptyTitle").textContent=model.cases.length?"Select a case":"Your inbox is clear";
  $("emptyText").textContent=model.cases.length?"Choose a shipment to see its conversation and activity.":
    model.demo?"Create a demo case to try a delivery conversation.":"New delivery issues will appear here.";
  $("start").hidden=!model.demo||!!model.cases.length;
}
function select(next) {
  if(id===next) return;
  id=next;
  threadKey=null;
  draftRevision=undefined;
  showError("");
  $("text").value="";
  $("detail").hidden=true;
  $("empty").hidden=false;
  if(!id) document.body.classList.remove("viewing");
}
function overview() {
  $("demo").hidden=$("guided").hidden=!model.demo;
  const m=model.metrics;
  $("cohort").textContent=({demo:"Simulated cases only.",pilot:"Pilot metrics only.",eval:"Sandbox metrics only."})[m.cohort]||"";
  $("impact").textContent=m.cohort==="pilot" ?
    "Cohort RTO "+(m.cohort_rto_pct==null?"—":m.cohort_rto_pct+"%")+
    " · NDR RTO "+(m.ndr_rto_pct==null?"—":m.ndr_rto_pct+"%")+
    " · Reattempt success "+(m.reattempt_success_pct==null?"—":m.reattempt_success_pct+"%")+
    " · Delivered rescues "+m.delivered_rescues+" · Pending outcomes "+m.delivery_pending+
    " · Rescued "+(m.rescued_pct==null?"—":m.rescued_pct+"%")+
    " · Cost per rescue "+(m.cost_per_rescue==null?"—":"₹"+m.cost_per_rescue.toLocaleString("en-IN")+(m.cost_per_rescue>10?" (above ₹10)":"")) :
    "Recovery actions include reattempts, address updates and prepaid switches. Delivery is unverified."+
    (m.estimated_cost_per_rescue==null?"":" Cost is an estimate of messages, AI and calls for every case, without staff time.");
  const cost=m.cohort==="pilot" ? m.cost_per_rescue : m.estimated_cost_per_rescue;
  $("cost").textContent=cost==null ? "—" : "₹"+cost.toFixed(2);
  $("costLabel").firstChild.textContent=m.cohort==="pilot" ? "Cost per rescue" : "Cost per rescue (est.)";
  $("costTile").title="Client limit: ₹10 per rescue";
  for(const k of ["contacted","resolved","recovery_rate","median_minutes"]) {
    const n=model.metrics[k];
    $(k).textContent=n==null?"—":n.toLocaleString("en-IN",{maximumFractionDigits:1})+
      (k==="recovery_rate"?"%":k==="median_minutes"?" min":"");
    if(k==="recovery_rate") $(k).textContent=m.recovery_actions+" · "+$(k).textContent;
  }
  updateFilters();
  inbox();
}
let timer;
async function refresh() {
  clearTimeout(timer);
  if(busy) return;
  const run=++generation;
  try {
    if(!customer){
      const next=await request("/api/ops");
      if(run!==generation) return;
      model=next;
      overview();
    }
    if(id) {
      const c=await request(endpoint());
      if(run!==generation) return;
      if(customer) {renderThread(c); renderCall(c);} else detail(c);
    }
    if(!online) showError(operationError);
    connection(true);
  } catch(err) {
    if(run!==generation) return;
    connection(false);
    if(customer && ["403","404","410"].includes(err.message)){
      $("thread").replaceChildren();
      threadKey=null;
      $("brand").textContent="Delivery support";
      $("awb").textContent="";
      $("compose").hidden=true;
      $("warning").hidden=$("stop").hidden=true;
      showError(copy.unavailable,true);
    } else showError(operationError || (customer ? copy.retry : "Unable to refresh. Retrying…"),true);
  } finally {
    if(run===generation) timer=setTimeout(refresh,3000);
  }
}
async function post(url,data={}) {
  if(busy || !online) return;
  busy=true;
  generation++;
  controls();
  showError("");
  try {
    const response=await request(url,data);
    if(data.text) {
      $("text").value="";
      draftRevision=undefined;
    }
    if(data.reason) {
      reset();
      select(response.id);
      document.body.classList.add("viewing");
    }
  } catch (err) {
    if(err.message==="409" && data.text) draftRevision=null;
    if(customer && data.address && err.message==="422") invalidAddress(err.detail?.field);
    else if(customer) showError(err.message==="409" ? copy.stale : err.message==="422" ? copy.declined : copy.failed);
    else showError(err.message==="409" ? "The conversation changed. Review the latest messages before retrying." :
      err.detail==="Message blocked by policy" ? "Message blocked. Remove price promises, discounts, refunds, payment details, passwords, OTPs or links before sending." :
      err.message==="422" ? "Message declined. Review the text and try again." :
      "Could not confirm the request. Check the conversation before retrying.");
  } finally {
    busy=false;
    await refresh();
    controls();
  }
}
function reset() {
  $("search").value="";
  for(const input of Object.values(filters)) input.value="";
  $("filters").hidden=true;
  $("toggle").setAttribute("aria-expanded","false");
}
if(customer) {
  $("stop").onclick=()=>post(endpoint()+"/messages",{text:"STOP",revision});
} else {
  for(const key of ["brand","reason","lang","status","owner","age"]) {
    const input=filters[key]=el("select");
    const name=key==="lang"?"Language":key[0].toUpperCase()+key.slice(1);
    input.setAttribute("aria-label",name);
    input.add(new Option(name,""));
    $("reset").before(input);
    input.onchange=()=>{inbox(); refresh()};
  }
  $("search").oninput=()=>{inbox(); refresh()};
  $("quick").onchange=e=>{
    const input=$("text"), quick=e.target;
    if(!quick.value) return;
    const reply=input.value.trim() ? input.value+"\n"+quick.value : quick.value;
    quick.value="";
    if(reply.length>input.maxLength) return showError("Shorten your draft before inserting a quick reply.");
    input.value=reply;
    input.dispatchEvent(new Event("input"));
    input.focus();
  };
  $("reset").onclick=()=>{reset(); inbox(); refresh()};
  $("back").onclick=()=>document.body.classList.remove("viewing");
  $("toggle").onclick=()=>{
    $("filters").hidden=!$("filters").hidden;
    $("toggle").setAttribute("aria-expanded",!$("filters").hidden);
  };
  for(const [value,text] of Object.entries(reasons)) $("scenario").add(new Option(text,value));
  $("start").onclick=$("demo").onclick=()=>$("dialog").showModal();
  $("cancel").onclick=()=>$("dialog").close();
  $("create").onsubmit=e=>{
    e.preventDefault();
    $("dialog").close();
    post("/api/ops/demo",{reason:$("scenario").value});
  };
}
$("text").oninput=()=>{
  // Keep a draft tied to the message it answers, even when polling updates the thread.
  draftRevision=$("text").value.trim() ? draftRevision ?? revision : undefined;
  if(online) showError("");
  controls();
};
$("text").onkeydown=e=>{
  if(customer && e.key==="Enter"&&!e.shiftKey&&!e.isComposing) {
    e.preventDefault();
    $("compose").requestSubmit();
  }
};
$("compose").onsubmit=e=>{
  e.preventDefault();
  if(!$("compose").hidden && !$("send").disabled)
    post(endpoint()+"/messages",{text:$("text").value.trim(),revision:draftRevision ?? revision});
};
window.addEventListener("online",refresh);
refresh();
