"use strict";

// The voice call. It speaks the bot's words and posts answers to the same chat.
const callLabels = {
  en:{ring:"is calling you",answer:"Answer",decline:"Decline",speak:"Tap to speak",stop:"Tap when done",hangup:"Hang up",busy:"One moment…",again:"Repeat",unheard:"We could not hear that. Try again or use a button."},
  hi:{ring:"आपको कॉल कर रहा है",answer:"उठाएँ",decline:"काटें",speak:"बोलने के लिए दबाएँ",stop:"बोलने के बाद दबाएँ",hangup:"कॉल काटें",busy:"एक पल…",again:"फिर सुनें",unheard:"सुनाई नहीं दिया। फिर बोलें या बटन दबाएँ।"},
  hinglish:{ring:"aapko call kar raha hai",answer:"Uthayein",decline:"Kaatein",speak:"Bolne ke liye dabayein",stop:"Bolne ke baad dabayein",hangup:"Call kaatein",busy:"Ek pal…",again:"Phir se sunein",unheard:"Sunai nahi diya. Phir bolein ya button dabayein."},
  ta:{ring:"உங்களை அழைக்கிறது",answer:"எடுக்கவும்",decline:"நிராகரி",speak:"பேச அழுத்தவும்",stop:"பேசியதும் அழுத்தவும்",hangup:"அழைப்பை முடி",busy:"ஒரு நிமிடம்…",again:"மீண்டும் கேட்க",unheard:"கேட்கவில்லை. மீண்டும் பேசவும் அல்லது பொத்தானை அழுத்தவும்."}
};
let audio, recorder, callKey, spokenKey;

function hush() {
  audio?.pause();
  audio=null;
  window.speechSynthesis?.cancel();
}
function say(call, done) {
  hush();
  let finished=false;
  const end=()=>{ if(!finished) {finished=true; done?.();} };
  const voice=()=>{
    // Without the hosted voice, use the one built into the browser.
    if(!window.speechSynthesis) return end();
    const words=new SpeechSynthesisUtterance(call.say);
    words.lang={en:"en-IN",ta:"ta-IN"}[call.lang] || "hi-IN";
    words.onend=words.onerror=end;
    speechSynthesis.speak(words);
    setTimeout(end,15000);
  };
  const player=audio=new Audio(endpoint()+"/speech?v="+encodeURIComponent(spokenKey));
  player.onended=end;
  player.onerror=()=>{ if(audio===player) voice(); };
  player.play().catch(()=>{});
}
async function setCall(answer) {
  hush();
  await post(endpoint()+"/call",{answer});
}
async function record(button, words) {
  if(recorder) return recorder.stop();
  hush();
  let stream;
  try { stream=await navigator.mediaDevices.getUserMedia({audio:true}); }
  catch { return showError(words.unheard); }
  const parts=[], atRevision=revision;
  recorder=new MediaRecorder(stream);
  recorder.ondataavailable=e=>parts.push(e.data);
  const limit=setTimeout(()=>recorder?.stop(),12000);
  recorder.onstop=async()=>{
    clearTimeout(limit);
    stream.getTracks().forEach(t=>t.stop());
    const type=(recorder.mimeType || "audio/webm").split(";")[0];
    recorder=null;
    button.textContent=words.busy;
    button.disabled=true;
    showError("");
    try {
      const res=await fetch(endpoint()+"/speech?revision="+atRevision,
        {method:"POST",headers:{"Content-Type":type},body:new Blob(parts,{type}),signal:AbortSignal.timeout(60000)});
      if(!res.ok) throw new Error(res.status);
    } catch { showError(words.unheard); }
    button.textContent=words.speak;
    button.disabled=false;
    refresh();
  };
  recorder.start();
  button.textContent=words.stop;
}
function renderCall(c) {
  const call=c.call, box=$("call");
  const key=JSON.stringify([call,c.revision,c.guide?.token]);
  if(callKey===key) return;
  callKey=key;
  if(!call) { hush(); box.hidden=true; return; }
  const words=callLabels[c.lang] || callLabels.en;
  const card=el("div",null,"phone");
  card.append(el("strong",c.brand+" · Dellivery"));
  if(call.state==="ringing") {
    card.append(el("p",words.ring),
      guideButton(words.answer,()=>setCall(true),"primary"),guideButton(words.decline,()=>setCall(false),"end"));
  } else {
    const line=el("p",call.say);
    line.setAttribute("role","status");
    card.append(line);
    if(!call.over) {
      if(call.listen && navigator.mediaDevices && window.MediaRecorder) {
        const mic=guideButton(words.speak,()=>record(mic,words),"primary");
        card.append(mic);
      }
      const options=[...(c.guide?.buttons || []),...(c.guide?.more || [])]
        .filter(o=>!["more","address"].includes(o.id));
      const pad=el("div",null,"keypad");
      pad.append(...options.map((o,i)=>guideButton(i+1+"  "+o.label,
        ()=>post(endpoint()+"/messages",{revision:c.revision,token:c.guide.token,choice:o.id}))));
      card.append(pad,guideButton(words.again,()=>say(call)));
    }
    card.append(guideButton(words.hangup,()=>setCall(false),"end"));
    const next=JSON.stringify([call.say,c.messages.length]);
    if(spokenKey!==next) {
      spokenKey=next;
      // After the last words, give the customer a moment and end the call.
      say(call,call.over ? ()=>setTimeout(()=>setCall(false),800) : null);
    }
  }
  const opening=box.hidden;
  box.replaceChildren(card);
  box.hidden=false;
  if(opening) card.querySelector("button")?.focus();
}
