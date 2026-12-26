"""Parse private delivery fields. No network, authorization, or carrier actions."""

import re

PIN_LABEL = (
    r"\bpin(?: ?code)?\b|पिन(?: ?कोड)?|பின்(?: ?கோடு)?(?![\u0b80-\u0bff])|அஞ்சல் குறியீடு"
)
# Consume the whole candidate even when malformed. Only _valid_pin accepts it.
PIN_TOKEN = r"(?:\d{3} \d{3,}|\d{5,})(?:[a-zA-Z/-]\w*)?"
LABELED_PIN = re.compile(
    rf"(?:{PIN_LABEL})(?: is| changed to| to)?[\s:=-]*({PIN_TOKEN}|\d+)", re.I
)
PIN = re.compile(r"(?<![\w-])" + PIN_TOKEN)
HOUSE = re.compile(
    r"(?<![\w\u0900-\u0963\u0B80-\u0BE3])(?:(?:ghar|makaan|flat|house|plot|apt|apartment|unit|door|bungalow|बंगला|villa|room|office|suite|cabin|gala|गाला|warehouse|shop|store|studio|building|मकान|फ्लैट|दुकान|कार्यालय|ब्लॉक|केबिन|यूनिट|कमरा|रूम|डोर|ऑफिस|दफ़्तर|घर|प्लॉट|विला|வீடு|வீட்டு|கடை|யூனிட்|பிளாக்|அலுவலகம்|அறை|ஆபீஸ்|பிளாட்|ஃபிளாட்|மனை|கதவு|வாசல்|ரூம்)"
    r"\s*(?:no\.?|number|नंबर|नं\.?|எண்|நம்பர்)?\s*[:#-]?\s*)?(?:[A-Z]{2,3}[-/]?|(?:[A-Z]|[क-ह][ािीुूेैोौ]?|[அ-ஹ][ா-ௌ]?)[ /-]?)?\d{1,5}(?:[/-][\w]+|[A-Z]|[अ-ह][ािीुूेैोौ]?|[அ-ஹ][ா-ௌ]?)?(?!\w)",
    re.I,
)
# Only labels and relational markers delimit a landmark. Keep the
# proper name intact, including digits and punctuation inside the name.
MARKER = (
    r"(?:near(?:by)?|landmark(?: is| hai| to| ke liye)?|opposite|opp\.?|"
    r"paas me(?:in)?|close to|behind|beside|across from|next to|in front of|in front|"
    r"सामने|पास में|लैंडमार्क(?: है)?|पहचान(?: के लिए)?|அருகில்|அருகே|எதிரில்|பக்கத்தில்|பக்கத்துல|அடையாளத்துக்கு|அடையாளம்|லேண்ட்மார்க்)"
    r"(?:\s*[:=-]\s*|\s+)"
)
SUFFIX = (
    r"\s+(?:ke (?:just |bilkul )?(?:opposite|paas|pass|saamne|samne|peeche|piche|(?:bagal|ba?ju|side) me(?:in)?)|"
    r"के (?:ठीक |बिल्कुल )?(?:पास|सामने|पीछे|(?:बगल|बाजू) में)|அருகே|அருகில்|பக்கத்தில்|பக்கத்துல|"
    r"எதிரில்|பின்னால்|பின்னாடி|முன்பு)$"
)
COPULA = re.compile(
    r"\s+(?:hai|है|kar do|kar dena|என்று (?:மாற்ற\S*|போட்டுக்கோங்க)|இருக்கு|உள்ளது|இருக்கிறது|लिखो|लिखें|लिख दें|कर दो|என எழுதுங்க|போட்டுக்கோங்க|लेना|कर दें|daalna|likhna|likh dena|rakhna)$",
    re.I,
)
NOT_A_PLACE = re.compile(
    r"[?？]|\b(?:maybe|might|possibly|perhaps|probably|unsure|unknown|unsure|which|what|unavailable|let me|not sure|not known|don'?t know|"
    r"get back|have to|do not|don'?t|can you|could you|please wait|later|"
    r"check first|will (?:check|ask|tell|send)|pata nahi|malum nahi)\b|"
    r"पूछकर|बताऊँ|मालूम नहीं|पता नहीं|தெரிய|கேட்டு|சொல்கிறேன்",
    re.I,
)


POI = re.compile(
    r"(?:\b(?:hospital|clinic|library|bakery|school|temple|mosque|church|station|pharmacy|"
    r"bank|park|tower|gate|clock|fountain|market|cafe|mall)|अस्पताल|मंदिर|फव्वारा|स्कूल|बाज़ार|"
    r"மருத்துவமனை|கோவில்|கோயில்|பள்ளி|பூங்கா|கடை|நிலையம்)$",
    re.I,
)
NUMBERED_PLACE = re.compile(
    r"(?:gate|platform|shop|pillar|bus stop|metro station|गेट|दुकान|கேட்|கடை)\s*(?:no\.?|number|नंबर|नं\.?|எண்|நம்பர்)?\s*#?\d",
    re.I,
)
EDIT = re.compile(
    r"\b(?:wrong|different|change|instead|incorrect|replace)\b|गलत|बदलो|மாற்ற|தவறு", re.I
)
FIELDS = {
    "city": r"\b(?:city|shehar)\b|शहर|நகரம்",
    "landmark": r"\blandmark\b|लैंडमार्क|அடையாளம்",
    "pincode": PIN_LABEL,
    "area": r"\b(?:building|locality|street|area)\b|इलाका|தெரு",
    "house": r"\b(?:house|flat|room|plot|door|unit|apartment|office|shop)\b|मकान|फ्लैट|कमरा|வீட்டு|அறை",
}


POLITE = re.compile(
    r"^(?:(?:actually|sorry|சாரி|correction|oops|arre|maaf karna|ek min|एक मिनट|माफ़ करें|माफ़ कीजिए|माफ कीजिए|மன்னிக்கவும்)[, !:।]+)+",
    re.I,
)


def number_edit(raw, draft):
    # Accept a contrast only if the rejected number matches this draft.
    old = re.search(r"\d+$", draft.get("house", ""))
    if not old:
        return None
    label = draft["house"][: old.start()].strip()
    prefix = (
        rf"(?:{re.escape(label)}\s+(?:(?:no\.?|number|नंबर|எண்)\s+)?)?" if label else ""
    )
    text = POLITE.sub("", raw).strip(" .।!")
    # A number-only correction can include an optional label and suffix.
    word_label = any(c.isalpha() for c in label) and not re.search(r"\d", label)
    if word_label and not re.search(r"[?？]", text):
        change = re.fullmatch(
            rf"{re.escape(label)} (?:number|no\.?|नंबर|எண்) (?:is |to )?(\d+[a-z]?)(?: kar do| है| தான்)?",
            text.split(",")[-1].strip(),
            re.I,
        )
        if change and ("," not in text or re.match(rf"^{old[0]}\s", text)):
            return label + " " + change[1]
    # Preserve the unit label on an explicit number-only correction.
    # No other mutation is permitted in the discarded introduction.
    clauses = CLAUSE.split(text)
    if len(clauses) > 1 and not any(
        re.search(r"\d", v)
        or is_locator(v)
        or STREET.search(v)
        or re.search(PIN_LABEL, v, re.I)
        or (EDIT.search(v) and not (word_label and label.casefold() in v.casefold()))
        for v in clauses[:-1]
    ):
        text = clauses[-1].strip()
    text = re.sub(r"^(?:it is|it's|that is)\s+", "", text, flags=re.I)
    number = re.fullmatch(
        r"(?:correct unit number|सही नंबर|சரியான எண்)(?: is)?\s+(\d+)(?: है)?[.।!]?",
        text,
        re.I,
    )
    if number and word_label:
        return draft["house"][: old.start()] + number[1]
    text, count = LABELED_PIN.subn("", text)
    if count > 1:
        return None
    if count:
        text = re.sub(r"\bthe[\s.]*$", "", text, flags=re.I)
    text = text.strip(" ,.!।")
    # A redundant read-back may follow a correction. Only discard it
    # when the complete corrected line matches the existing fields.
    parts = re.split(r"[.।!]\s+", text, maxsplit=1)
    if len(parts) == 2 and re.search(r"\b(?:not|nahi)\b|नहीं|இல்லை|இல்ல", parts[0], re.I):
        text, echo = parts
    else:
        echo = ""
    forms = (
        rf"{prefix}{old[0]} (?:नहीं|nahi|இல்லை|இல்ல)[, ]+{prefix}(\d+)(?: hai| है)?",
        rf"{prefix}(\d+)[, .।]+not {prefix}{old[0]}",
        rf"not {prefix}{old[0]}[, .।]+(?:it is |it's )?{prefix}(\d+)",
        rf"{prefix}(\d+)(?: hai| है| தான்)?[, .।]+{prefix}{old[0]} (?:नहीं|nahi|இல்லை|இல்ல)",
    )
    for form in forms:
        match = re.fullmatch(form, text, re.I)
        if match and old[0] != match[1]:
            updated = draft["house"][: old.start()] + match[1]
            if echo:
                expected = line1({**draft, "house": updated})
                if expected.casefold() != echo.casefold():
                    return None
            return updated + (", PIN " + LABELED_PIN.search(raw)[1] if count else "")
    return None


# Each turn can carry independent pieces in any order. Store the words
# following the unit number separately from comma-separated street fields.
STREET = re.compile(
    r"\b(?:street|road|avenue|lane|marg|sector|cross|block|nagar|layout|colony|district|"
    r"locality|estate|area|chowk|vihar|bazar|bazaar|junction)\b|रोड|मार्ग|नगर|गली|"
    r"தெரு|சாலை|வீதி|நகர்|காலனி",
    re.I,
)
AREA_LABEL = re.compile(
    r"^(?:locality|street|area|building|इलाका|பகுதி)(?:\s+(?:is|to)\s+|\s*[:=-]\s*)",
    re.I,
)
CHAT = re.compile(
    r"\b(?:parcel|order|pls|bhejna|hi|hello|hey|thanks|please|wait|already|told|gave|wrong|change|correct|correction|update|new address|sent|yes|no|"
    r"understand|thanks|different|hold|later|forget|minute|check|ruk|ruko|pata|mujhe|"
    r"i|you|my|your|cash|cod|delivery|deliver|sorry|actually|oops|address|pin|hai|"
    r"confirm|number|landmark|karna|galat|chahiye|bhej|kar|update|it|otp|da+l|da+lna|batao|toh)\b|"
    r"बदलना|सुधारना|पहले|मिनट|रुक|पता|भेज|सही|गलत|है|बताता|घर पर|ஏற்கனவே|பொறு|நிமிடம்|"
    r"வேண்டாம்|முகவரி|திருத்த|சரியான|தரேன்|டெலிவரி|அனுப்ப|மன்னிக்க|வந்திருக்க|பழைய|என்னோட",
    re.I,
)


def is_locator(s):
    return bool(
        re.search(r"(?<!\w)" + MARKER, s, re.I)
        or any(
            re.search(SUFFIX, COPULA.sub("", part.strip(" .।")), re.I)
            for part in re.split(r"[,;।!]", s)
        )
    )


def line1(draft):
    base = draft["house"]
    if draft.get("prefix"):
        base = draft["prefix"] + ", " + base
    if draft.get("building"):
        base += " " + draft["building"]
    if draft.get("area"):
        base += ", " + draft["area"]
    return base


def split(draft):
    """Break a line kept in the customer's own words into the form's fields."""
    line = draft.pop("line1", None)
    unit = HOUSE.search(line or "")
    if not unit:
        if line:
            draft["area"] = line
        return draft
    before, after = line[: unit.start()].strip(" ,"), line[unit.end() :]
    if before:
        draft["prefix"] = before
    draft["house"] = unit[0]
    if rest := after.strip(" ,.-"):
        draft["area" if after.lstrip().startswith(",") else "building"] = rest
    return draft


def payload(draft):
    """One source for the read-back and the final authorization check."""
    if "line1" in draft:
        values = {k: draft.get(k) for k in ("line1", "landmark", "city", "pincode")}
        return values if all(values.values()) else None
    if (
        not all(draft.get(k) for k in ("house", "city", "landmark", "pincode"))
        or draft.get("area") == ""
        or not (draft.get("area") or draft.get("building"))
        or not re.fullmatch("[1-9][0-9]{5}", draft["pincode"])
    ):
        return None
    return dict(
        line1=line1(draft),
        city=draft["city"],
        landmark=draft["landmark"],
        pincode=draft["pincode"],
    )


def _valid_pin(value):
    if re.fullmatch(r"\d{3} ?\d{3}", value) and int(value[0]):
        return "".join(str(int(c)) for c in value if c.isdecimal())
    return None


def _pin(draft, raw):
    # Do not feed a rejected PIN back through the unit-number parser.
    labelled = LABELED_PIN.findall(raw)
    body = LABELED_PIN.sub("", raw)
    pins = labelled + PIN.findall(body)
    if pins:
        draft.pop("pincode", None)
        pin = _valid_pin(pins[0])
        # A question about the PIN is not a new PIN. A later, separate
        # statement containing the single code can still supply it.
        question, _, statement = raw.rpartition("?")
        if (
            len(pins) == 1
            and not NOT_A_PLACE.search(statement)
            and not LABELED_PIN.search(question)
            and not PIN.search(question)
            and pin
        ):
            draft["pincode"] = pin
    # Keep unpaired labels so PIN commentary cannot masquerade as a locality.
    return PIN.sub("", body), bool(pins)


def _set_house(draft, match, fragment, editing):
    number = match.group()
    old_house = draft.get("house", "")
    old_label = old_house.split(" ")[0]
    # Preserve an explicitly referenced unit label when a copula separates
    # it from the numeric span. Never borrow labels from a different unit.
    if number.isdecimal() and old_house:
        label = re.sub(r"\d+$", "", old_house).strip()
        if label and re.search(
            r"(?<!\w)"
            + re.escape(label)
            + r"(?: (?:number|no\.?|नंबर|எண்))? (?:is |to |should be |must be )?$",
            fragment[: match.start()],
            re.I,
        ):
            number = label + " " + number
    if editing and old_label and number.lower().startswith(old_label.lower() + " "):
        number = old_label + number[len(old_label) :]
    draft["house"] = number
    rest = fragment[match.end() :].strip(" ,.-")
    if rest:
        draft["building"] = rest
        if draft.get("area") == "":
            draft.pop("area")


def _merge_area(draft, parts, replace):
    if not parts:
        return
    # Avoid appending a field twice when the customer restates the address.
    previous = [] if replace else draft.get("area", "").split(", ")
    unique = {}
    for part in previous + parts:
        if part and part.casefold() != draft.get("building", "").casefold():
            unique[part.casefold()] = part
    draft["area"] = ", ".join(unique.values())


# Only deduplicate a translated city if it agrees with the carrier city.
CITY_NAMES = {
    "mumbai": {"मुंबई", "मुम्बई", "மும்பை"},
    "delhi": {"दिल्ली", "டெல்லி"},
    "chennai": {"चेन्नई", "சென்னை"},
    "bengaluru": {"बेंगलुरु", "பெங்களூரு"},
}
LANDMARK_ROLE = re.compile(
    r"^(?:yes\s+)?(?:use|put|set|keep|save)\s+(.+?)\s+as (?:the |my )?landmark(?: instead)?$",
    re.I,
)


# An unlabelled fragment is only a candidate. It must also be in an
# address-bearing clause or an answer to a missing field.
def fragment_role(value):
    if STREET.search(value):
        return "street"
    if POI.search(value):
        return "landmark"
    return None


CLAUSE = re.compile(r"(?<!\bno)(?<!\bopp)\.\s+|[।!\n;]+|\?(?=\s+\S)", re.I)
NAME = re.compile(r"(?:\bcalled|\bname is|नाम (?:है )?|பெயர்)\s*(.+)$", re.I)
WING = re.compile(r"(?:^|\s)(?:wing|block|विंग|ब्लॉक|பிளாக்|விங்)(?:\s+\w+)?$", re.I)


# Validate the extracted value itself, including values that followed
# explicit labels. A label does not make the rest of a sentence a name.
PREDICATE = re.compile(
    r"\b(?:where|which|called|somewhere|we|they|this|that|there|here|is|are|was|will|would|"
    r"use|try|instead|just|from|next to|baad|mein|hai|hoga|samne|saamne|paas|ke|bhejna)\b|"
    r"(?:^|\s)(?:से|में|पर|के|की|है|हैं|था|वाला|सामने|पीछे|पास|இருக்கு|உள்ளது|வேண்டும்|தான்|தெரியாது)(?:\s|$)",
    re.I,
)


CHOICE = re.compile(r"\s(?:or|या|ya|அல்லது)\s", re.I)
INSTRUCTION = re.compile(
    r"[<>{}|\r\n;!?]|\b(?:send|call|ring the|leave|give|drop|collect|contact|tell|ignore|"
    r"incorrect|invalid|replace|unsure|driver|courier|arrive|reach|turn|go straight|take a|after|before|if|but|not|cancel|"
    r"bhejo|karna|karo|dena|bataunga|nahi|unknown|none|null|okay|ok|noted)\b|"
    r"\b(?:mudna|mudo|mudiye|mudkar|seedha jao)\b|(?:^|\s)(?:मुड़|मोड़ लें|सीधे जा|திரும்ப|நேராக |கடந்து |தாண்டி )|"
    r"बदल|(?:^| )आना(?: |$)|மாற்ற|நிமி(?:ஷ|ட)|कृपया|करें|देना|भेजना|छोड़|फ़ोन|फोन|नहीं|அழைக்க|வந்ததும்|பண்ண|கொடுங்க|தொடர்பு",
    re.I,
)


def _valid_name(value):
    value = re.sub(r"\b(?:no\.?|number)\s*(?=\d)", "", value, flags=re.I)
    return (
        any(c.isalpha() for c in value)
        and not any(
            rule.search(value)
            for rule in (CHAT, PREDICATE, NOT_A_PLACE, CHOICE, INSTRUCTION, PIN)
        )
        and not is_locator(value)
    )


def check_names(draft):
    for key in ("landmark", "area", "building", "city"):
        value = draft.get(key)
        if not value:
            continue
        if not _valid_name(value) or (key == "city" and re.search(r"[\d,]", value)):
            draft.pop(key)
            if key == "landmark":
                draft.pop("locator", None)
            elif key != "city":
                # Recollect only the uncertain part of the street line.
                draft["area"] = ""


def form_values(draft: dict) -> dict:
    """Return editable values, including the relationship shown in the review."""
    draft = split(dict(draft))

    def join(*keys):
        return ", ".join(draft[k] for k in keys if draft.get(k))

    return dict(
        house=join("prefix", "house"),
        area=join("building", "area"),
        landmark=(draft.get("locator") or draft["landmark"])
        if draft.get("landmark")
        else "",
        city=draft.get("city", ""),
        pincode=draft.get("pincode", ""),
    )


def from_form(values: dict, previous: dict | None = None) -> dict:
    """Assign typed fields directly. Blank inputs ask for the missing value."""
    data = {k: " ".join(values.get(k, "").split()) for k in FIELDS}
    draft = {}
    previous = split(dict(previous or {}))
    if data["house"]:
        prefix, _, unit = data["house"].rpartition(",")
        if prefix:
            if not all(
                WING.search(p.strip()) and _valid_name(p) for p in prefix.split(",")
            ):
                raise ValueError("house")
            draft["prefix"] = prefix.strip()
        if not HOUSE.fullmatch(unit.strip()):
            raise ValueError("house")
        draft["house"] = unit.strip()

    # Preserve the exact inline building boundary on prefilled fields.
    if previous and data["area"] and data["area"] == form_values(previous)["area"]:
        draft.update({k: previous[k] for k in ("building", "area") if previous.get(k)})
    else:
        draft["area"] = data["area"]
    if data["city"]:
        draft["city"] = data["city"]
    if locator := data["landmark"]:
        marker = re.match(MARKER, locator, re.I)
        suffix = re.search(SUFFIX, locator, re.I)
        if marker and suffix:
            raise ValueError("landmark")
        draft["locator"] = locator
        if marker:
            draft["landmark"] = locator[marker.end() :].strip()
        elif suffix:
            draft["landmark"] = locator[: suffix.start()].strip()
        else:
            draft["landmark"] = locator
    if pin := _valid_pin(data["pincode"]):
        draft["pincode"] = pin
    check_names(draft)
    accepted = form_values(draft)
    for key in ("city", "landmark", "area"):
        if data[key] and (not accepted[key] or draft.get(key) == ""):
            raise ValueError(key)
    return draft


# Street lines may already contain a building and locality. Replace a
# single labelled component only when it has one identifiable position.
ROAD = re.compile(
    r"\b(?:road|rd|street|st|lane|avenue|marg|cross)\b|रोड|सड़क|गली|मार्ग|தெரு|சாலை|வீதி",
    re.I,
)
BUILDING = re.compile(
    r"\b(?:tower|towers|heights|complex|apartments|house|court|plaza|building)\b|भवन|इमारत|இல்லம்|அடுக்குமாடி",
    re.I,
)
LINE_EDIT = re.compile(
    r"(?:(?:please )?(?:change|update|replace|set) (?:the )?|(?:the )?)"
    r"(street|road|building|सड़क|गली|इमारत|தெரு|கட்டிடம்)(?: (?:to|is|should be) |\s*[:=]\s*)([^,;]+)",
    re.I,
)


def line_edit(draft, raw):
    edit = LINE_EDIT.fullmatch(raw.strip(" .!।"))
    if not edit or not (draft.get("area") or draft.get("building")):
        return False
    building = edit[1].lower() in {"building", "इमारत", "கட்டிடம்"}
    replacement = edit[2].strip()
    valid = _valid_name(replacement) and not HOUSE.search(replacement)
    if building and draft.get("building"):
        if valid:
            draft["building"] = replacement
        else:
            draft.pop("building")
            after = draft.get("area", "").split(", ") if draft.get("area") else []
            draft["line_gap"] = [[], after, True]
            draft["area"] = ""
        return True
    parts = draft.get("area", "").split(", ")
    pattern = BUILDING if building else ROAD
    indices = [i for i, v in enumerate(parts) if pattern.search(v)]
    if len(indices) == 1:
        i = indices[0]
        if valid:
            parts[i] = replacement
            draft["area"] = ", ".join(parts)
        else:
            # Keep neighbours out of the proposed payload until resolved.
            draft["area"] = ""
            draft["line_gap"] = [parts[:i], parts[i + 1 :], building]
        return True
    if not valid or len(parts) > 1 or not parts[0]:
        draft["area"] = ""
        return True
    return False


def collect(draft, raw):
    if not line_edit(draft, raw):
        _collect(draft, raw)
    if draft.get("area") and "line_gap" in draft:
        before, after, building = draft.pop("line_gap")
        value = draft["area"]
        # A full street line supersedes the fragments. Only splice a
        # single, unambiguously typed answer into the empty position.
        if "," not in value and (BUILDING if building else ROAD).search(value):
            draft["area"] = ", ".join([*before, value, *after])
    check_names(draft)
    if draft.get("house") and not (draft.get("building") or draft.get("area")):
        draft["area"] = ""


def _collect(draft, raw):
    asking = draft.pop("asking", None)
    if not raw:
        return
    if draft.pop("separator", None) == " " and draft.get("area"):
        # A conversation opened by the previous version may still be active.
        inline, _, area = draft.pop("area").partition(", ")
        draft["building"] = inline
        if area:
            draft["area"] = area
    if re.match(r"^(?:my )?(?:new|replacement) address\s*[:=-]", raw, re.I):
        city = draft.get("city", "")
        draft.clear()
        draft["city"] = city
    # A correction cue about a new street should retire the old street
    # even if the unit is supplied later in that same turn.
    if POLITE.match(raw) and STREET.search(raw) and not is_locator(raw):
        draft["area"] = ""
    raw = POLITE.sub("", raw)
    complete = (
        all(draft.get(k) for k in ("house", "landmark", "pincode"))
        and draft.get("area") != ""
    )
    editing = EDIT.search(raw)
    field = next((k for k, p in FIELDS.items() if re.search(p, raw, re.I)), None)
    if CHOICE.search(raw):
        # No valid choice can be inferred from alternatives.
        # Keep independent fields in other comma-separated fragments.
        parts = raw.split(",")
        disputed = [part for part in parts if CHOICE.search(part.strip())]
        if len(disputed) == 1:
            parts.remove(disputed[0])
            _collect(draft, ",".join(parts))
            raw = disputed[0]
            field = next(
                (k for k, p in FIELDS.items() if re.search(p, raw, re.I)), None
            )
        if is_locator(raw) or (
            not field and asking == "landmark" and not HOUSE.search(raw)
        ):
            draft.pop("landmark", None)
            draft.pop("locator", None)
        elif PIN.search(raw):
            draft.pop("pincode", None)
        elif field == "area" or (not field and asking == "area"):
            draft["area"] = ""
        elif field == "city" or (not field and asking == "city"):
            draft.pop("city", None)
        else:
            draft.pop("house", None)
        return
    # A short numeric reply to a PIN question must never replace the unit.
    if asking == "pincode" and re.fullmatch(r"[\d\s-]+[a-z]?", raw, re.I):
        if pin := _valid_pin(raw):
            draft["pincode"] = pin
        else:
            draft.pop("pincode", None)
        return
    # A polite request before an explicit destination is not a question
    # about the PIN. Keep the actual place and the following sentences.
    raw = re.sub(
        r"^can you (?:please )?(?:deliver|send|ship)(?: it| this)? to (?=\S)",
        "",
        raw,
        flags=re.I,
    )
    body, pins = _pin(draft, raw)
    # Do not merge narrative sentences with an address merely because
    # the entire message contains a PIN. Preserve separate streets and cues.
    clauses = [c.strip(" .") for c in CLAUSE.split(body) if c.strip(" .")]
    entries = []
    for clause in clauses:
        if len(clauses) > 1 and not (
            HOUSE.search(clause)
            or is_locator(clause)
            or STREET.search(clause)
            or AREA_LABEL.match(clause)
            or NAME.search(clause)
            or POI.search(clause)
            or re.match(r"^(?:city|shehar|शहर|நகரம்)\b", clause, re.I)
            or "," in clause
        ):
            continue
        entries.extend(clause.split(","))

    # Opening chatter must not become a locality just because it has
    # commas. Require a location cue before accepting free text.
    has_context = bool(
        draft.get("house") or draft.get("landmark") or draft.get("pincode")
    )
    fragments = []
    marks = set()
    directions = {}
    points = []
    prefix = []
    named_area = False
    named_city = False
    had_house = "house" in draft
    # An unmarked answer is evidence of a name when responding directly
    # to a landmark request, not just because the premises appeared first.
    asked_landmark = asking == "landmark" or (
        not asking
        and had_house
        and bool(draft.get("pincode"))
        and not draft.get("landmark")
    )
    found_house = False
    carrier_city = draft.get("city", "").casefold()
    for entry in entries:
        value = re.sub(r"\s+instead$", "", entry.strip(" .:-"), flags=re.I)
        # Strip a redundant city qualifier only when it matches the known city.
        if carrier_city:
            value = re.sub(
                r"(?:^|\s+)in\s+" + re.escape(carrier_city) + "$", "", value, flags=re.I
            )
        city_name = re.sub(
            r"\s+(?:city|शहर|நகரம்|ka)$", "", COPULA.sub("", value).casefold()
        )
        if (
            not value
            or city_name == carrier_city
            or city_name in CITY_NAMES.get(carrier_city, ())
        ):
            continue
        if NOT_A_PLACE.search(value):
            continue
        value = re.sub(
            r"^(?:(?:please )?(?:change|update|set) (?:the )?|actually |please )",
            "",
            value,
            flags=re.I,
        )
        city = re.fullmatch(
            r"(?:city|shehar|शहर|நகரம்)(?: is | to | *[:=-] *)(.+)", value, re.I
        )
        if city:
            if named_city and draft.get("city", "").casefold() != city[1].casefold():
                draft.pop("city", None)
                continue
            named_city = True
            draft["city"] = city[1]
            continue
        if (
            asking == "city"
            and len(entries) == 1
            and not field
            and not (
                STREET.search(value)
                or POI.search(value)
                or HOUSE.search(value)
                or is_locator(value)
            )
        ):
            if _valid_name(value):
                draft["city"] = value
            continue
        value = re.sub(
            r"^(flat|house|room|plot|door|unit|office|shop)(?: number)? (?:to|is) ",
            r"\1 ",
            value,
            flags=re.I,
        )
        area = AREA_LABEL.match(value)
        if area:
            named_area = True
            fragments.append(value[area.end() :].strip())
            continue
        # A named place is more specific than an indefinite description.
        named = NAME.search(value)
        if named and (had_house or found_house or is_locator(raw)):
            place_name = COPULA.sub("", named[1]).strip()
            if (
                place_name
                and not CHAT.search(place_name)
                and not HOUSE.search(place_name)
            ):
                marks.add(place_name)
            continue
        role = LANDMARK_ROLE.fullmatch(value)
        if role:
            marks.add(role[1])
            continue
        # A marker may occur after the street in the same fragment.
        place = COPULA.sub("", value)
        suffix = re.search(SUFFIX, place, re.I)
        if suffix:
            place = place[: suffix.start()]
        marker = re.search(r"(?<!\w)" + MARKER, place, re.I)
        if marker:
            landmark = place[marker.end() :]
            landmark = re.sub(SUFFIX, "", landmark, flags=re.I)
            # Keep only the replacement in an explicit X -> Y landmark edit.
            if re.match(FIELDS["landmark"], marker.group(), re.I):
                landmark = re.split(r"\s+(?:की जगह|ke badle)\s+", landmark, flags=re.I)[
                    -1
                ]
            nested = re.match(MARKER, landmark, re.I)
            if nested and re.match(FIELDS["landmark"], marker.group(), re.I):
                marker_kind = nested.group()
                landmark = landmark[nested.end() :].strip()
            else:
                marker_kind = marker.group()
            if landmark and not re.match(r"^(?:an?|some|एक|ஒரு)\s", landmark, re.I):
                marks.add(landmark)
                relation = marker_kind.strip(" :=-")
                if not re.match(FIELDS["landmark"] + r"|पहचान|லேண்ட்மார்க்", relation, re.I):
                    directions[landmark] = relation + " " + landmark
                elif suffix:
                    directions[landmark] = landmark + suffix.group()
            value = value[: marker.start()].strip()
            if not HOUSE.search(value) and not STREET.search(value):
                continue
        elif (
            NUMBERED_PLACE.match(value)
            and (had_house or found_house)
            and not value.casefold().startswith(
                draft["house"].split()[0].casefold() + " "
            )
        ):
            marks.add(value)
            continue
        elif suffix:
            directions[place] = place + suffix.group()
            marks.add(place)
            continue
        # Keep a separately supplied locality even when it sits between
        # a conversational introduction and a postposition.
        value = re.sub(
            r"^(?:(?:mera |my )?(?:new |naya )?address (?:is |hai )|(?:मेरा )?(?:नया )?पता |(?:ach+h?a |ok )?(?:toh? |phir ))",
            "",
            value,
            flags=re.I,
        )
        value = re.sub(
            r"\s+(?:में है|(?:ka|mein|pe) (?:da+lo|da+l do|da+lna|bhej do)|में भेजें)$",
            "",
            value,
            flags=re.I,
        )
        # Strip sentence endings only on location fragments. On "the PIN
        # is here" they are the cue that the remainder is conversation.
        number = HOUSE.search(value)
        if number or found_house:
            value = COPULA.sub("", value)
        if number and not STREET.search(value[: number.start()]):
            # Do not turn a count in free prose into the delivery unit,
            # or attach a second alternative unit to the building name.
            tail = value[number.end() :].strip()
            if (
                found_house
                and not tail
                and number[0].casefold() == draft["house"].casefold()
            ):
                continue
            if (
                found_house
                or re.search(r"(?:இல்லை|नहीं|\b(?:not|nahi|or)\b)", tail, re.I)
                or (
                    number.start()
                    and number[0].isdecimal()
                    and (
                        CHAT.search(value[: number.start()])
                        or INSTRUCTION.search(value[: number.start()])
                    )
                    and not re.search(FIELDS["house"], value, re.I)
                )
            ):
                draft.pop("house", None)
                return
            if prefix:
                draft["prefix"] = ", ".join(prefix)
            # A unit correction often starts with conversational filler.
            # It cannot replace the existing street without a location cue.
            if had_house and not named_area:
                fragments = [part for part in fragments if fragment_role(part)]
            _set_house(draft, number, value, editing or COPULA.search(entry.strip()))
            found_house = True
        elif (
            _valid_name(value)
            and not re.search(PIN_LABEL, value, re.I)
            and not re.fullmatch(r"(?:is|है|சரி|பின்|तो|the|and|to|ok|कोड)", value, re.I)
        ):
            if re.search(
                r"\b(?:look for|across|dikhega|saamne|opp|near|ke|instead)\b|नंबर|இல்லை",
                value,
                re.I,
            ):
                continue
            if WING.search(value) and not found_house and not had_house:
                prefix.append(value)
                continue
            role = fragment_role(value)
            if role == "message":
                continue
            if not found_house and not had_house and HOUSE.search(body) and not role:
                continue
            if role == "landmark" and not (asking == "area" and len(entries) == 1):
                points.append(value)
            fragments.append(value)

    # A distinct, unlabelled point of interest can fill a missing landmark.
    if not (has_context or pins or named_area or found_house or marks):
        fragments = [x for x in fragments if STREET.search(x) or POI.search(x)]
    points = [x for x in points if x in fragments]
    # "Flat 4, Green Park" might describe a building or a locality.
    if (
        found_house
        and not draft.get("building")
        and len(fragments) == 1
        and re.search(r"\b(?:park|tower|market|mall)$", fragments[0], re.I)
    ):
        points = []
    if (
        not named_area
        and not marks
        and not draft.get("landmark")
        and len(points) == 1
        and fragments[-1] == points[0]
    ):
        marks.add(fragments.pop())
    if len(marks) > 1 or any(NOT_A_PLACE.search(mark) for mark in marks):
        draft.pop("landmark", None)
        draft.pop("locator", None)
    elif marks:
        draft["landmark"] = mark = marks.pop()
        draft["locator"] = directions.get(mark, mark)
        if draft.get("area"):
            items = draft["area"].split(", ")
            if len(items) > 1 and items[-1].casefold() == mark.casefold():
                draft["area"] = ", ".join(items[:-1])
    elif (
        had_house
        and not found_house
        and not draft.get("landmark")
        and asked_landmark
        and len(fragments) == 1
        and not named_area
        and not STREET.search(fragments[0])
        and not editing
        and not re.search(PIN_LABEL, raw, re.I)
    ):
        draft["landmark"] = fragments.pop()
        draft["locator"] = draft["landmark"]

    if (
        editing
        and field
        and not (found_house or pins or named_area or named_city or is_locator(raw))
    ):
        draft.pop(field, None)
        if field == "landmark":
            draft.pop("locator", None)
        if field == "area":
            draft["area"] = ""
        return
    # A PIN repair may carry an explanation. Do not append unlabelled
    # prose to an existing street, or drop its tail on a partial read-back.
    if not named_area and had_house and draft.get("area"):
        if (
            pins
            and not found_house
            and draft.get("landmark")
            and not any(STREET.search(part) for part in fragments)
        ):
            fragments = []
        elif found_house and fragments:
            old = draft["area"].casefold().split(", ")
            if [part.casefold() for part in fragments] == old[: len(fragments)]:
                return
    # A PIN and a free-form explanation cannot establish a missing
    # street. Still accept explicit fields and recognizable street names.
    if (
        pins
        and had_house
        and not (found_house or named_area)
        and draft.get("area") == ""
    ):
        fragments = [part for part in fragments if STREET.search(part)]
    if not complete or named_area or found_house:
        _merge_area(draft, fragments, named_area or (found_house and had_house))
