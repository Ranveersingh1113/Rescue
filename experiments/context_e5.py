"""Offline interpretation experiment. No provider, field extraction, or authority."""

from functools import lru_cache
import semantic

# Synthetic intent anchors authored separately from the comparison scripts.
EXAMPLES = {
    "confirm": (
        "I approve. Please proceed.",
        "Yes that is correct.",
        "Yes",
        "Ji haan yeh bilkul sahi hai",
        "confirm kar dijiye",
        "Haan",
        "जी हाँ बिल्कुल सही है",
        "पक्का कर दो",
        "हाँ",
        "ஆம் சரிதான்",
        "உறுதி செய்யலாம்",
        "ஆமாம்",
    ),
    "correct": (
        "Change one detail first",
        "That is wrong, replace the value",
        "Instead use a different one",
        "Woh galat hai dusra chahiye",
        "badal do",
        "गलत है इसे बदलें",
        "एक सुधार है",
        "அதை மாற்றவும்",
        "ஒரு திருத்தம்",
    ),
    "reject": (
        "No",
        "Do not proceed",
        "I disagree",
        "Nahi mat karo",
        "nahi chahiye",
        "नहीं",
        "ऐसा मत करो",
        "இல்லை",
        "வேண்டாம்",
    ),
    "question": (
        "How would that work?",
        "What did you say?",
        "Can I ask something?",
        "kya matlab hai?",
        "kab hoga?",
        "इसके बाद क्या होगा?",
        "कैसे?",
        "எப்போது?",
        "எப்படி செய்வது?",
    ),
    "defer": (
        "Wait a moment",
        "I will get back to you",
        "Need time to check",
        "ruk jao",
        "baad mein bataunga",
        "थोड़ा समय चाहिए",
        "बाद में बताऊंगा",
        "கொஞ்சம் பொறுங்கள்",
        "பிறகு சொல்கிறேன்",
    ),
    "ambiguous": (
        "OK",
        "Maybe",
        "I don't know",
        "Only if possible",
        "Thanks",
        "shayad",
        "pata nahi",
        "शायद",
        "पता नहीं",
        "சந்தேகம்",
        "தெரியவில்லை",
    ),
}
CONTEXT = {
    "address_update": "Use the reviewed delivery address",
    "reattempt": "Schedule the selected date and time",
    "prepaid": "Switch to prepaid and send the payment link",
    "rto": "Return the parcel to sender",
}


@lru_cache(maxsize=4)
def fit(action):
    # Same frozen local encoder and centered ridge method as the topic router.
    encoder = semantic.load()
    np = encoder.np
    context = CONTEXT[action] + "? "
    samples = [(k, t) for k, group in EXAMPLES.items() for t in group]
    for kind, description in CONTEXT.items():
        samples.append(("confirm" if kind == action else "correct", description))
    x = np.stack([encoder.encode(context + t.lower()) for _, t in samples])
    y = np.eye(len(EXAMPLES))[[list(EXAMPLES).index(k) for k, _ in samples]]
    mean = x.mean(0)
    x = x - mean
    weights = x.T @ np.linalg.solve(x @ x.T + 0.1 * np.eye(len(x)), y)
    return mean, weights


def predict(s, prior, today):
    action = prior["action"]
    mean, weights = fit(action)
    vector = semantic.load().encode(CONTEXT[action] + "? " + s)
    scores = (vector - mean) @ weights
    return list(EXAMPLES)[scores.argmax()]
