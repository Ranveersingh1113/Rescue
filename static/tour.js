"use strict";

// The guided demo. Every step uses the real app and the carrier's test system.
const pause=ms=>new Promise(done=>setTimeout(done,ms));
const tour={step:-1,busy:false,id:null,link:null};
const inDays=n=>new Intl.DateTimeFormat("en-US",{timeZone:"Asia/Kolkata",weekday:"short"}).format(Date.now()+n*86400000);
// Couriers do not work on Sundays, so never ask for one.
const wish=()=>inDays(2)==="Sun" ? "Main bahar tha, kal shaam ko bhej do" : "Main ghar par nahi tha, parso shaam ko bhej do";

async function failure(reason,language) {
  const {awb}=await request("/api/ops/failure",{reason,language});
  const start=Date.now();
  while(Date.now()-start<60000) {
    await pause(1000);
    await refresh();
    const found=model?.cases.find(c=>c.awb===awb);
    if(found) {
      reset();
      select(found.id);
      document.body.classList.add("viewing");
      await refresh();
      tour.id=found.id;
      tour.link=(await request("/api/ops/"+encodeURIComponent(found.id))).customer_id;
      return tour.seconds=Math.max(1,Math.round((Date.now()-start)/1000));
    }
  }
  throw new Error("not found");
}
async function write(text,done) {
  const chat="/api/chat/"+encodeURIComponent(tour.link);
  await request(chat+"/messages",{text,revision:(await request(chat)).revision});
  if(id!==tour.id) select(tour.id);
  await refresh();
  // The visitor can write anything, so the bot may need another answer first.
  if(!done(await request(chat))) throw new Error("unfinished");
}
const steps=[
  {title:"A delivery fails",
    text:()=>"We will ask Dellivery's test system to record a failed delivery for Asha, a made-up customer who was not home. Nobody tells the inbox. It has to notice by itself.",
    action:"Make a delivery fail",run:()=>failure("CUSTOMER_NOT_REACHABLE","hinglish")},
  {title:"The app finds it and says hello",spot:"thread",
    text:()=>`Found in about ${tour.seconds} seconds. The bot opened a chat in Hinglish, the language on Asha's order. It asks what is needed for this type of failure: a new day and time.`,action:"Next"},
  {title:"The customer replies",spot:"thread",input:wish,
    text:()=>"This says “I wasn't home, send it another evening” in Hinglish. Send it as Asha, or write your own in English, Hindi, Hinglish or Tamil.",
    action:"Send as customer",run:text=>write(text,c=>c.guide?.review)},
  {title:"The bot reads it back",spot:"thread",input:()=>"haan theek hai",
    text:()=>"Nothing has changed at the carrier yet. The bot worked out the exact date and is waiting for a clear yes. This reply means “yes, that's fine”.",
    action:"Send as customer",run:text=>write(text,c=>c.status!=="waiting")},
  {title:"The carrier is updated",spot:"timeline",
    text:()=>"The timeline shows every step: who read the message, the customer's yes, and the carrier's own confirmation. If a reply from the carrier gets lost, the app checks first and never books twice.",action:"Next"},
  {title:"What if nobody replies?",
    text:()=>"The bot sends one reminder after 30 minutes. If there is still no answer, it calls once, between 9 am and 9 pm. Let's make a second delivery fail and skip the waiting.",
    action:"Make another one fail",run:()=>failure("CUSTOMER_NOT_REACHABLE","en")},
  {title:"The app calls the customer",spot:"timeline",phone:true,
    text:()=>"Open the customer's phone in a new tab and answer. Say or tap a day and time, then come back here. The call follows the same rules and asks for the same yes.",action:"Next"},
  {title:"People stay in charge",spot:"takeover",
    text:()=>"On any open chat, a team member can take over and the bot goes quiet. Replies that promise refunds or discounts are blocked. If a customer says STOP, all messages to that number end.",action:"Next"},
  {title:"Was it worth it?",spot:"metrics",
    text:()=>`These numbers count every test chat here. Cost per rescue is an estimate of messages, AI and calls. Dellivery's limit is ₹10. A returned parcel costs ₹150 to ₹200.`,action:"Finish"}
];
function spot(name) {
  document.querySelector(".spot")?.classList.remove("spot");
  const target=name && $(name);
  if(!target) return;
  target.classList.add("spot");
  (name==="timeline" ? target.lastElementChild : target)?.scrollIntoView({block:"nearest"});
}
function closeTour() {
  tour.step=-1;
  spot();
  $("tour").hidden=true;
  $("guided").focus();
}
function showStep(n) {
  tour.step=n;
  const s=steps[n], box=$("tour");
  const title=el("h2",s.title), close=el("button","×");
  close.type="button";
  close.setAttribute("aria-label","Close guided demo");
  close.onclick=closeTour;
  const head=el("div",null,"tourhead");
  head.append(el("small",`Step ${n+1} of ${steps.length}`),close);
  const form=el("form"), problem=el("p",null,"late"), go=el("button",s.action,"primary");
  problem.setAttribute("role","alert");
  form.append(head,title,el("p",s.text()));
  let input;
  if(s.input) {
    input=el("textarea");
    input.rows=2;
    input.maxLength=1000;
    input.required=true;
    input.value=s.input();
    input.setAttribute("aria-label","Customer's message");
    form.append(input);
  }
  if(s.phone) {
    const phone=el("a","Open the customer's phone","call");
    phone.href="/chat/"+encodeURIComponent(tour.link);
    phone.target="_blank";
    phone.rel="noopener noreferrer";
    phone.onclick=()=>{request("/api/ops/"+encodeURIComponent(tour.id)+"/call",{}).then(refresh).catch(()=>{});};
    form.append(phone);
  }
  form.append(problem,go);
  form.onsubmit=async e=>{
    e.preventDefault();
    if(tour.busy) return;
    tour.busy=go.disabled=true;
    problem.textContent="";
    if(s.run) go.textContent="Working…";
    try {
      if(s.run) await s.run(input?.value.trim());
      // The visitor may have closed the demo while it worked.
      if(tour.step===n) n+1<steps.length ? showStep(n+1) : closeTour();
    } catch(err) {
      problem.textContent=err.message==="unfinished" ? "The bot needs one more answer. Read its message and reply again." :
        err.message==="409" ? "The chat has moved on. Close this and start again." :
        "The carrier's test system did not answer. Please try again.";
      go.textContent=s.action;
    } finally { tour.busy=go.disabled=false; }
  };
  box.replaceChildren(form);
  box.hidden=false;
  spot(s.spot);
  (input || go).focus({preventScroll:true});
}
$("guided").onclick=()=>showStep(0);
