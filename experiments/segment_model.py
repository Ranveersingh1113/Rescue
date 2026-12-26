"""Offline comparison only. Classify unlabelled fragments locally, never generate text."""

import address_fields
import semantic

# Invented independently of the dialogue scripts. No real locations needed.
EXAMPLES = {
    "street": [
        "Hawk Passage",
        "Daffodil Palace",
        "Middle River",
        "Summit Plaza",
        "Harbor Ridge West",
        "Ocean Lane",
        "Mangal Society",
        "Swarn Chowk",
        "कुंज मार्ग",
        "लाल सदन",
        "नया विहार",
        "मोर नगर पश्चिम",
        "முத்து நகர்",
        "வெள்ளி தெரு",
        "கதிர் இல்லம்",
        "பெரிய மேடு",
    ],
    "landmark": [
        "Coral Supermarket",
        "Oriole Nursing Home",
        "Breeze Sandwich Shop",
        "Hillside Cinema",
        "Lotus Tea Stall",
        "Star Optician",
        "Banyan Vidya Mandir",
        "नीला भोजनालय",
        "विजय दवाखाना",
        "शिव स्टेशनरी",
        "पुष्प डाकघर",
        "வெற்றி சினிமா",
        "தாமரை உணவகம்",
        "கமல் மருந்தகம்",
    ],
    "message": [
        "Could you send someone here",
        "There was a mistake",
        "Let me tell you",
        "Use the new one",
        "This is where I stay",
        "abhi dekha tha",
        "vahan mat jaana",
        "idhar aa jao",
        "बस एक पल",
        "वहाँ आइए",
        "वो गलत लिखा था",
        "சொல்கிறேன்",
        "இங்கே வரவும்",
        "அந்த இடம் இல்லை",
        "பார்த்துவிட்டு வரேன்",
    ],
}


def install():
    encoder = semantic.load()
    np = encoder.np
    x = np.stack([encoder.encode(t) for group in EXAMPLES.values() for t in group])
    y = np.repeat(np.eye(len(EXAMPLES)), [len(g) for g in EXAMPLES.values()], axis=0)
    center = x.mean(axis=0)
    x -= center
    weights = x.T @ np.linalg.solve(x @ x.T + 0.1 * np.eye(len(x)), y)

    def classify(fragment):
        scores = (encoder.encode(fragment) - center) @ weights
        second, best = scores.argsort()[-2:]
        if scores[best] - scores[second] < 0.12:
            return None
        return list(EXAMPLES)[best]

    address_fields.fragment_role = classify
