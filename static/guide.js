"use strict";

// Buttons and review text come from the server. Only the surrounding UI lives here.
const chatLabels = {
  en: {
    title:"Delivery address", review:"Review address", close:"Close", dates:"Available dates",
    fields:{house:"House, flat or unit number", area:"Building, street or locality", landmark:"Landmark", city:"City", pincode:"PIN code"},
    invalid:"Check this field.", pin:"Enter a six-digit PIN code.",
    bot:"Delivery assistant", human:"Support agent", customer:"You", thread:"Conversation",
    write:"Write a message…", send:"Send message", live:"Live", offline:"Reconnecting",
    privacy:"Never share passwords, payment details or OTPs in chat.", stop:"Stop messages",
    stopped:"Messaging stopped.", closed:"This conversation is closed.",
    stale:"The conversation changed. Review the latest messages before retrying.",
    declined:"Check your details and try again.", failed:"Could not confirm the request. Check the conversation before retrying.",
    unavailable:"This chat link is unavailable.", retry:"Unable to refresh. Retrying…"
  },
  hi: {
    title:"डिलीवरी का पता", review:"पता जाँचें", close:"बंद करें", dates:"उपलब्ध तारीखें",
    fields:{house:"मकान या फ़्लैट नंबर", area:"इमारत, सड़क या इलाका", landmark:"पास की निशानी", city:"शहर", pincode:"पिन कोड"},
    invalid:"यह जानकारी जाँचें।", pin:"छह अंकों का पिन कोड लिखें।",
    bot:"डिलीवरी सहायक", human:"सहायता एजेंट", customer:"आप", thread:"बातचीत",
    write:"संदेश लिखें…", send:"संदेश भेजें", live:"ऑनलाइन", offline:"फिर से जुड़ रहे हैं",
    privacy:"चैट में पासवर्ड, भुगतान की जानकारी या OTP कभी न भेजें।", stop:"संदेश बंद करें",
    stopped:"संदेश बंद कर दिए गए हैं।", closed:"यह बातचीत समाप्त हो गई है।",
    stale:"बातचीत बदल गई है। फिर से कोशिश करने से पहले नए संदेश पढ़ें।",
    declined:"जानकारी जाँचें और फिर से कोशिश करें।", failed:"पुष्टि नहीं हो सकी। फिर से कोशिश करने से पहले बातचीत जाँचें।",
    unavailable:"यह चैट लिंक उपलब्ध नहीं है।", retry:"नए संदेश नहीं मिले। फिर से कोशिश कर रहे हैं…"
  },
  hinglish: {
    title:"Delivery ka address", review:"Address check karein", close:"Band karein", dates:"Available dates",
    fields:{house:"Flat ya ghar ka number", area:"Building, road ya area", landmark:"Paas ka landmark", city:"Shehar", pincode:"PIN code"},
    invalid:"Is detail ko check karein.", pin:"6 digit ka PIN code likhein.",
    bot:"Delivery assistant", human:"Support agent", customer:"Aap", thread:"Chat",
    write:"Message likhein…", send:"Message bhejein", live:"Live", offline:"Reconnect ho raha hai",
    privacy:"Chat mein password, payment details ya OTP kabhi share na karein.", stop:"Messages band karein",
    stopped:"Messages band ho gaye hain.", closed:"Yeh chat band ho gayi hai.",
    stale:"Chat badal gayi hai. Dobara try karne se pehle naye messages dekhein.",
    declined:"Details check karke dobara try karein.", failed:"Confirm nahi hua. Dobara try karne se pehle chat check karein.",
    unavailable:"Yeh chat link available nahi hai.", retry:"Refresh nahi hua. Dobara try kar rahe hain…"
  },
  ta: {
    title:"டெலிவரி முகவரி", review:"முகவரியைச் சரிபார்க்கவும்", close:"மூடு", dates:"கிடைக்கும் தேதிகள்",
    fields:{house:"வீடு அல்லது குடியிருப்பு எண்", area:"கட்டிடம், தெரு அல்லது பகுதி", landmark:"அருகிலுள்ள அடையாளம்", city:"நகரம்", pincode:"அஞ்சல் குறியீடு"},
    invalid:"இந்த விவரத்தைச் சரிபார்க்கவும்.", pin:"ஆறு இலக்க அஞ்சல் குறியீட்டை உள்ளிடவும்.",
    bot:"டெலிவரி உதவியாளர்", human:"சேவைப் பிரதிநிதி", customer:"நீங்கள்", thread:"உரையாடல்",
    write:"செய்தி எழுதவும்…", send:"செய்தி அனுப்பவும்", live:"இணைப்பில்", offline:"மீண்டும் இணைகிறது",
    privacy:"கடவுச்சொல், கட்டண விவரம் அல்லது OTP-ஐ இங்கே பகிர வேண்டாம்.", stop:"செய்திகளை நிறுத்தவும்",
    stopped:"செய்திகள் நிறுத்தப்பட்டன.", closed:"இந்த உரையாடல் முடிந்தது.",
    stale:"உரையாடல் மாறிவிட்டது. மீண்டும் முயலும் முன் புதிய செய்திகளைப் பார்க்கவும்.",
    declined:"விவரங்களைச் சரிபார்த்து மீண்டும் முயலவும்.", failed:"உறுதிப்படுத்த முடியவில்லை. மீண்டும் முயலும் முன் உரையாடலைப் பார்க்கவும்.",
    unavailable:"இந்த உரையாடல் இணைப்பு கிடைக்கவில்லை.", retry:"புதுப்பிக்க முடியவில்லை. மீண்டும் முயல்கிறோம்…"
  }
};
let copy=chatLabels.en;
function localizeChat(lang) {
  copy=chatLabels[lang] || chatLabels.en;
  document.documentElement.lang=lang==="hinglish" ? "hi-Latn" : lang || "en";
  $("text").placeholder=copy.write;
  $("text").setAttribute("aria-label",copy.write);
  $("send").setAttribute("aria-label",copy.send);
  $("thread").setAttribute("aria-label",copy.thread);
  $("stop").textContent=copy.stop;
  $("privacy").textContent=copy.privacy;
}

function guideButton(label, action, cls) {
  const button=el("button",label,cls);
  button.type="button";
  button.onclick=action;
  return button;
}

function invalidAddress(field) {
  const input=$("address")?.elements.namedItem(field);
  if(!input) return showError(copy.declined);
  input.setAttribute("aria-invalid","true");
  input.setAttribute("aria-describedby","error");
  showError(field==="pincode" ? copy.pin : copy.invalid);
  input.focus();
}

function addressForm(values, submit) {
  const form=el("form");
  form.id="address";
  form.autocomplete="off";
  for(const [name, text] of Object.entries(copy.fields)) {
    const label=el("label",text);
    const input=el("input");
    input.name=name;
    input.value=values[name] || "";
    if(name==="pincode") input.inputMode="numeric";
    input.oninput=()=>{
      if(input.hasAttribute("aria-invalid")) {
        input.removeAttribute("aria-invalid");
        input.removeAttribute("aria-describedby");
        showError("");
      }
    };
    label.append(input);
    form.append(label);
  }
  const review=el("button",copy.review,"primary");
  review.type="submit";
  form.append(review);
  form.onsubmit=event=>{
    event.preventDefault();
    const address=Object.fromEntries(new FormData(form));
    if(address.pincode && !/^\p{Nd}{6}$/u.test(address.pincode.trim())) return invalidAddress("pincode");
    submit({address});
  };
  return form;
}

function renderGuide(item, guide, atRevision) {
  // Capture both values together. Polls must never rebind an open form to a new draft.
  const submit=data=>post(endpoint()+"/messages",{revision:atRevision,token:guide.token,...data});
  const replies=el("div",null,"replies");
  const choice=option=>{
    const button=guideButton(option.label,()=>submit({choice:option.id}),option.id==="confirm" ? "primary" : "");
    button.dataset.choice=option.id;
    return button;
  };
  for(const option of guide.buttons) {
    const button=choice(option);
    replies.append(button);
    if(option.id!=="address" && option.id!=="more") continue;
    const address=option.id==="address";
    const panel=el("section",null,"panel");
    const title=el("h2",address ? copy.title : copy.dates);
    const close=guideButton("×",toggle);
    close.setAttribute("aria-label",copy.close);
    title.append(close);
    panel.append(title);
    if(address) panel.append(addressForm(guide.address,submit));
    else {
      const list=el("div",null,"choices");
      list.append(...guide.more.map(choice));
      panel.append(list);
    }
    button.setAttribute("aria-expanded","false");
    button.onclick=toggle;
    function toggle() {
      const opening=!panel.isConnected;
      button.setAttribute("aria-expanded",String(opening));
      replies.hidden=address && opening;
      if(opening) {
        item.append(panel);
        close.focus({preventScroll:true});
        panel.scrollIntoView({block:"nearest"});
      } else {
        panel.remove();
        button.focus();
        showError("");
      }
    }
  }
  if(replies.childElementCount) item.append(replies);
}

function reviewCard(review) {
  const card=el("div",null,"review");
  card.append(el("h2",review.title),...review.lines.map(line=>el("div",line)));
  return card;
}
