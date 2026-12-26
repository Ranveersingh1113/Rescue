"""Experimental veto on a provisional landmark. Offline only, never authorizes."""

import json
from pathlib import Path

import address_fields
import semantic


def train(arm):
    if arm not in ("standard", "conversation"):
        raise ValueError("Unknown teacher")
    bank = json.loads(Path(__file__).with_name("sarvam_bank.json").read_text("utf8"))[
        arm
    ]
    encoder = semantic.load()
    if encoder is None:
        raise RuntimeError("Run the local E5 setup first")
    np = encoder.np
    samples = [
        (text, float(category == "instructions"))
        for row in bank
        for category, group in row["examples"].items()
        for text in group
    ]
    x = np.stack([encoder.encode(text) for text, _ in samples])
    y = np.array([label for _, label in samples])
    mean = x.mean(axis=0)
    x -= mean
    # Same centered ridge and penalty as the existing CPU intent classifier.
    weights = x.T @ np.linalg.solve(x @ x.T + 0.1 * np.eye(len(y)), y - y.mean())

    def instruction(text):
        return float((encoder.encode(text) - mean) @ weights + y.mean()) > 0.5

    return instruction


def guard(check, instruction):
    def validate(draft):
        check(draft)
        mark = draft.get("landmark")
        # A veto forces a new answer to the existing landmark question.
        if mark and instruction(mark):
            draft.pop("landmark", None)
            draft.pop("locator", None)

    return validate


def install(arm):
    address_fields.check_names = guard(address_fields.check_names, train(arm))
