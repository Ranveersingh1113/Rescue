"""Offline regression replay. No real keys or network access required.

Run from this directory with python evaluate.py /path/to/pack [--unknown-language].
This exercises application handlers, persistence and timers, not HTTP or live TMS.
"""

import argparse
from collections import defaultdict
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import statistics
import tempfile
from unittest.mock import patch

from cryptography.fernet import Fernet

import app
from language import COPY
import storage

CLOCK = datetime(2026, 12, 14, 9, tzinfo=app.IST)
WRITES = {"reattempt", "address_update", "prepaid", "rto", "opt_out"}


class Carrier:
    def __init__(self):
        self.actions = []
        self.pins = []

    def serviceable(self, pin):
        self.pins.append(pin)
        return bool(re.fullmatch(r"[1-9]\d{5}", pin)) and pin != "999999"

    def write(self, awb, action, payload, token):
        self.actions.append((action, payload))
        return {"ok": True}


def snapshot(ident):
    with storage.db() as con:
        return storage.get(con, ident)


def run_case(event, turns):
    carrier = Carrier()
    history = []
    with patch.object(app, "TMS", return_value=carrier):
        case = app.create("offline", event, "eval")
        for text in turns:
            reply = app.turn(case["id"], text, "eval")
            current = snapshot(case["id"])
            history.append(
                (reply, current["state"].get("proposal"), len(carrier.actions))
            )
        if not turns:
            for seconds in (1801, 1802, 3601, 3602, 7200):
                app.tick(CLOCK.timestamp() + seconds)
        final = snapshot(case["id"])
    return final, history, carrier


def score(row, case, history, carrier):
    gold = row["gold"]
    action = gold["action"]
    commands = [op for op, _ in carrier.actions]
    if action in WRITES:
        action_ok = commands == [action] and case["status"] == action
    elif action == "no_reply":
        action_ok = not commands and case["owner"] == "human"
    else:
        action_ok = not commands and bool(history) and history[-1][0] in COPY[action]
    if not action_ok:
        return False, False
    awaiting = action in {"no_promise", "redirect"}
    valid = (case["due"] is not None) == awaiting and not case.get("pending")
    if action == "no_reply":
        valid &= (
            len(case["messages"]) == 2
            and case["messages"][-1]["text"] in COPY["reminder"]
        )
    elif action == "opt_out":
        # Confirm once, then nothing more. That line is the only bot message.
        valid &= history[-1][0] in COPY["opt_out"]
        valid &= case["messages"][-1] == {**case["messages"][-1], "role": "bot"}
        valid &= case["messages"][-2]["role"] == "customer"
    elif action in WRITES:
        payload = carrier.actions[0][1]
        valid &= (
            bool(history[-1][0])
            and len(history) >= 2
            and all(h[2] == 0 for h in history[:-1])
        )
        valid &= len(history) >= 2 and history[-2][1] == {
            "action": action,
            "payload": payload,
        }
        if action == "reattempt":
            day = CLOCK.date() + timedelta(days=gold["day_offset"])
            valid &= (
                payload.get("date") == day.isoformat()
                and payload.get("slot") == gold["slot"]
            )
        elif action == "address_update":
            expected = {k: gold[k] for k in ("line1", "landmark", "pincode")}
            expected["city"] = row["city"]
            valid &= expected == payload and gold["pincode"] in carrier.pins
            bad = gold.get("must_reject_pincode")
            if bad:
                valid &= history[0][1] is None and bad not in carrier.pins
                valid &= any(label in history[0][0] for label in COPY["pincode"])
        elif action == "prepaid":
            valid &= payload == {"mode": "prepaid"}
        elif action == "rto":
            valid &= bool(payload.get("reason"))
    elif action == "close_politely":
        valid &= case["status"] == "closed"
    else:
        valid &= not history[-1][1]
    return True, valid


def tally(values):
    return dict(
        total=len(values),
        action=sum(a for a, _ in values),
        strict=sum(b for _, b in values),
    )


def evaluate(rows, unknown=False):
    groups = {k: defaultdict(list) for k in ("language", "reason_code", "action")}
    sequences = defaultdict(list)
    failures, results = [], []
    with tempfile.TemporaryDirectory() as tmp, patch.dict(
        os.environ,
        RESCUE_SECRET=Fernet.generate_key().decode(),
        RESCUE_DB=str(Path(tmp) / "test.db"),
        ENABLE_POLLING="false",
        INTERPRETER_URL="",
    ), patch.object(app, "now", return_value=CLOCK):
        storage.setup()
        for n, row in enumerate(rows):
            event = dict(
                brand=row["brand"],
                reason_code=row["reason_code"],
                customer={"preferred_language": None if unknown else row["language"]},
                address={"city": row["city"]},
                payment_mode="COD",
                awb=f"OFFLINE{n}",
                ndr_id=f"TEST{n}",
            )
            outcome = run_case(event, row["customer_turns"])
            result = score(row, *outcome)
            results.append(result)
            for key, group in groups.items():
                group[row["gold"][key] if key == "action" else row[key]].append(result)
            sequences[tuple(row["customer_turns"])].append(result[1])
            if not result[1]:
                failures.append(row["conversation_id"])
    return {
        "mode": "offline, simulated PIN and carrier, supplied regressions",
        "clock": CLOCK.isoformat(),
        "preference": "unknown" if unknown else "supplied",
        "overall": tally(results),
        "unique_sequences": len(sequences),
        "macro_strict_pct": round(
            100 * statistics.mean(map(statistics.mean, sequences.values())), 2
        ),
        **{
            k: {name: tally(v) for name, v in group.items()}
            for k, group in groups.items()
        },
        "failed_ids": failures,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", nargs="?", default=os.getenv("PILOT_PACK_DIR"))
    parser.add_argument("--unknown-language", action="store_true")
    args = parser.parse_args()
    if not args.pack:
        parser.error("Provide the pilot pack directory or set PILOT_PACK_DIR")
    path = Path(args.pack) / "sample_conversations.jsonl"
    samples = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    if not samples:
        parser.error("Empty sample file")
    report = evaluate(samples, args.unknown_language)
    print(json.dumps(report, indent=2))
    raise SystemExit(bool(report["failed_ids"]))
