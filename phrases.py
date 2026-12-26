"""Closed grammars for replies that can advance a pending transaction."""

import re

# Match the whole reply. A prefix like "yes" cannot absorb a condition or edit.
AFFIRM = (
    r"go ahead|yes|yep|yeah|sure|i confirm|absolutely|that's it|ok(?:ay)?|confirm(?:ed)?|correct|that(?:'s| is) (?:right|correct)|"
    r"ha+n?(?: ji)?|ji ha+n?|bilkul|theek hai|sahi hai|जी (?:हाँ|हां)|हां|हाँ|जी|ठीक है|सही है|बिल्कुल|पक्का|"
    r"ஆம்|ஆமாம்|ஆமா|ஆமாங்க|சரி|சரிங்க|கண்டிப்பா|ama"
)
PROCEED = (
    r"confirm(?:ed)?|go ahead|please do|proceed|do it|correct|that(?:'s| is) (?:correct|right)|"
    r"(?:wahi |yehi )?(?:kar do|kardo|kar dijiye)|pakka|sahi hai|bilkul|"
    r"पक्का|सही है|(?:यही |वही )?कर (?:दो|दीजिए|दें)|"
    r"உறுதி|சரி|செய்யுங்கள்|செய்யவும்|பண்ணுங்க"
)
SEND_BACK = (
    r"(?:(?:send (?:it|this|this one|the (?:parcel|order)) back|return (?:it|this|this one|(?:the|this|my) (?:parcel|shipment|order|package)))"
    r"(?: to (?:the )?(?:sender|seller))?|return to (?:the )?(?:sender|seller))|"
    r"(?:(?:ise|isko|ye wala|parcel|order) )?(?:(?:seller|sender) ko )?(?:wapas|vapas) (?:bhej(?:o| do| dena| dijiye)|kar do)|"
    r"(?:(?:इसे|इसको|यह|पार्सल|ऑर्डर) )?(?:(?:कंपनी|भेजने वाले) को )?(?:वापस (?:भेज|कर)|लौटा) (?:दो|दें|दीजिए)(?: इसे)?|"
    r"(?:கண்டிப்பா )?(?:இதை |பார்சலை |கடைக்கே )?(?:திருப்பி|திரும்ப) அனுப்(?:புங்கள்|புங்க|பிடுங்க|பவும்)"
)
DO = r"(?:(?:kar|kr) ?(?:do|dena|dijiye|na)|karo|कर (?:दो|दें|दीजिए)|करें|பண்ண(?:ிடுங்க|ுங்க)|செய்யுங்கள்)"
BOOK = (
    r"(?:confirm|book|schedule|reserve)(?: (?:it|that|this|me in|(?:that|this|the) (?:slot|delivery)))?(?: for me)?|"
    rf"(?:book|confirm|fix|बुक|पक्का|तय|बुकिंग|பதிவு|புக்|உறுதி) {DO}|"
    r"भेज(?:ो| दें| दो| दीजिए)|भिजवा दें|bhej do|அனுப்புங்க|கொண்டு வாங்க|போட்டுடுங்க|confirm pannunga"
)
LINK = (
    r"(?:send|text|share) (?:me )?(?:it|(?:(?:a|the) )?(?:online )?(?:payment )?link)|"
    r"(?:link )?(?:bhej do|bhejo|bhej dena)|"
    r"(?:ऑनलाइन )?(?:भुगतान का |पेमेंट )?(?:लिंक )?भेज(?:ो| दो| दें| दीजिए)|"
    r"(?:பணம் கட்ட )?(?:லிங்க் |இணைப்பு )?அனுப்ப(?:ுங்க|ுங்கள்)"
)
# A payment restatement can only authorize a pending COD conversion.
# Require explicit assent and consume both the method and any instruction.
PAYMENT_METHOD = (
    r"(?:i (?:want to|will)|i'd like to|i'll) (?:pay online|switch to prepaid)|"
    r"(?:online (?:pay|payment)|prepaid) karna hai|"
    r"(?:मैं )?ऑनलाइन (?:भुगतान|पेमेंट) (?:करना (?:है|चाहत[ाी] हूँ)|करूँगा|करूँगी)|"
    r"ஆன்லைன(?:ில்|்?ல) பணம் (?:கட்ட|செலுத்த)(?:ுறேன்|ுகிறேன்)"
)
PAYMENT_CONSENT = re.compile(
    rf"(?:{AFFIRM}) (?:{PAYMENT_METHOD})(?: (?:and )?(?:{LINK}|{PROCEED}|आगे बढ़िए|लिंक भेजें))?"
)
# Deictic destination instructions are meaningful only after the bot
# displays the complete validated address. A new destination is an edit.
DESTINATION = (
    r"(?:use|save|update|confirm) (?:this|that|the) (?:new |corrected )?address for delivery|"
    r"(?:deliver|send|ship)(?: (?:it|(?:the|my) (?:parcel|order|package)))? (?:there|to (?:this|that|the new) address)|"
    r"(?:(?:yahi[nm]?|wahi[nm]?|idhar|udhar)(?: p[ae]r?)?|isi (?:address )?p[ae]r?) (?:hi )?(?:bhejo|bhejna|bhej do|deliver kar (?:do|dena)|bhej dena)|"
    r"(?:अब )?(?:यहीं|वहीं|इसी पते पर|इस पते पर) (?:पार्सल )?(?:भेजें|भेजना|भेज दो|भेज दीजिए|भेज दें|भेजिए|डिलीवरी कर दो)|"
    rf"(?:यह )?पता (?:अपडेट|सेव|दर्ज) {DO}|"
    r"(?:இந்த )?முகவரியை (?:மாற்றுங்கள்|மாத்துங்க|மாத்திடுங்க|சேவ் பண்ணுங்க)|"
    r"(?:(?:(?:இந்த|திருத்திய) )?முகவரிக்கே|இங்கே|அங்கே|அங்கேயே|இதுக்கே) (?:அனுப்புங்க|அனுப்பிடுங்க|அனுப்புங்கள்)"
)
APPROVE = {
    "reattempt": BOOK,
    "prepaid": rf"{LINK}|(?:switch|convert)(?: (?:it|my order|this order))? to (?:prepaid|online payment)(?: and (?:{LINK}))?|"
    rf"(?:prepaid|प्रीपेड) {DO}|மாற்றுங்கள்",
    "address_update": rf"{DESTINATION}|proceed with (?:this|that|the new) address|"
    r"(?:(?:the|this|that) )?address is (?:right|correct)|"
    r"(?:this is|that is|that's) the (?:right|correct) address|"
    r"(?:it |that |this )?looks (?:good|correct|right)(?: (?:update|save|use) (?:it|this address))?|"
    r"(?:yeh? )?(?:pata|address) sahi hai|(?:यह |यही )?पता सही है|(?:இந்த )?முகவரி சரி(?:தான்)?|"
    r"(?:update|use|save|confirm) (?:it|(?:this|that|the|my)(?: new| corrected)? address)(?: now)?|"
    rf"(?:(?:yehi|yahi|isi|ye) )?(?:address )?(?:save|update|change|laga|अपडेट|बदल) {DO}|"
    r"(?:यही |इसी |इस )?(?:नए )?(?:पता |पते पर )?(?:डाल|भेज|रख) (?:दो|दें|दीजिए)|"
    r"(?:இந்த )?(?:முகவரிக்கு )?(?:மாற்றுங்கள்|மாத்துங்க|அனுப்புங்க|சேவ் பண்ணுங்க|அப்டேட் பண்ணிடுங்க)",
    "rto": rf"{SEND_BACK}|(?:return|cancel) (?:the |my |this )?(?:order|parcel|shipment|package)|"
    rf"(?:return|cancel)(?: to sender)? {DO}|(?:वापस|रद्द) {DO}",
}


# A single confirmation may contain assent, a correctness statement
# and a compatible instruction. Consume the entire reply in that order.
ACCURACY = (
    r"(?:you(?:'ve| have) got (?:it|that) (?:right|correct)|that(?:'s| is) the one)|"
    r"(?:this is|that is|that's) (?:the (?:right|correct)|my new) address(?: and landmark)?|"
    r"(?:(?:that|this|the) )?(?:address(?: and landmark)? (?:is|are) |all (?:details (?:are )?)?|everything (?:is |looks )?)?(?:right|correct|accurate)|"
    r"(?:sab|sab kuch|bilkul) (?:sahi|theek|correct) hai|(?:सब|सब कुछ|बिल्कुल) (?:सही|ठीक) है|"
    r"(?:எல்லாம்|அனைத்தும்) (?:சரி(?:தான்)?|சரியா இருக்கு|சரியாக உள்ளது)|"
    r"(?:yeh? |yahi |ab (?:wala )?)?(?:(?:pata|address) )?(?:sahi|correct|confirm) hai|"
    r"(?:अब |यही )?(?:पता )?(?:सही|ठीक) है|"
    r"(?:இந்த )?(?:முகவரி )?(?:சரி(?:தான்)?|சரியா இருக்கு|சரியாக உள்ளது)"
)
# Once the customer identifies the displayed draft as correct, a save
# instruction may refer to that draft with a pronoun. No arbitrary tail.
SAVE = (
    r"(?:save|use|confirm|update|apply) (?:it|this|that|(?:this|that|the|my) (?:new |updated |corrected )?address)(?: now)?|"
    rf"(?:isi|ise|isko|yahi|yehi|ye|यही|इसे|इसी)(?: address| पता| पते को)? (?:save|use|update|confirm|सेव|अपडेट|दर्ज|पक्का) {DO}|"
    rf"(?:इसे |यही )?(?:सेव|दर्ज|अपडेट) {DO}|"
    r"(?:(?:இதை|இதையே|இந்த முகவரியை) )?(?:சேவ்|பதிவு|உறுதி|அப்டேட்) (?:செய்யவும்|செய்யுங்கள்|பண்ணுங்க|பண்ணிடுங்க)"
)
ADDRESS_CONSENT = re.compile(
    rf"(?:(?:{AFFIRM}) )?(?:(?:now|ab|अब|இப்போ|இப்போது) )?(?:{ACCURACY})(?: (?:and |you can |now |ab |अब |இப்போ )?"
    rf"(?:{DESTINATION}|{SAVE}|{PROCEED}|confirm {DO}|send it|bhej do|अनुमति है|அனுப்பிடுங்க))?"
)


# A target must name the action in the read-back. All words must belong to
# one explicit commitment, with no free-form remainder for changes or conditions.
TARGETS = {
    "address_update": (
        "address|delivery address|pata|पता|पते|முகவரி|முகவரியை|முகவரிக்கே"
    ),
    "reattempt": "slot|time|delivery|delivery slot|booking|reattempt|समय|स्लॉट|डिलीवरी|பதிவு|நேரம்|டெலிவரி",
    "prepaid": "prepaid|prepaid switch|online payment|payment method|payment link|प्रीपेड|ऑनलाइन भुगतान|ஆன்லைன் கட்டணம்|ப்ரீபெய்டு",
    "rto": "return|return to sender|return of the order|वापसी|रिटर्न|திருப்பி அனுப்புவது|திருப்பி அனுப்புவதை",
}
COMMIT = r"confirm|approve|authorize|authorise|accept"
PREFIX = rf"(?:(?:i )?(?:{COMMIT})|proceed with|go ahead with)"
SUFFIX = (
    rf"(?:confirm|approve|पक्का|कन्फर्म|पुष्टि|உறுதி) {DO}|"
    r"(?:की )?पुष्टि करत[ाी] हूँ|உறுதி செய்கிறேன்|confirmed"
)
# Modifiers like 'old' and 'other' are deliberately absent.
REFERENCE = r"(?:(?:the|this|that|my|yeh?|yahi|isi|इस|यही|இது|இந்த|அந்த) )?"
NEW = r"(?:(?:new|updated|corrected|naya|naye|नए|नये|नया|नए वाले|புதிய|திருத்திய) )?"


DIRECTIVE = {
    "address_update": "save|use|सेव|दर्ज|பதிவு|சேவ்",
    "reattempt": "book|reserve|बुक|तय|பதிவு|புக்",
    "prepaid": "switch|convert|बदल|மாற்றம்",
}


def target_consent(s, action):
    target = (
        REFERENCE
        + (NEW if action == "address_update" else "")
        + "(?:"
        + TARGETS[action]
        + ")"
    )
    suffix = SUFFIX
    if action in DIRECTIVE:
        suffix += rf"|(?:{DIRECTIVE[action]}) {DO}"
    return bool(
        re.fullmatch(
            rf"(?:(?:{AFFIRM})(?: ji| जी)? )?(?:{PREFIX} {target}|(?:मैं )?{target} (?:{suffix}))",
            s,
        )
    )


def approval(s, action):
    """Accept only a closed sequence of assent and compatible instructions."""
    tail = APPROVE[action]
    if action == "address_update":
        # Normalize assent variants only in a displayed address confirmation.
        s = re.sub(rf"^({AFFIRM}) (?:ab|अब|இப்போ|இப்போது) ", r"\1 ", s)
        s = re.sub(r"^சரிதான்(?= |$)", "சரி", s)
        s = re.sub(
            r"^(ha+n?|ji|हाँ|जी) (?:ab |अब |यही )?(?:correct hai|sahi hai|सही है) ",
            r"\1 ",
            s,
        )

    s = re.sub(r"\b(?:please|kindly|pls|plz)\b|कृपया|தயவுசெய்து", " ", s)
    s = " ".join(s.split())
    if target_consent(s, action):
        return True
    # A permission or connector must lead into a complete, compatible
    # instruction. A statement of permission alone cannot authorize a write.
    if action != "rto" and re.fullmatch(
        rf"(?:(?:{AFFIRM}) (?:you can|you may)|(?:(?:{AFFIRM}) )?(?:go ahead|proceed) and) (?:{tail})",
        s,
    ):
        return True
    if action == "prepaid" and PAYMENT_CONSENT.fullmatch(s):
        return True
    if action == "address_update" and (
        ADDRESS_CONSENT.fullmatch(s)
        or re.fullmatch(rf"(?:{AFFIRM}) (?:(?:now|ab|अब|இப்போ|இப்போது) )?(?:{SAVE})", s)
    ):
        return True
    # Asking for a change to an existing draft is not accepting it.
    if (
        action == "address_update"
        and not re.match(rf"(?:{AFFIRM}) ", s)
        and re.search(r"\b(?:update|change|edit)\b|बदल|மாற்ற", s)
    ):
        return False
    # A repeated return request by itself never grants permission.
    if action != "rto" and re.fullmatch(tail, s):
        return True
    return bool(
        re.fullmatch(
            rf"(?:{AFFIRM})(?: (?:{AFFIRM}|ji|जी))?(?: (?:ab |अब |இப்ப )?(?:{PROCEED}))?(?: (?:{tail}))?",
            s,
        )
    )


# Only a complete denial can count towards two consecutive denials.
CHECK = (
    r"(?:(?:no|nahi|जी नहीं|नहीं|இல்லை) )?"
    r"(?:(?:i(?:'ve| have)? (?:just )?(?:checked|asked)(?: with| at home)?(?: (?:everyone|(?:my )?(?:sister|parents|family|wife|brother)))?(?: here| too)?|"
    r"पक्का|(?:(?:मैंने |घरवालों से )?पूछ लिया)|(?:ghar (?:pe|mein) )?puch liya) )?"
)
DENIAL = re.compile(
    CHECK + r"(?:"
    r"(?:(?:this|that|the) (?:order|parcel|package|delivery) |it |this )?(?:(?:is |was )?not|isn't|wasn't) mine|"
    r"(?:(?:this|that|it) (?:isn't|is not) |not )my (?:order|parcel|package)|"
    r"(?:yeh? )?(?:order|parcel) mera (?:nahi|nai|nhi|nahin) (?:h|hai)|"
    r"(?:मैंने |हमने )?(?:ये |यह )?ऑर्डर नहीं (?:किया|मंगाया)(?: है)?|"
    r"i (?:definitely )?(?:didn'?t|did not|never) (?:order(?:ed)? (?:anything|this (?:order|parcel|package))|place (?:any|this|the) order)(?: from (?:this|your) (?:store|shop))?|"
    r"i definitely (?:didn'?t|did not|never) order (?:this|it)|"
    r"(?:none of us|no one|nobody)(?: here| (?:in|at) (?:my |our )?(?:home|family|house))? "
    r"(?:ordered (?:it|this|anything)(?: parcel| package)?|placed (?:this|(?:this|the|an|any) order))|"
    r"(?:maine |humne )?(?:yeh? |kuch )?order (?:hi )?(?:nahi|nhi|nahin) kiya(?: hai)?(?: yeh? kiska hai)?|"
    r"(?:yeh? )?(?:(?:order|parcel) )?mera (?:order |parcel |bilkul )?(?:nahi|nhi|nai|nahin) (?:h|hai)|"
    r"(?:(?:ghar|family) (?:me|mein) )?kisi ne (?:bhi )?(?:order (?:nahi|nhi|nahin) kiya|(?:nahi|nhi|nahin) mangaya)(?: hai)?|"
    r"(?:यह |ये )?(?:ऑर्डर )?मेरा (?:ऑर्डर )?नहीं है|"
    r"मेरे नाम का ऑर्डर नहीं है|"
    r"(?:(?:घर|परिवार) में )?(?:हमने|मैंने|किसी ने) (?:भी )?(?:कुछ )?(?:ऑर्डर नहीं किया|नहीं म[ंँ]?गाया)(?: है)?|"
    r"(?:இது )?(?:என்|என்னோட|என்னுடைய) ஆர்டர் (?:இல்லை|கிடையாது(?:ங்க)?)|"
    r"(?:எங்க வீட்டுல |வீட்டில் |வீட்ல )?(?:யாரும்|யாருமே|நான்) (?:இதை |எதுவுமே )?ஆர்டர் (?:பண்ணல(?:ை)?|பண்ணவில்லை|செய்யவில்லை|செய்யல(?:ை|ையே)?)"
    r")"
)


# The object can be implicit only in the response to a family check.
HOUSEHOLD = re.compile(
    CHECK + r"(?:"
    r"(?:nobody|no one|none of (?:us|them))(?: (?:in|at) (?:my |our )?(?:house|home|family))? (?:did|placed it|ordered)|"
    r"(?:(?:family|ghar) (?:me|mein) )?kisi ne (?:bhi )?(?:nahi|nhi|nahin) kiya|"
    r"(?:(?:परिवार|घर) में )?किसी ने (?:भी )?नहीं किया|"
    r"(?:(?:எங்க )?(?:வீட்ல|வீட்டில்|வீட்டுல) )?(?:யாரும்|யாருமே) (?:இதை )?(?:செய்யவில்லை|வாங்கல|பண்ணல)(?: கேட்டுட்டேன்)?"
    r")"
)


def ownership_denial(s, family_check):
    # Only identity checks can accompany an otherwise complete denial.
    # A family member's possible order or any other qualification stays in scope.
    s = re.sub(
        r" (?:is this the right (?:number|person)|are you sure you have the right (?:number|person))\?$",
        "",
        s,
    )
    if family_check:
        s = re.sub(
            r"^(?:(?:no one|nobody) else uses my (?:phone|number)|i(?: am|'m) (?:certain|sure)) ",
            "",
            s,
        )
        if HOUSEHOLD.fullmatch(s):
            return True
    return bool(DENIAL.fullmatch(s))
