"""Local character trigram nearest-neighbour model. Predictions can only ask questions."""

import json
import os
import math
from pathlib import Path
import unicodedata

PROFILES = (
    json.loads(Path(os.environ["BRAND_CONFIG"]).read_text(encoding="utf-8"))
    if os.getenv("BRAND_CONFIG")
    else {}
)

TRAINING = {
    "COD_NOT_READY": [
        "I forgot my wallet at home",
        "I don't have enough money",
        "I ran out of cash",
        "cash nahi hai abhi",
        "paisa nahi hai",
        "पैसे नहीं हैं",
        "நான் பணம் மறந்துவிட்டேன்",
        "கையில் பணம் இல்லை",
        "cash shortage",
        "no change for my notes",
        "I only have a card",
        "not carrying cash",
        "khulle paise",
        "chhutta nahi hai",
        "छुट्टे पैसे",
        "नकद नहीं",
        "சில்லறை இல்லை",
        "ரொக்கம் இல்லை",
    ],
    "FUTURE_DELIVERY_REQUESTED": [
        "please try another time",
        "nobody is home",
        "I am away on holiday",
        "get it to me later",
        "ghar pe koi nahi",
        "baad mein aana",
        "घर पर कोई नहीं",
        "बाद में आना",
        "ஊரில் இல்லை",
        "வீட்டில் இல்லை",
        "travelling for work",
        "out of town",
        "unavailable until later",
        "out of station",
        "office is closed",
        "abhi bahar",
        "शहर से बाहर",
        "ताला लगा है",
        "வெளியூரில்",
        "யாரும் இல்லை",
    ],
    "ADDRESS_ISSUE": [
        "different entrance to the building",
        "the location is incorrect",
        "I moved to another apartment",
        "galat jagah",
        "ghar badal gaya",
        "घर बदल गया",
        "गलत जगह",
        "வீடு மாறிவிட்டது",
        "தவறான இடம்",
        "wrong gate",
        "wrong street",
        "back entrance",
        "different location",
        "galat rasta",
        "galat gate",
        "दूसरी तरफ",
        "गलत गली",
        "தவறான தெரு",
        "வாசல் மாறி",
    ],
    "CUSTOMER_REFUSED": [
        "I have no idea who bought this",
        "this package isn't mine",
        "wrong recipient",
        "mera parcel nahi",
        "ये मेरा नहीं",
        "இது என்னுடையது இல்லை",
        "someone else's order",
        "I bought nothing",
        "another customer",
        "kisi aur ka",
        "kuch nahi mangaya",
        "किसी और का",
        "दूसरे का पार्सल",
        "வேறு நபர்",
        "நான் வாங்கவில்லை",
    ],
}


def grams(s):
    x = " ".join(unicodedata.normalize("NFKC", s).lower().split())
    return {x[i : i + 3] for i in range(len(x) - 2)}


EXAMPLES = [(label, grams(s)) for label, samples in TRAINING.items() for s in samples]


def suggest(text):
    query = grams(text)
    if len(query) < 5:
        return None
    scores = {}
    for label, example in EXAMPLES:
        sim = len(query & example) / math.sqrt(len(query) * len(example))
        scores[label] = max(scores.get(label, 0), sim)
    best, second, *_ = sorted(scores, key=scores.get, reverse=True)
    if scores[best] >= 0.35 and scores[best] - scores[second] >= 0.1:
        return best
    return None


def allowed(profile, state, action):
    if "languages" in profile and state.get("lang") not in profile["languages"]:
        return False
    intended = state.get("proposal", {}).get("action", action)
    return (
        intended not in {"address_update", "reattempt", "rto", "prepaid"}
        or "actions" not in profile
        or intended in profile["actions"]
    )
