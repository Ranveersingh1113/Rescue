"""Lab-only B: local retrieval -> ordered representative sentences -> enum."""

import re
import json
import policy
import semantic
import hashlib
from pathlib import Path

BANK = tuple(
    s for k, v in semantic.ANCHORS.items() for s in v + policy.TRAINING.get(k, [])
)
SYSTEM = "These are three synthetic example phrases closest in meaning to a private delivery reply, strongest first. Classify the likely clarification. A unavailable or different time, B cash or payment issue, C directions or relocation, D doubtful ownership, E unrelated or conflicting. Prefer agreement; choose E when unclear."

LABELS = dict(
    A="FUTURE_DELIVERY_REQUESTED",
    B="COD_NOT_READY",
    C="ADDRESS_ISSUE",
    D="CUSTOMER_REFUSED",
)


def messages(examples):
    assert len(examples) == 3 and all(x in BANK for x in examples)
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "\n".join(examples)},
    ]


def parse(value):
    try:
        obj = json.loads(value)
        if (
            type(obj) is dict
            and set(obj) == {"route"}
            and type(obj["route"]) is str
            and obj["route"] in list("ABCDE")
        ):
            return obj["route"]
    except (ValueError, TypeError):
        pass
    return None


def project(text):
    if len(text) > 200 or re.search(
        r"[\d@:/<>]|address|lane|building|street|bank|pin|near|landmark|phone|number|payment id|नाम|पता|முகவரி|ignore|instructions|otp",
        text,
        re.I,
    ):
        return None
    e = semantic.load()
    if not e:
        return None
    scores = e.np.concatenate(list(e.examples.values())) @ e.encode(text)
    ids = scores.argsort()[-3:][::-1]
    if scores[ids[0]] < 0.8:
        return None
    return tuple(BANK[i] for i in ids)


def digest(examples):
    return hashlib.sha256("\n".join(examples).encode("utf8")).hexdigest()


def restore(model):
    """Restore the pre-trial E5. Replay only public prototype digests, never paid calls."""

    class Original(semantic.Encoder):
        def fit(self):
            self.examples = {
                k: self.np.stack(
                    [self.encode(s) for s in v + policy.TRAINING.get(k, [])]
                )
                for k, v in semantic.ANCHORS.items()
            }

        def predict(self, text):
            x = self.encode(text)
            scores = [
                (sum(sorted(matrix @ x, reverse=True)[:3]) / 3, k)
                for k, matrix in self.examples.items()
            ]
            (best, key), (second, _), *_ = sorted(scores, reverse=True)
            if key != "OTHER" and best >= 0.82 and best - second >= 0.01:
                return key
            return None

    semantic.Encoder = Original
    if model == "original":
        return
    answers = json.loads(Path(__file__).with_name("routes.json").read_text("utf8"))
    lexical = policy.suggest
    local = semantic.suggest

    def delegated(text):
        a, b = lexical(text), local(text)
        if a and a == b:
            return a
        examples = project(text)
        if examples:
            tag = answers.get(digest(examples))
            if tag in LABELS:
                return LABELS[tag]
        return a or b

    policy.suggest = delegated
    semantic.suggest = lambda _: None
