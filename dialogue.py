"""Local delivery dialogue. The caller dispatches commands and withholds success until verified.

state contains private address data and must have the same protections as messages.
All dates use the caller's aware IST clock. No implicit calls except serviceable(pin).
"""

from datetime import date, timedelta
import os
import re
import unicodedata

from language import LANG, WEEK, render
import policy
import phrases
import address_fields

SLOTS = {
    "morning": r"\b(?:morning|morn|mrng|subah|subha|savere)\b|सुबह|सवेरे|காலை",
    "afternoon": r"\b(?:afternoon|noon|dopahar|dopaher|dophar|dopahr)\b|दोपहर|மதிய",
    "evening": r"\b(?:evening|eve|shaam|sham)\b|शाम|மாலை|சாயங்கால",
}
# Provisional end hours (exclusive) pending carrier cutoffs.
ENDS = {
    slot: int(os.getenv(slot.upper() + "_END_HOUR", h))
    for slot, h in zip(SLOTS, (12, 17, 21))
}
SELECT = {
    "en": "en",
    "english": "en",
    "hi": "hi",
    "hindi": "hi",
    "हिंदी": "hi",
    "हिन्दी": "hi",
    "hinglish": "hinglish",
    "ta": "ta",
    "tamil": "ta",
    "தமிழ்": "ta",
}
YES = re.compile(
    r"(?:yes|yep|yeah|yup|sure|ok(?:ay)?|confirm(?:ed)?|correct|please do|go ahead|"
    r"ha+n?|ji|sahi hai|th(?:e+|i)k hai|karo|kar do|हां|हाँ|जी|सही है|ठीक है|कर दो|"
    r"ஆம்|ஆமாம்|சரி|👍)(?: (?:please|correct|confirm|go ahead|do it|please do|"
    r"ji|sahi hai|kar do|सही है|कर दो|जी|சரி|👍))?"
)
DENY = re.compile(
    r"no(?:pe)?|nah+i+n?|na|नहीं|नही|இல்லை|வேண்டாம்|don't|no thanks|no thank you"
)
PRICE = (
    r"\b(?:on the house|for (?:free|nothing)|at no (?:charge|cost)|complimentary)\b|"
    r"\b(?:cut|reduce|lower|halve|drop|slash|waive)\b.{0,25}\b(?:total|amount|bill|price|cost|charges?|fees?)\b|"
    r"(?:डिलीवरी|शुल्क).{0,18}माफ|"
    r"\b(?:return|repay|send back|give back|credit)(?:ing|ed)? (?:you |your |the |full |paid )*(?:money|payment|amount|cash|funds)\b|"
    r"\b(?:not|never|won't|wouldn't|won’t) (?:be |have to )?(?:charged?|pay)(?: you| anything| extra)? for (?:the )?(?:delivery|shipping)\b|"
    r"\b(?:no|zero) (?:extra )?(?:delivery|shipping) (?:charges?|fees?|costs?)\b|"
    r"(?:delivery|shipping).{0,24}(?:charge|fees?) (?:nahi|nhi|nahin)|"
    r"\breimburse(?:d|ment)?\b|\bhalf[ -]price\b|\b(?:shipping|delivery)(?: fee| charges?)? (?:will be |is |at )?(?:free|no cost|on us)\b|"
    r"(?:%|per[ -]?cent) *(?:cheaper|less|reduction|savings?|rebate)|\b\d+ (?:rs|rupees) back\b|"
    r"refund|discount|coupon|free (?:delivery|shipping)|money back|waive|cashback|"
    r"(?:%|(?<![a-z])per[ -]?cent|प्रतिशत|சதவீதம்)[ -]*(?:off\b|kam\b|कम|குறைவு)|"
    r"(?:₹|\brs\.?|\binr) *\d+(?:\.\d+)?[ -]*off\b|\b\d+ (?:rupees|rs) off\b|"
    r"muft|paise (?:wapas|vapas)|chhoot(?! ?ga[iy])|छूट(?! गया| गई)|मुफ्त|मुफ़्त|मुफ़्त|रिफ़?ंड|पैसे वापस|"
    r"தள்ளுபடி|இலவச|பணத்தைத்? திரு|ரீஃபண்ட்"
)
SECRET = r"\botp\b|one.time (?:code|password)|cvv|password|upi pin|card number|ओटीपी|पासवर्ड|கடவுச்சொல்"
CONTACT_TYPES = r"(?:messages?|msgs?|updates?|notifications?|alerts?|reminders?|calls?|texts?|sms|emails?)"
CONTACT = rf"(?:\b{CONTACT_TYPES}\b|\b(?:whatsapp|messaging|mailing)\b|मैसेज|मेसेज|संदेश|एसएमएस|कॉल|செய்தி|மெசேஜ்)"
CONTACT_OBJECT = (
    r"(?:(?:sending|me|my|the|this|those|these|your|all|any|more|further|future|delivery|order|marketing) )*"
    + CONTACT
    + r"(?! requests?\b)"
)
KEEP_CONTACT = re.compile(
    rf"(?:please )?(?:keep|continue) {CONTACT_OBJECT}(?: please)?"
)
NEGATED = re.compile(r"\b(?:don'?t|not|never) (?:ever |please |want to )*$")
CONTACT_VERB = (
    r"(?:reach(?:ing)? out|get in touch|(?:contact|call|text|ping|email)(?:s|ing)?|"
    r"messages?|messaging|sms|msgs?|whatsapp)\b"
)
WITHDRAW = re.compile(
    rf"\brefrain from (?:{CONTACT_VERB}|{CONTACT_OBJECT})|"
    r"\b(?:remove|delete|erase|purge) my (?:phone |mobile )?number from (?:your |the )?(?:records?|database|system|contacts?|files?)\b|"
    rf"\bquit (?:ever )?{CONTACT_VERB}|"
    rf"\b(?:quit|cease|discontinue|cancel|end) {CONTACT_OBJECT}|"
    r"\bs[\s.-]*t[\s.-]*o[\s.-]*p\b|\bunsubscribe\b|\bopt[ -]?(?:me )?out\b|"
    r"\bremove me(?: please)?[!. ]*$|"
    r"\b(?:remove|delete) my (?:phone )?number(?: please)?[!. ]*$|"
    r"\b(?:remove|delete|take) (?:me|my (?:phone )?number) (?:from|off) "
    rf"(?:(?:your|the|this) )?(?:(?:{CONTACT}|contact|marketing) )*list\b"
)

# Only complete, affirmative shipment commands can propose a return.
# A verb found inside a longer instruction is never sufficient.
PARCEL = r"(?:(?:my|the|this) )?(?:parcel|package|shipment|order|delivery)"
RETURN_COMMAND = re.compile(
    rf"(?:please |kindly |i want to )?(?:(?:cancel|return|refuse|stop) {PARCEL}|"
    rf"(?:i )?(?:refuse|refuse to accept|will not accept|won't accept|no longer want) {PARCEL}|"
    rf"(?:send (?:{PARCEL}|it) back|return (?:{PARCEL}|it)) to (?:the )?(?:sender|seller)|"
    rf"{phrases.SEND_BACK}|"
    rf"(?:i )?(?:do not|don't|no longer) (?:want|need) {PARCEL}(?: anymore)?|"
    r"(?:mujhe )?(?:yeh? |mera )?(?:order|parcel|delivery) (?:cancel (?:karna hai|karana hai|kardo)|(?:nahi|nhi|nahin) chahiye)|"
    r"(?:मुझे )?(?:ये |यह |मेरा |इस )?(?:ऑर्डर|पार्सल|सामान)(?: को)? (?:नहीं चाहिए|रद्द करना है|वापस भेज (?:दो|दें|दीजिए))|"
    r"(?:இந்த )?(?:பார்சல்|ஆர்டர்|பொருள்|சாமான்) (?:எனக்கு )?(?:வேண்டாம்|வேணாம்|தேவையில்லை)|"
    r"(?:இந்த )?(?:ஆர்டரை|பார்சலை) (?:ரத்து|கேன்சல்) (?:செய்யுங்கள்|செய்யவும்|பண்ணுங்க)|"
    r"sender ko return (?:kar do|karo)|"
    r"वापस (?:दुकान|विक्रेता) (?:पे|को|पर) (?:भेज|भिजवा) (?:दें|दीजिए)|"
    r"(?:கடைக்கே |அனுப்பியவருக்கு )திருப்பி அனுப்(?:புங்கள்|புங்க|பிடுங்க|பவும்)|"
    rf"send (?:{PARCEL}|it) back|return it|(?:i )?(?:do not|don't) want {PARCEL}|"
    r"(?:mera |ye )?(?:order|parcel) cancel (?:karo|kar do)|"
    r"(?:(?:nahi chahiye ab|parcel|order) )?(?:wapas|vapas) (?:le jao|bhejo)|"
    r"(?:मेरा |यह )?(?:ऑर्डर|पार्सल) रद्द (?:करो|करें|कीजिए)|"
    r"(?:अब नहीं चाहिए )?वापस (?:ले जाइए|भेज दीजिए)|"
    r"(?:ஆர்டரை|பார்சலை) ரத்து (?:செய்யுங்கள்|செய்யவும்)|"
    r"(?:இனி வேண்டாம் )?திருப்பி அனுப்புங்கள்)(?: please)?"
)
CANCELLATION = re.compile(
    r"\b(?:cancel|undo|return|rto|wapas|vapas)\b|रद्द|वापस|ரத்து|திருப்பி"
)

# Only an explicit order-denial clause can supply the missing object of "cancel it".
EXPLICIT_DENIAL = (
    r"(?:i )?(?:never|didn'?t|did not) (?:order(?:ed)?(?: this order| this| it)?|place(?:d)? (?:this|an|the) order)|"
    r"(?:maine )?(?:ye )?order (?:hi )?(?:nahi|nhi) kiya|"
    r"(?:मैंने )?(?:यह )?ऑर्डर (?:ही )?नहीं किया|(?:நான் )?(?:இதை )?ஆர்டர் செய்யவில்லை"
)
DENIAL_PREFIX = re.compile(
    rf"^(?:{EXPLICIT_DENIAL}|i (?:don't|do not) want it(?: anymore)?|"
    rf"i (?:don't|do not|no longer) want {PARCEL}(?: anymore)?|"
    r"(?:parcel|order) (?:nahi|nhi|nahin) chahiye(?: ab)?|"
    r"(?:अब )?(?:इसकी (?:ज़रूरत|जरूरत) नहीं रही|पार्सल नहीं चाहिए)|"
    r"(?:இந்த )?(?:பொருள்|பார்சல்|ஆர்டர்) (?:இனி )?(?:எனக்கு )?வேண்டாம்) "
)
SHORT_CANCEL = re.compile(
    r"(?:please )?(?:cancel|return) (?:it|karo|kar do)|रद्द (?:कीजिए|करें|करो)|ரத்து (?:செய்யுங்கள்|செய்யவும்)"
)


def explicit_return(s):
    # Ignore only a complete request to continue contact. Conditions and
    # other qualifications must still fail the full shipment command match.
    clauses = re.split(r" (?:but|and) ", s)
    if len(clauses) == 2:
        first, second = clauses
        if KEEP_CONTACT.fullmatch(first):
            s = second
        elif KEEP_CONTACT.fullmatch(second):
            s = first
    # Without an active proposal even an affirmative command can only
    # start a new request. It cannot skip the dedicated return question.
    s = re.sub(rf"^(?:{phrases.AFFIRM}) (?:please )?", "", s, count=1)
    command, has_object = DENIAL_PREFIX.subn("", s, count=1)
    return bool(
        RETURN_COMMAND.fullmatch(s)
        or RETURN_COMMAND.fullmatch(command)
        or (has_object and SHORT_CANCEL.fullmatch(command))
    )


ORDER_DENIAL = (
    r"\b(?:never|didn'?t|did not) (?:order(?:ed)?|place(?:d)? (?:this|an|the) order)\b|"
    r"\border (?:hi )?(?:nahi|nhi) kiya\b|ऑर्डर (?:ही )?नहीं किया|ஆர்டர் செய்யவில்லை"
)
PAY = r"\b(?:online|upi|prepaid|pre-paid|pay(?:ment)? link|pay now|link (?:pe paise|bhej))\b|ऑनलाइन|प्रीपेड|आन்லை|ஆன்லை|முன்பண|யுபிஐ|பேமெண்ட் லிங்க்|पेमेंट लिंक|भुगतान लिंक|இணைப்பு அனுப்"
CASH = r"\b(?:cash|cod|change (?:milega|available)|no change|notes?|rupees|paise|khulle|chhutte)\b|₹|रुपये|नकद|छुट्टे|खुले|नोट|पैसे|சில்லறை|பணம்|ரூபா|ரொக்கம்|ஜிபே"
ADDRESS = (
    r"\b(?:address|landmark|pin(?:\s*code)?|flat|house|plot|pata|ghar ka number)\b|"
    r"पता|पिन|मकान|फ्लैट|முகவரி|பின்கோடு|வீட்டு எண்|அஞ்சல்|(?<!\d)\d{5,6}(?!\d)"
)


def clean(text):
    text = unicodedata.normalize("NFKC", text).replace("’", "'")
    text = "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c
        for c in text
        if unicodedata.category(c) != "Cf"
    )
    return " ".join(text.split())


def is_stop(text):
    s = clean(text).lower()
    # Negation follows the withdrawal verb in these languages.
    s = re.sub(
        r"बंद (?:मत|न) (?:कर|कीज)\S*|band mat (?:kar|kij)\w*|(?:நிறுத்த|நிற்க|நீக்க) வேண்டா\S*",
        "",
        s,
    )
    # Match the object of each command locally. Negating a withdrawal
    # ("don't stop") differs from negating contact ("don't text me").
    s = re.sub(
        rf"\bstop (?:(?:the|my|this) )?(?:delivery|order)\b(?! {CONTACT})", "", s
    )
    s = re.sub(r"\bstop (?:wasting (?:my )?time|by|at)\b", "", s)
    s = re.sub(r"\b(?:bus|metro) stop\b", "", s)
    if any(not NEGATED.search(s, 0, m.start()) for m in WITHDRAW.finditer(s)):
        return True
    return bool(
        re.search(
            r"\bno (?:more|further) contact\b|"
            rf"\b(?:not interested in|tired of|don'?t want to keep) (?:receiving|getting) {CONTACT_OBJECT}|"
            rf"\b(?:don'?t|do not|never|no more) (?:ever )?{CONTACT_VERB}|"
            r"\b(?:don'?t|do not|no longer|never) (?:wish|want) to be (?:contacted|called|messaged|texted)\b|"
            rf"\b(?:no (?:more|further)|(?:don'?t|do not|never|no longer) (?:send|(?:want|wish)(?: to receive)?)) {CONTACT_OBJECT}|"
            rf"{CONTACT}(?: back| ab| aur| mujhe| bilkul)* (?:வேண்டாம்|(?:nahin?|nhi|nai|नहीं|नही) (?:chahiye|chaiye|chahie|chahiyein|चाहिए))|"
            r"(?:लिस्ट|सूची) से हटा|பட்டியலிலிருந்து நீக்க|"
            r"\b(?:msgs?|messages?|sms|calls?|phone|sampark|contact|texts?)\b.{0,16}(?:band (?:kar|kij)|mat (?:kar|bhej))|"
            r"(?:मैसेज|मेसेज|संदेश|संपर्क|कॉल|फ़?ोन).{0,18}(?:मत|बंद कर|न करें|न भेज)|"
            # Contact permission and coordinated negatives (call or message).
            r"(?:தொடர்பு|போன்|தொலைபேசி|செய்தி|மெசேஜ்|குறுஞ்செய்தி|அழைப்பு|கால்|வாட்ஸ்அப்)\S*"
            r"(?: (?:கொள்ள|செய்ய|பண்ண|அனுப்ப|பேச|அழைக்க)(?:வும்|வோ|வே|வும் இனி)?| எனக்கு){0,3}"
            r" (?:அனுமதி இல்லை|சம்மதம் இல்லை|வேண்டாம்|கூடாது|செய்யாத|அனுப்பாத|பண்ணாத|கொள்ளாத)|"
            r"(?:செய்தி|மெசேஜ்|தொடர்பு|அழை)\S*(?: (?:இனி|செய்ய|கொள்ள|அனுப்ப|எனக்கு))* (?:வேண்டாம்|நிறுத்|அனுப்பாத|கொள்ளாத)|"
            r"நிறுத்துங்கள்|அனுப்புவதை நிறுத்|^बंद करो[.!। ]*$",
            s,
        )
    )


def prohibited(text):
    return bool(re.search(PRICE + "|" + SECRET, clean(text).lower()))


def preference(event):
    token = (event.get("customer", {}).get("preferred_language") or "").lower()
    return SELECT.get(token)


def detect(s, previous):
    if s in SELECT and s != "hi":
        return SELECT[s]
    if re.search("[\u0b80-\u0bff]", s):
        return "ta"
    if re.search("[\u0900-\u0963]", s):
        return "hi"
    if re.search(
        r"\b(?:ha+n|hai|kal|aaj|parso+n?|subah|shaam|dopahar|nahi|karo|"
        r"chahiye|bhej|kya|kyun|kaun|batao|tum|lunga|theek|nhi|galat|mujhe|mera|"
        r"karna|kardo|bhejna|ghar|abhi|bhai|paise|sham|subha|chalega|hoga|yaar|bhi|karo)\b",
        s,
    ):
        return "hinglish"
    if re.search(
        r"\b(?:tomorrow|today|please|want|instead|pay|never|wrong|i|what|can|you|give)\b",
        s,
    ):
        return "en"
    return previous or "en"


ACTIONS = {"reattempt", "prepaid", "rto", "address_update"}
QUESTION_ACTIONS = {
    "CUSTOMER_NOT_REACHABLE": {"reattempt"},
    "FUTURE_DELIVERY_REQUESTED": {"reattempt"},
    "CUSTOMER_REFUSED": {"rto"},
    "ADDRESS_ISSUE": {"address_update"},
    "COD_NOT_READY": {"prepaid", "reattempt"},
    "redirect": {"prepaid", "reattempt", "address_update"},
}


def question_key(event, reason):
    profile = policy.PROFILES.get(event.get("brand"), {})
    actions = profile.get("actions")
    if (
        reason in ("COD_NOT_READY", "redirect")
        and event.get("payment_mode", "COD").lower() != "cod"
    ):
        reason = "FUTURE_DELIVERY_REQUESTED"
    if reason not in QUESTION_ACTIONS:
        reason = "redirect"
    if actions is None or QUESTION_ACTIONS[reason].issubset(actions):
        return reason
    if reason in ("COD_NOT_READY", "redirect") and "reattempt" in actions:
        return "FUTURE_DELIVERY_REQUESTED"
    return "handoff"


def question(event, lang, reason=None):
    return render(lang, question_key(event, reason or event.get("reason_code")))


def opening(event):
    languages = policy.PROFILES.get(event.get("brand"), {}).get("languages", LANG)
    preferred = preference(event)
    lang = preferred if preferred in languages else languages[0]
    greeting = render(lang, "hello", brand=event.get("brand") or "online")
    names = {"en": "English", "hi": "हिन्दी", "hinglish": "Hinglish", "ta": "தமிழ்"}
    selector = (
        ""
        if preferred in languages
        else "\n" + " · ".join(names[k] for k in names if k in languages)
    )
    return greeting + " " + question(event, lang) + selector


def notice(event, state, kind):
    return render(state.get("lang") or preference(event) or "en", kind)


def proposal_text(lang, action, payload, confirmed=False):
    fields = dict(payload)
    if action == "reattempt":
        day = date.fromisoformat(payload["date"])
        fields["day"] = WEEK[LANG.index(lang)].split()[day.weekday()]
        fields["slot"] = render(lang, payload["slot"])
    return render(lang, ("" if confirmed else "confirm_") + action, **fields)


def propose(state, action, **payload):
    state["proposal"] = {"action": action, "payload": payload}
    display = payload
    if action == "address_update":
        # The carrier field holds the proper name. Keep directions visible
        # in the confirmed conversation without adding a TMS property.
        locator = state["address"].get("locator")
        if locator:
            display = {**payload, "landmark": locator}
    return proposal_text(state["lang"], action, display), "", {}


DAYS = (
    r"\b(?:today|aaj)\b|आज|இன்று|இன்றைக்கு|இன்னைக்கு",
    r"\b(?:tomorrow|tmrw|tmr|tmw|tomoro+w?|kal)\b|कल|நாளைக்கு|நாளை",
    r"\b(?:day after tomorrow|parso+n?)\b|परसों?|நாளை ?மறுநாள்",
)
ALIASES = (
    "mon monday somvar somvaar सोमवार திங்கள்",
    "tue tuesday mangalvar mangalvaar मंगलवार செவ்வாய்",
    "wed wednesday budhvar budhvaar बुधवार புதன் புதன்கிழமை",
    "thu thursday guruvar guruvaar गुरुवार வृहस्पतिवार வியாழன் வியாழக்கிழமை",
    "fri friday shukravar shukravaar शुक्रवार வெள்ளி",
    "sat saturday shanivar shanivaar शनिवार சனி",
    "sun sunday ravivar ravivaar रविवार ஞாயிறு ஞாயிற்றுக்கிழமை",
)
INVALID = "invalid"


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH = "jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
CALENDAR = re.compile(
    rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)? ({MONTH})|({MONTH}) (\d{{1,2}})(?:st|nd|rd|th)?)(?: (\d{{4}}))?\b"
)


WEEKDAYS = [
    re.compile(r"(?<!\w)(?:" + "|".join(words.split()) + r")(?:கிழமை)?(?!\w)")
    for words in ALIASES
]
DAY_NUMBER = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th|\s*तारीख|ஆம் தேதி)(?!\w)")
ISO = r"(?<!\d)\d{4}-\d\d-\d\d(?!\d)"
DMY = r"(?<![\d/-])(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?!\d)"


def dates(s, today, *, ordinals=True):
    found = set()

    def add_calendar(day, month, year):
        try:
            y = int(year) if year else today.year + (today.month == 12 and month == 1)
            found.add(date(y, month, int(day)).isoformat())
        except ValueError:
            found.add(INVALID)

    for d, m, m2, d2, y in CALENDAR.findall(s):
        add_calendar(d or d2, MONTHS.index((m or m2)[:3]) + 1, y)
    for d, m, y in re.findall(DMY, s):
        add_calendar(d, int(m), y)
    if re.search(r"yesterday|next (?:week|month)|पिछले|நேற்று|अगले हफ्ते", s):
        return {INVALID}
    for number in DAY_NUMBER.findall(CALENDAR.sub(" ", s)) if ordinals else ():
        options = (today + timedelta(days=i) for i in range(4))
        found.add(
            next((d.isoformat() for d in options if d.day == int(number)), INVALID)
        )
    for iso in re.findall(ISO, s):
        try:
            found.add(date.fromisoformat(iso).isoformat())
        except ValueError:
            found.add(INVALID)
    for n in re.findall(r"\bin (\d+) days?\b", s):
        found.add(
            (today + timedelta(days=int(n))).isoformat() if len(n) == 1 else INVALID
        )
    for i in (2, 1, 0):
        s, matches = re.subn(DAYS[i], " ", s)
        if matches:
            found.add((today + timedelta(days=i)).isoformat())
    for i, weekday in enumerate(WEEKDAYS):
        if weekday.search(s):
            found.add((today + timedelta(days=(i - today.weekday()) % 7)).isoformat())
    return found


def authorizes(s, proposal, today):
    """Consume only restated values that agree with the pending payload.

    All remaining words must independently express assent for this action.
    Any different value falls through to the ordinary edit/validation path.
    """
    action, fields = proposal["action"], proposal["payload"]
    if phrases.approval(s, action):
        return True
    if action == "address_update":
        # A reference to a unit must include its exact label and number.
        # A bare number or an additional instruction cannot authorize an edit.
        unit = address_fields.HOUSE.match(clean(fields["line1"]).lower())
        if unit and re.search(r"[^\d\s-]", unit[0]):
            ref = re.escape(unit[0])
            if re.fullmatch(
                rf"(?:{phrases.AFFIRM}) (?:please )?(?:(?:use|save|deliver to|send it to) {ref}|"
                rf"{ref} (?:pe|par) (?:bhejo|bhej do)|{ref} पर भेजें|{ref}க்கு அனுப்புங்க)(?: please)?",
                s,
            ):
                return True
        # A full read-back must match every field.
        parts = [fields[k] for k in ("line1", "landmark", "pincode")]
        echo = " ".join(re.sub(r"[,!।.]+", " ", clean(" ".join(parts)).lower()).split())
        prefix, sep, extra = s.rpartition(" " + echo)
        return bool(sep and not extra and phrases.approval(prefix, action))
    if action != "reattempt" or TIME.search(s):
        return False
    days = dates(s, today)
    slots = {k for k, p in SLOTS.items() if re.search(p, s)}
    if (not days and not slots) or days - {fields["date"]} or slots - {fields["slot"]}:
        return False
    for pattern in (
        CALENDAR,
        ISO,
        DMY,
        DAY_NUMBER,
        *reversed(DAYS),
        *WEEKDAYS,
        *SLOTS.values(),
    ):
        s = re.sub(pattern, " ", s)
    s = re.sub(
        r"\b(?:for|with|on|in|the|ko|hi)\b|(?:^|\s)(?:को|ही|की|का समय|डिलीवरी)(?=\s|$)",
        " ",
        s,
    )
    return phrases.approval(" ".join(s.split()), action)


def available(now):
    days = {}
    for offset in range(4):
        day = now.date() + timedelta(days=offset)
        slots = [k for k, end in ENDS.items() if offset or now.hour < end]
        if day.weekday() != 6 and slots:
            days[day.isoformat()] = slots
    return days


def current(state, now):
    return bool(state.get("proposal")) and now.timestamp() < state.get("expires", 0)


def schedule(state, now, when, slots):
    lang = state["lang"]
    today = now.date()
    end = today + timedelta(days=3)
    draft = state.setdefault("booking", {})
    if len(when) > 1 or INVALID in when:
        draft.pop("date", None)
    elif when:
        draft["date"] = next(iter(when))
    if len(slots) > 1:
        draft.pop("slot", None)
    elif slots:
        draft["slot"] = next(iter(slots))
    options = available(now)
    if draft.get("date") not in options:
        draft.pop("date", None)
        return render(lang, "day", end=end.isoformat()), "", {}
    if "slot" not in draft:
        return render(lang, "slot"), "", {}
    if draft["slot"] not in options[draft["date"]]:
        draft.pop("slot")
        return render(lang, "late"), "", {}
    return propose(
        state,
        "reattempt",
        date=draft["date"],
        slot=draft["slot"],
        note="Customer confirmed in chat",
    )


def address(event, state, raw, serviceable):
    lang = state["lang"]
    draft = state.setdefault(
        "address", {"city": event.get("address", {}).get("city", "")}
    )
    address_fields.split(draft)
    if raw:
        address_fields.collect(draft, raw)
    address_fields.check_names(draft)
    missing = [
        k
        for k in ("house", "area", "landmark", "city", "pincode")
        if not draft.get(k) and (k != "area" or not draft.get("building") or k in draft)
    ]
    if missing:
        draft["asking"] = missing[0]
        return (
            render(lang, "need", fields=render(lang, missing[0])),
            "",
            {},
        )
    draft.pop("asking", None)
    if not serviceable(draft["pincode"]):
        draft.pop("pincode")
        draft["asking"] = "pincode"
        return render(lang, "unserved"), "", {}
    return propose(state, "address_update", **address_fields.payload(draft))


def reset(state):
    for key in (
        "proposal",
        "booking",
        "address",
        "misses",
        "explicit_return",
        "topic",
        "expires",
        "editing",
        "denied_order",
    ):
        state.pop(key, None)


def confirm(event, state, prior, now, serviceable):
    action, fields = prior["action"], prior["payload"]
    if action == "reattempt":
        verdict = schedule(state, now, {fields["date"]}, {fields["slot"]})
        if prior != state.get("proposal"):
            return verdict
    if action == "address_update" and "line1" not in state.get("address", {}):
        address_fields.check_names(state.get("address", {}))
    if (
        action == "address_update"
        and address_fields.payload(state.get("address", {})) != fields
    ):
        reset(state)
        return render(state["lang"], "ADDRESS_ISSUE"), "", {}
    if action == "address_update" and not serviceable(fields["pincode"]):
        state["address"].pop("pincode", None)
        state["address"]["asking"] = "pincode"
        return render(state["lang"], "unserved"), "", {}
    if action == "prepaid" and event.get("payment_mode", "").lower() != "cod":
        reset(state)
        return render(state["lang"], "handoff"), "handoff", {}
    reset(state)
    return proposal_text(state["lang"], action, fields, confirmed=True), action, fields


CONDITIONAL = re.compile(
    r"\b(?:if|unless|provided|assuming|agar|yadi)\b|अगर|यदि|शर्त|என்றால்|இருந்தால்"
)
NEGATIVE = re.compile(
    r"\b(?:not|never|no|nobody|no one|can'?t|cannot|won'?t|don'?t|didn'?t|unable|unavailable|mat|nahi|nhi|nahin)\b|"
    r"नहीं|मत |முடியாது|வேண்டாம்|வேண்டியதில்லை"
)


def negative_request(s, raw, pay, booking):
    # Scope a reason for the failure separately from a new request.
    clauses = re.split(r"[,;.!।]|\b(?:but|lekin)\b", raw.lower())
    last = next((c.strip() for c in reversed(clauses) if c.strip()), "")
    if pay and re.search(PAY, last) and re.search(r"cash|cod|paise|नकद|पैसे|பணம்", s):
        # An explicit rejection of cash need not negate the replacement method.
        s = re.sub(r"\b(?:cash|cod) (?:se |mein )?(?:nahi|nhi|nahin)\b", "", last)
    elif (
        booking
        and re.search(r"\b(?:ghar|home|office|available)\b|घर|வீட்டில்", s)
        and any(re.search(d, last) for d in DAYS)
    ):
        s = last
    if not pay and not booking:
        s = re.sub(
            r"\b(?:house|flat|door|plot|unit|room) no\b|\bno\s*(?=[:#-]?\s*\d)", "", s
        )
    return NEGATIVE.search(s)


TIME = re.compile(
    r"\b(?:\d{1,2}:\d{2}|\d{1,2}\s*(?:am|pm|o'clock)|(?:at|before|after|by) \d{1,2}|"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve) (?:thirty|o'clock)|"
    r"\d{1,2} baje|later|earlier|different time|another slot|night|raat)\b|\d+\s*(?:बजे|மணி)|रात|இரவு"
)


def replacement(s):
    # A rejected date can only be replaced by a new date, and likewise
    # for slots. "Not tomorrow, evening" must not reuse tomorrow.
    for patterns in (SLOTS.values(), DAYS):
        choices = "|".join(patterns)
        revised = re.sub(
            rf"^(?:ek min )?(?:(?:not|no) (?:{choices})|(?:{choices}) (?:nahi|nhi|का नहीं|नहीं|வேண்டாம்|ka mat karna)) (?:but |instead )?",
            "",
            s,
        )
        if revised != s and re.search(choices, revised):
            return revised
    return s


ACK = re.compile(
    r"(?:ok(?:ay)?|ji|जी|ठीक है|th(?:e+|i)k hai|சரி|சரிங்க|noted|got it|understood|i see|thanks|👍)(?: please| thanks)?"
)
PAUSE = re.compile(
    r"\b(?:hold on|let me check|wait|pause|ruk jao|ruko)\b|एक मिनट|रुकिए|பொறுங்கள்|ஒரு நிமிடம்"
)
# A customer can supply a slot now and defer the date. Only a pending
# review needs to be retired on those softer deferrals.
DEFER = re.compile(
    PAUSE.pattern + r"|\b(?:need time|check first|baad mein)\b|बाद में|पूछ लूँ|பிறகு|காத்திரு"
)
UNCERTAIN = re.compile(
    r"\b(?:maybe|not sure|possibly|unsure|perhaps|shayad)\b|शायद|पक्का नहीं|தெரிய|ஒருவேளை"
)
QUERY = re.compile(
    r"[?？]|^(?:what|when|how|which|why|can i|will|kya)\b|^(?:क्या|कब|எப்படி|எப்போது)"
)


def normalized(text):
    s = re.sub(r"[,!।.]+", " ", clean(text).lower())
    return re.sub(r"\b([ap]) m\b", r"\1m", " ".join(s.split()))


def acknowledgement(s, action):
    return bool(ACK.fullmatch(s)) and (action == "address_update" or s != "சரி")


def explicit_approval(s, prior, today):
    """Independent gate for every classifier, including a signed confirm tap."""
    s = re.sub(r" (?:thanks|thank you|dhanyavaad|धन्यवाद|நன்றி)$", "", s)
    return not acknowledgement(s, prior["action"]) and bool(
        YES.fullmatch(s) or authorizes(s, prior, today)
    )


def review_intent(s, prior, today):
    """Interpret a reply to a specific proposal. This label grants no authority."""
    if CONDITIONAL.search(s) or UNCERTAIN.search(s):
        return "ambiguous"
    if explicit_approval(s, prior, today):
        return "confirm"
    if QUERY.search(s):
        return "question"
    if DEFER.search(s):
        return "defer"
    action = prior["action"]
    if action == "address_update" and (
        address_fields.EDIT.search(s)
        or address_fields.PIN.search(s)
        or address_fields.HOUSE.search(s)
        or address_fields.is_locator(s)
    ):
        return "correct"
    if action == "reattempt" and (
        dates(s, today) or any(re.search(p, s) for p in SLOTS.values())
    ):
        return "correct"
    if DENY.fullmatch(s) or NEGATIVE.search(s):
        return "reject"
    return "ambiguous"


def turn(event, state, text, now, serviceable, *, choice=None, draft=None):
    if state.get("stopped"):
        return "", "", {}
    if choice is None and draft is None and is_stop(text):
        state.clear()
        state["stopped"] = True
        return "", "opt_out", {}

    raw = clean(text)
    s = normalized(raw)
    previous = state.get("lang") or preference(event) or "en"
    lang = state["lang"] = (
        previous if choice or draft is not None else detect(s, previous)
    )
    expired = "expires" in state and not current(state, now)
    if state.get("proposal", {}).get("action") == "rto" and not state.get(
        "explicit_return"
    ):
        reset(state)
        return render(lang, "handoff"), "handoff", {}
    prior = state.pop("proposal", None)
    state.pop("expires", None)
    state.pop("editing", None)
    if expired:
        reset(state)
        prior = None
    clarification = state.pop("clarification", None)

    def branch(kind):
        reset(state)
        if kind == "redirect":
            state["topic"] = "redirect"
            return question(event, lang, kind), kind, {}
        return render(lang, kind), kind, {}

    profile = policy.PROFILES.get(event.get("brand"), {})
    if lang not in profile.get("languages", LANG):
        lang = state["lang"] = profile["languages"][0]
        return branch("handoff")
    actions = profile.get("actions", ACTIONS)
    if ("booking" in state and "reattempt" not in actions) or (
        "address" in state and "address_update" not in actions
    ):
        return branch("handoff")
    if prior and prior["action"] not in actions:
        return branch("handoff")

    previously_denied = state.pop("denied_order", False)
    if draft is not None:
        if "address_update" not in actions:
            return branch("handoff")
        reset(state)
        state["address"] = draft
        return address(event, state, "", serviceable)
    if choice == "confirm":
        # The same exact proposal and authorization path as typed consent.
        s = "yes"
    elif choice == "agent":
        return branch("handoff")
    elif choice == "family":
        reset(state)
        state["topic"] = "CUSTOMER_REFUSED"
        return render(lang, "CUSTOMER_REFUSED"), "", {}
    elif choice in ("change_day", "change_slot"):
        state["booking"].pop("date" if choice == "change_day" else "slot", None)
        return schedule(state, now, set(), set())
    elif (
        choice == "reschedule"
        or choice in SLOTS
        or choice
        and re.fullmatch(ISO, choice)
    ):
        if "reattempt" not in actions:
            return branch("handoff")
        return schedule(
            state,
            now,
            {choice} if choice and re.fullmatch(ISO, choice) else set(),
            {choice} if choice in SLOTS else set(),
        )
    elif choice in ("prepaid", "return"):
        s = "pay online" if choice == "prepaid" else "return my order"
    if choice == "cancel" or re.fullmatch(
        r"cancel (?:this |the )?(?:change|request|edit)|discard changes|never mind|rehne do|रहने दो|மாற்றம் வேண்டாம்",
        s,
    ):
        reset(state)
        state["topic"] = "redirect"
        return render(lang, "cancel_interaction"), "", {}
    if prior and (
        choice == "change" or s in {"change", "edit", "बदलें", "திருத்து", "badlo"}
    ):
        if prior["action"] in ("address_update", "reattempt"):
            state["editing"] = True
            return (
                render(lang, "edit_address" if "address" in state else "edit_booking"),
                "",
                {},
            )
        return branch("redirect")
    if expired and (YES.fullmatch(s) or phrases.approval(s, "address_update")):
        return render(lang, "expired"), "", {}
    if (s in SELECT and s != "hi") or s in {
        "review",
        "review again",
        "dobara dikhao",
        "फिर दिखाएँ",
        "மீண்டும் காட்டு",
    }:
        if "booking" in state:
            return schedule(state, now, set(), set())
        if "address" in state:
            return address(event, state, "", serviceable)
        if prior:
            return propose(state, prior["action"], **prior["payload"])
        return question(event, lang), "", {}
    if re.search(
        r"\b(?:agent|human|operator|support (?:team|desk)|representative|insaan|manager|supervisor|real person|(?:a|to a) person|customer care|delivery team|speak to someone|talk to someone)\b|एजेंट|इंसान|कर्मचारी|मैनेजर|अधिकारी|முகவர்|மேனேஜர்|ஆபீஸ்ல யாராவது|மேலாள|மனித(?:ர்| உதவியாள)|"
        + SECRET,
        s,
    ):
        return branch("handoff")
    if re.search(
        r"idiot|useless|go to hell|worst company|stupid|fuck|pagal|bekaar|bakwas|"
        r"हरामखोर|नालायक|गधे|chutiy|बेकार|बेवकूफ|பயனற்ற|முட்டாள்",
        s,
    ) and not (
        # "Tomorrow evening, mornings are useless for me" is a request.
        dates(s, now.date()) and any(re.search(p, s) for p in SLOTS.values())
    ):
        return branch("close_politely")
    if re.search(PRICE, s):
        return branch("no_promise")
    if re.search(
        r"match|cricket|score|weather|recommend|phone batao|मैच|मौसम|மேட்ச்|வானிலை", s
    ):
        return branch("redirect")

    # A pause with an explicit, final field correction can replace that
    # field. It never approves the previous address. Leave mixed goals to
    # normal routing. An unqualified pause still invalidates the proposal.
    original = " ".join(
        "".join(c for c in text if unicodedata.category(c) != "Cf").split()
    )
    decision = review_intent(s, prior, now.date()) if prior else None
    previous_locator = state.get("address", {}).get("locator")
    if "address" in state and not (
        CONDITIONAL.search(s)
        or CANCELLATION.search(s)
        or re.search(PAY, s)
        or explicit_return(s)
        or "?" in raw
    ):
        revised = address_fields.number_edit(original, state["address"])
        if revised:
            return address(event, state, revised, serviceable)
        if re.match(r"^(?:wait|hold on|एक मिनट|ஒரு நிமிடம்)[,.!।] ", raw, re.I):
            last = address_fields.CLAUSE.split(original.strip(" .।!"))[-1]
            if re.match(
                r"^(?:please )?(?:change|update|set) (?:the )?(?:landmark|area|street|pin(?:code)?) to ",
                last,
                re.I,
            ) and not NEGATIVE.search(s):
                return address(event, state, last, serviceable)
    if prior and (decision == "defer" or DEFER.search(s)):
        return render(lang, "deferred"), "", {}
    if DENY.fullmatch(s) or PAUSE.search(s):
        reset(state)
        return question(event, lang, "redirect"), "", {}
    if CONDITIONAL.search(s):
        if CANCELLATION.search(s):
            return branch("handoff")
        reset(state)
        return question(event, lang, "redirect"), "", {}
    if prior:
        if decision == "confirm" and explicit_approval(s, prior, now.date()):
            return confirm(event, state, prior, now, serviceable)
        if acknowledgement(s, prior["action"]):
            return propose(state, prior["action"], **prior["payload"])
        if decision == "question" and not (CANCELLATION.search(s) or re.search(PAY, s)):
            if prior["action"] == "address_update" and address_fields.PIN.search(s):
                state["address"].pop("pincode", None)
                return address(event, state, "", serviceable)
            return render(lang, "question_review"), "", {}
        if (
            decision == "ambiguous"
            and UNCERTAIN.search(s)
            and not re.search(address_fields.PIN_LABEL, s)
        ):
            return render(lang, "unclear_review"), "", {}
    elif "address" in state and ACK.fullmatch(s):
        return address(event, state, "", serviceable)
    if not prior and YES.fullmatch(s):
        if clarification:
            # A suggestion is not a proposal. Repeat the relevant question once.
            return question(event, lang, clarification), "", {}
        if "booking" in state:
            return schedule(state, now, set(), set())
        if "address" in state:
            return address(event, state, "", serviceable)
        if event.get("reason_code") == "ADDRESS_ISSUE":
            if "address_update" not in actions:
                return branch("handoff")
            return render(lang, "ADDRESS_ISSUE"), "", {}
        if "reattempt" not in actions:
            return branch("handoff")
        return render(lang, "FUTURE_DELIVERY_REQUESTED"), "", {}

    # Detect independent goals before deciding which fields can safely be reused.
    if "booking" in state:
        s = replacement(s)
    if prior or "booking" in state:
        s = re.sub(
            r"^(?:no|nahi|नहीं|இல்லை) (?=(?:make it|change (?:it )?to|instead|उसकी जगह|அதற்கு பதிலாக) )",
            "",
            s,
        )
    cash = bool(re.search(CASH, s))
    if cash and prior and prior["action"] == "prepaid":
        s = re.sub(
            r"^(?:no |nahi )?(?:keep |stay with )?(?:cash|cod)(?: hi theek hai)? ",
            "",
            s,
        )
    # Ordinal street names and flat numbers are not calendar dates.
    address_context = "address" in state or re.search(ADDRESS, s)
    # In named buildings and landmarks, "Sun" or "Sat" may precede
    # a noun. Never discard a slot, full weekday or explicit date.
    date_text = s
    if address_fields.HOUSE.search(raw) or address_fields.is_locator(raw):
        date_text = re.sub(r"\b(?:mon|tue|wed|thu|fri|sat|sun) (?=[a-z])", "", s)
    if address_context:
        # कल inside a place name is not a delivery day.
        date_text = re.sub(
            r"(?<=[\u0900-\u097f])कल|कल(?=[\u0900-\u097f])", "", date_text
        )
    when = dates(date_text, now.date(), ordinals=not address_context)
    slots = {slot for slot, pattern in SLOTS.items() if re.search(pattern, s)}
    timed = TIME.search(s)
    change_address = bool(
        re.search(ADDRESS, s)
        or (
            not (when or cash or timed)
            and (address_fields.HOUSE.match(raw) or address_fields.is_locator(raw))
        )
    )
    if timed and not change_address:
        slots.clear()
    booking = bool(
        when
        or slots
        or (timed and not change_address)
        or re.search(
            r"reschedule|reattempt|retry|deliver again|come again|dobara|फिर आएँ", s
        )
    )
    pay = bool(re.search(PAY, s))
    payment_info = pay and re.search(
        r"\b(?:how (?:does|do|much)|fee|charges?|need (?:cash|notes)|safe|mandatory|compulsory|kaise)\b|कैसे|शुल्क|எப்படி|கட்டணம்",
        s,
    )
    refuse = explicit_return(s)
    explicit = bool(
        re.fullmatch(EXPLICIT_DENIAL, s)
        or phrases.ownership_denial(s, previously_denied)
    )
    denied = explicit or bool(re.search(ORDER_DENIAL, s))
    if decision == "reject" and not (
        pay or change_address or booking or denied or refuse or CANCELLATION.search(s)
    ):
        reset(state)
        return render(lang, "cancel_interaction"), "", {}
    if explicit:
        # A complete ownership denial may mention a household, not a new address.
        change_address = False
    if (payment_info or (cash and not pay and not change_address)) and not (
        booking or denied or refuse or CANCELLATION.search(s)
    ):
        reset(state)
        state["topic"] = "COD_NOT_READY"
        return question(event, lang, "COD_NOT_READY"), "", {}
    if (
        "booking" in state
        and booking
        and not (pay or change_address or denied or refuse or CANCELLATION.search(s))
    ):
        draft = state["booking"]
        if NEGATIVE.search(s):
            if when:
                draft.pop("date", None)
            if slots or timed:
                draft.pop("slot", None)
            if not (slots or timed or when):
                draft.clear()
            return schedule(state, now, set(), set())
        if not when and not slots and not timed:
            draft.clear()
    if not (denied or refuse) and (
        booking or pay or change_address or "address" in state
    ):
        if negative_request(s, raw, pay, booking) and not (
            not (pay or booking)
            and "address" in state
            and re.match(r"^no, ", raw.lower())
            and not NEGATIVE.search(s[3:])
        ):
            reset(state)
            return question(event, lang, "redirect"), "", {}
    if (
        (denied or refuse)
        and "rto" not in actions
        or booking
        and "reattempt" not in actions
        or pay
        and "prepaid" not in actions
        or change_address
        and "address_update" not in actions
    ):
        return branch("handoff")
    if not refuse and CANCELLATION.search(s):
        if re.search(
            r"(?:don'?t|do not|never) (?:want to )?(?:cancel|return|send)|cancel mat|रद्द मत|ரத்து செய்ய வேண்டாம்",
            s,
        ):
            reset(state)
            return question(event, lang, "redirect"), "", {}
        return branch("handoff")

    if sum([booking, pay, refuse or denied, change_address]) > 1:
        reset(state)
        return question(event, lang, "redirect"), "", {}
    if (
        not (booking or pay or refuse or denied)
        and "address" in state
        and re.search(address_fields.PIN_LABEL, raw, re.I)
        and re.search(r"\b(?:maybe|not sure|shayad|possibly)\b|शायद|தெரிய", s)
    ):
        state["address"].pop("pincode", None)
        return address(event, state, "", serviceable)
    if not explicit and re.search(
        r"\b(?:maybe|not sure|possibly|brother|family|check first|shayad)\b|शायद|भाई|குடும்ப",
        s,
    ):
        reset(state)
        if "rto" not in actions:
            return branch("handoff")
        state["topic"] = "CUSTOMER_REFUSED"
        return render(lang, "CUSTOMER_REFUSED"), "", {}
    if denied and not refuse:
        if prior and prior["action"] == "rto":
            return branch("handoff")
        # Only two consecutive, unqualified denials authorize a proposal.
        if not (explicit and previously_denied):
            reset(state)
            state["topic"] = "CUSTOMER_REFUSED"
            state["denied_order"] = explicit
            return render(lang, "unrecognized_order"), "", {}
    if refuse or denied:
        reset(state)
        state["explicit_return"] = True
        return propose(
            state, "rto", reason="Customer declined delivery and confirmed return"
        )
    if pay:
        reset(state)
        if event.get("payment_mode", "").lower() != "cod":
            return branch("handoff")
        return propose(state, "prepaid", mode="prepaid")
    if booking:
        state.pop("address", None)
        if timed:
            state.get("booking", {}).pop("slot", None)
        if not when and not timed and re.search(r"\d|next|week|month", s):
            when = {INVALID}
        return schedule(state, now, when, slots)
    if (
        change_address
        or "address" in state
        or event.get("reason_code") == "ADDRESS_ISSUE"
        and "booking" not in state
    ):
        state.pop("booking", None)
        if "address_update" not in actions:
            return branch("handoff")
        result = address(event, state, original, serviceable)
        if (
            prior
            and state.get("proposal") == prior
            and previous_locator == state["address"].get("locator")
        ):
            # An unparsed correction must not authorize the previous address.
            state.pop("proposal", None)
            return render(lang, "edit_address"), "", {}
        return result
    if re.fullmatch(r"hi|hello|hey|namaste|नमस्ते|வணக்கம்|help", s):
        reset(state)
        return question(event, lang), "", {}
    state.pop("booking", None)
    state["misses"] = state.get("misses", 0) + 1
    if state["misses"] > 2:
        return branch("handoff")
    return question(event, lang, "redirect"), "redirect", {}
