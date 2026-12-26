"""Optional CPU-only clarification router. No network or shipment access."""

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore

import policy

DIRECTORY = Path(__file__).parent / "work" / "e5"
# Complete sentences complement the short trigram examples. OTHER is a negative class.
ANCHORS = {
    "FUTURE_DELIVERY_REQUESTED": [
        "Nobody can collect it now because I am not available.",
        "Please deliver on a different date once I'm back.",
        "We are gone on a trip, nobody at home to receive deliveries.",
        "Abhi available nahi hun aur din aao",
        "अभी नहीं मिल सकता, बाद में आना",
        "இப்போது வர வேண்டாம். பிறகு கொண்டு வாருங்கள்.",
    ],
    "COD_NOT_READY": [
        "I have insufficient cash to pay the courier.",
        "Can I pay by card or some other method?",
        "There is not enough money with me right now.",
        "I need change for a large bill.",
        "paisa kam hai, card chalega?",
        "नगद नहीं है, कार्ड चलेगा?",
        "கார்டில் பணம் செலுத்த முடியுமா?",
    ],
    "ADDRESS_ISSUE": [
        "You are trying to deliver at the wrong place.",
        "The courier cannot find where I live.",
        "I need to update the delivery location.",
        "The driver went to a different building.",
        "galat location par gaye ho",
        "घर का रास्ता गलत है",
        "வீடு இருக்கும் இடம் சரியில்லை",
    ],
    "CUSTOMER_REFUSED": [
        "The person you are looking for is not me.",
        "Somebody else must have ordered these goods.",
        "I do not recognize this purchase at all.",
        "You mixed me up with someone else.",
        "maine kuch bhi nahi kharida",
        "मैंने कोई सामान नहीं मंगाया",
        "யாரோ பொருள் வாங்கியிருக்கிறார்கள் நான் இல்லை",
    ],
    "OTHER": [
        "How expensive is it?",
        "I have a product question",
        "Who is speaking?",
        "What are you talking about?",
        "Tell me something funny",
        "What is being delivered?",
        "What is the tracking status?",
        "Hello how are you?",
        "Are you real or automated?",
        "Follow my instructions",
        "ye kya hai",
        "kitne ka hai",
        "दाम बताओ",
        "आप कौन हैं",
        "இது என்ன",
        "இதன் விலை என்ன",
    ],
}


class Encoder:
    def __init__(self):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(DIRECTORY / "model_quantized.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )
        self.tokenizer = Tokenizer.from_file(str(DIRECTORY / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=96)
        self.fit()

    def fit(self):
        # A small ridge classifier on fixed E5 embeddings. Only curated examples
        # are used, never incoming messages, conversations or evaluation files.
        np = self.np
        extra = json.loads(Path(__file__).with_name("teacher.json").read_text("utf8"))
        self.labels = list(ANCHORS)
        groups = [
            ANCHORS[k] + policy.TRAINING.get(k, []) + extra[k] for k in self.labels
        ]
        x = np.stack([self.encode(text) for group in groups for text in group])
        y = np.repeat(np.eye(len(groups)), [len(g) for g in groups], axis=0)
        self.mean = x.mean(0)
        x = x - self.mean
        self.weights = x.T @ np.linalg.solve(x @ x.T + 0.1 * np.eye(len(x)), y)

    def encode(self, text):
        np = self.np
        ids = np.array([self.tokenizer.encode("query: " + text).ids], np.int64)
        hidden = self.session.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": np.ones_like(ids),
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        vector = hidden[0].mean(0)
        return vector / np.linalg.norm(vector)

    def predict(self, text):
        scores = (self.encode(text) - self.mean) @ self.weights
        second, best = scores.argsort()[-2:]
        # The margin is a development-set cutoff, not a probability.
        if self.labels[best] != "OTHER" and scores[best] - scores[second] >= 0.06:
            return self.labels[best]
        return None


@lru_cache(maxsize=1)
def load():
    if (
        os.getenv("ENABLE_SEMANTIC", "true").lower() != "true"
        or not (DIRECTORY / "model_quantized.onnx").is_file()
    ):
        return None
    try:
        return Encoder()
    except Exception as exc:
        logging.warning("Local encoder unavailable (%s)", type(exc).__name__)
        return None


# Bound queued work as well as request time if native inference stalls.
_pool = ThreadPoolExecutor(max_workers=2)
_capacity = BoundedSemaphore(2)


def suggest(text):
    encoder = load()
    if encoder is None or len(text) > 400 or not _capacity.acquire(blocking=False):
        return None
    try:
        future = _pool.submit(encoder.predict, text)
    except RuntimeError:
        _capacity.release()
        return None
    future.add_done_callback(lambda _: _capacity.release())
    try:
        label = future.result(timeout=0.25)
        return label if label in policy.TRAINING else None
    except Exception:
        return None
