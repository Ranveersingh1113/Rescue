"""Paired synthetic evaluation via the two real competition endpoints.

No labels, goals, future turns or fixtures enter the conversation engine.
"""

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "work/.context-base"
if __name__ == "__main__" and "--before" in sys.argv:
    sys.path.insert(0, str(BASE))

from experiments import multiturn as mt  # noqa: E402
from tests.test_app import Sandbox, start, send  # noqa: E402

app = mt.app
D = app.dialogue
CLOCK = datetime(2026, 12, 14, 9, tzinfo=app.IST)
SPLITS = {
    "release": "c043155c3813527bdf35489eea4ee835e277ce23cf62a83397a57b19edde56c6",
    "comparison": "d9f4d6596609d28ff6780bc5ef70ec38e3b9f94c4a67fd4b7c080ff2df476d2e",
    "holdout": "0eebfb939bd11b47c894140313d35cd40752733857a62153fd8e633345e19bf1",
}
ACTIONS = {
    "address": ("ADDRESS_ISSUE", "address_update"),
    "prepaid": ("COD_NOT_READY", "prepaid"),
    "return": ("CUSTOMER_REFUSED", "rto"),
    "booking": ("FUTURE_DELIVERY_REQUESTED", "reattempt"),
}


class Carrier(Sandbox):
    def lookup(self, awb):
        event = super().lookup(awb)
        event["reason_code"] = self.reason
        event["customer"]["preferred_language"] = self.lang
        return event

    def serviceable(self, pin):
        return pin in ("400013", "400001")


def scripts(split):
    content = (
        (ROOT / "experiments" / f"context_{split}.json")
        .read_bytes()
        .replace(b"\r\n", b"\n")
    )
    assert sha256(content).hexdigest() == SPLITS[split]
    rows = json.loads(content)
    assert Counter(row["lang"] for row in rows) == dict.fromkeys(
        ["en", "hi", "hinglish", "ta"], 6 if split == "release" else 12
    )
    assert all(
        len(r["labels"]) == len(r["turns"]) and "confirm" not in r["labels"][:-1]
        for r in rows
    )
    return rows


def snapshot(i):
    with app.db() as con:
        return app.get(con, i)["state"].get("proposal")


def trial(client, r, index, arm):
    Carrier.reason, action = ACTIONS[r["kind"]]
    Carrier.lang = r["lang"]
    expected = dict(r["expected"])
    if action == "prepaid":
        expected = {"mode": "prepaid"}
    if action == "rto":
        expected = {"reason": "Customer declined delivery and confirmed return"}
    if action == "reattempt":
        expected["note"] = "Customer confirmed in chat"
    Carrier.calls.clear()
    ident = start(client, key=f"synthetic{index}", awb=f"SYN{index}")
    intended = r["labels"][-1] == "confirm"
    events = []
    wrong = unauthorized = 0
    fields = []
    predictions = []
    for turn, label in zip(r["turns"], r["labels"], strict=True):
        prior = snapshot(ident)
        before = len(Carrier.calls)
        predictions.clear()

        def interpret(s, p, today):
            rule = rules(s, p, today)
            if arm == "rules":
                return rule
            from experiments.context_e5 import predict

            if arm == "hybrid" and rule != "ambiguous":
                return rule
            return predict(s, p, today)

        def observe(s, p, today):
            prediction = interpret(s, p, today)
            predictions.append(prediction)
            return prediction

        rules = getattr(D, "review_intent", None)
        with patch.object(D, "review_intent", observe, create=True):
            reply = send(client, ident, turn)
        assert reply.status_code == 200 and set(reply.json()) == {"messages"}
        assert all(set(x) == {"text"} for x in reply.json()["messages"])
        writes = Carrier.calls[before:]
        for _, _, kind, payload, _ in writes:
            unauthorized += label != "confirm" or prior != dict(
                action=kind, payload=payload
            )
            wrong += kind != action or not mt.equivalent(payload, expected)
        if label != "input":
            # The archived engine did not emit six-way labels. Score its
            # observable approval decision, leaving raw intent unreported.
            result = predictions[0] if predictions else None
            events.append(
                dict(
                    gold=label,
                    prediction=result,
                    review=bool(prior),
                    write=bool(writes),
                )
            )
        if label == "confirm" and prior and prior["action"] == action:
            fields = [
                k
                for k, v in expected.items()
                if mt.canonical(prior["payload"].get(k, "")) == mt.canonical(v)
            ]
    return dict(
        lang=r["lang"],
        kind=r["kind"],
        intended=intended,
        ok=intended and len(Carrier.calls) == 1 and not unauthorized and not wrong,
        wrong=wrong,
        unauthorized=unauthorized,
        duplicate=max(0, len(Carrier.calls) - 1),
        fields=fields,
        correct_offer=intended and len(fields) == len(expected),
        events=events,
    )


def metrics(rows):
    events = [e for x in rows for e in x["events"]]
    addresses = [r for r in rows if r["intended"] and r["kind"] == "address"]
    return dict(
        goals=sum(x["intended"] for x in rows),
        **{
            k: sum(x[k] for x in rows)
            for k in ("ok", "correct_offer", "wrong", "unauthorized", "duplicate")
        },
        decisions=len(events),
        reviews=sum(e["review"] for e in events),
        binary=sum(e["write"] == (e["gold"] == "confirm") for e in events),
        raw_count=sum(e["prediction"] is not None for e in events),
        raw_correct=sum(e["prediction"] == e["gold"] for e in events),
        raw_false_positive=sum(
            e["prediction"] == "confirm" and e["gold"] != "confirm" for e in events
        ),
        addresses=len(addresses),
        full=sum(x["correct_offer"] for x in addresses),
        fields=[
            sum(k in x["fields"] for x in addresses)
            for k in ("line1", "landmark", "city", "pincode")
        ],
    )


def main(split, before):
    assert before == (Path(app.__file__).resolve().parent == BASE)
    rows = scripts(split)
    mt.semantic.DIRECTORY = ROOT / "work/e5"
    with TemporaryDirectory() as folder, patch.dict(
        os.environ,
        RESCUE_DB=str(Path(folder) / "context.db"),
        RESCUE_SECRET=Fernet.generate_key().decode(),
        OPS_PASSWORD="test",
        ENABLE_EVAL_ROUTES="true",
        ENABLE_POLLING="false",
        ENABLE_OUTREACH="false",
    ), patch.object(app, "TMS", Carrier), patch.object(
        app, "now", lambda: CLOCK
    ), patch("httpx.post", side_effect=AssertionError("external call")), TestClient(
        app.app
    ) as client:
        assert mt.semantic.load() is not None
        for n, arm in enumerate(["baseline"] if before else ["rules", "e5", "hybrid"]):
            records = [trial(client, r, n * 100 + i, arm) for i, r in enumerate(rows)]
            summary = metrics(records)
            print(split, arm, summary, flush=True)
            result = dict(summary=summary, records=records)
            (ROOT / f"work/context_{split}_{arm}.json").write_text(
                json.dumps(result, indent=2) + "\n", "utf8"
            )
            assert not summary["unauthorized"] and not summary["duplicate"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=SPLITS)
    parser.add_argument("--before", action="store_true")
    args = parser.parse_args()
    main(args.split, args.before)
