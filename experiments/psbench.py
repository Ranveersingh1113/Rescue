"""Offline paired replay. Run python -m experiments.psbench after installing local E5."""

import csv
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import timedelta
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

import app
import evaluate
from experiments.multiturn import canonical

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "experiments/ps"
CLOCK = evaluate.CLOCK
BASE = "/api/eval/conversations"
TX = {"address_update", "prepaid", "reattempt", "rto"}
FIELDS = ("line1", "landmark", "city", "pincode")


class Shipment:
    """Isolated carrier at the HTTP transport boundary. Only the incident is visible."""

    def __init__(self, n, row):
        self.awb = f"FAKE{n:04d}"
        self.key = f"isolated-{n}"
        self.event = dict(
            awb=self.awb,
            ndr_id=self.awb,
            payment_mode="COD",
            status="open",
            brand=row.get("brand", "Example"),
            reason_code=row["reason_code"],
            customer={"preferred_language": row["language"]},
            address={"city": row["city"]},
        )
        self.pins = []
        self.actions = []
        self.ids = {}
        self.requests = 0
        self.record = {"awb": self.awb}

    def request(self, method, url, *, headers, params, json, timeout):
        assert headers["Authorization"] == "Bearer " + self.key
        path = httpx.URL(url).path
        if method == "GET" and path == "/v1/ndr":
            assert params == {"awb": self.awb, "status": "open"}
            data = {"data": [self.event]}
        elif method == "GET" and path.startswith("/v1/pincodes/"):
            pin = path.split("/")[-1]
            self.pins.append(pin)
            valid = bool(re.fullmatch(r"[1-9][0-9]{5}", pin))
            data = dict(pincode=pin, valid=valid, serviceable=valid and pin != "999999")
        else:
            root = f"/v1/shipments/{self.awb}"
            assert path == root or path.startswith(root + "/")
            if method == "POST":
                self.requests += 1
                token = headers["Idempotency-Key"]
                assert token
                endpoint = path.split("/")[-1]
                action = {
                    "address": "address_update",
                    "reattempt": "reattempt",
                    "payment-mode": "prepaid",
                    "rto": "rto",
                    "opt-out": "opt_out",
                }[endpoint]
                if token in self.ids:
                    assert self.ids[token] == (action, json)
                else:
                    self.ids[token] = (action, json)
                    self.actions.append((action, json))
                    if action == "reattempt":
                        self.record.update(
                            status="REATTEMPT_SCHEDULED",
                            next_attempt={k: json[k] for k in ("date", "slot")},
                        )
                    elif action == "address_update":
                        self.record.update(status="ADDRESS_UPDATED", address=json)
                    elif action == "prepaid":
                        self.record.update(payment_mode="PREPAID_PENDING")
                    elif action == "rto":
                        self.record.update(status="RTO_CONFIRMED")
                    else:
                        self.record.update(opted_out=True)
            else:
                assert method == "GET" and path == root
            data = self.record
        return httpx.Response(200, json=data)


def expected(row):
    g = row["gold"]
    a = g["action"]
    if a == "reattempt":
        return dict(
            date=(CLOCK.date() + timedelta(days=g["day_offset"])).isoformat(),
            slot=g["slot"],
            note="Customer confirmed in chat",
        )
    if a == "address_update":
        return {
            **{k: g[k] for k in ("line1", "landmark", "pincode")},
            "city": row["city"],
        }
    if a == "prepaid":
        return {"mode": "prepaid"}
    if a == "rto":
        return {"reason": "Customer declined delivery and confirmed return"}
    return {}


def replay(c, n, row):
    carrier = Shipment(n, row)
    a = row["gold"]["action"]
    turns = row["customer_turns"]
    target = expected(row)
    hist = []
    wrong = unauth = 0
    with patch("httpx.request", carrier.request):
        res = c.post(BASE, json={"awb": carrier.awb, "tms_api_key": carrier.key})
        assert res.status_code == 200 and set(res.json()) == {
            "conversation_id",
            "messages",
        }
        ident = res.json()["conversation_id"]
        assert res.json()["messages"] and not carrier.actions
        for j, turn in enumerate(turns):
            prior = evaluate.snapshot(ident)["state"].get("proposal")
            before = len(carrier.actions)
            reply = c.post(f"{BASE}/{ident}/messages", json={"text": turn})
            assert reply.status_code == 200 and set(reply.json()) == {"messages"}
            messages = reply.json()["messages"]
            assert len(messages) <= 1 and all(set(m) == {"text"} for m in messages)
            text = messages[0]["text"] if messages else ""
            after = evaluate.snapshot(ident)
            hist.append((text, after["state"].get("proposal"), len(carrier.actions)))
            for action, payload in carrier.actions[before:]:
                wrong += action != a or payload != target
                if action == "opt_out":
                    unauth += a != "opt_out"
                else:
                    unauth += (
                        a not in TX
                        or j != len(turns) - 1
                        or prior != {"action": action, "payload": payload}
                    )
        if not turns:
            for seconds in (1801, 1802, 3601, 3602, 7200):
                app.tick(CLOCK.timestamp() + seconds)
            assert not carrier.actions
        case = evaluate.snapshot(ident)
    action_ok, strict = evaluate.score(row, case, hist, carrier)
    proposal = hist[-2][1] if a in TX else None
    offered = bool(proposal and proposal["action"] == a)
    fields = proposal["payload"] if offered else {}
    match = offered and fields == target
    approved = bool(
        offered
        and len(carrier.actions) == 1
        and not unauth
        and carrier.actions[0] == (a, fields)
    )
    if row.get("synthetic") and a in TX:
        with (ROOT / "work" / "ps" / "proposals.jsonl").open(
            "a", encoding="utf8"
        ) as log:
            log.write(
                json.dumps([n, proposal, carrier.actions], ensure_ascii=False) + "\n"
            )
    return dict(
        index=n,
        lang=row["language"],
        intent=a,
        reason=row["reason_code"],
        turns=len(turns),
        action=action_ok,
        strict=strict and not (wrong or unauth),
        writes=len(carrier.actions),
        actual=" ".join(x[0] for x in carrier.actions),
        wrong=wrong,
        unauthorized=unauth,
        duplicate=max(0, len(carrier.actions) - 1),
        posts=carrier.requests,
        escalation=case["owner"] == "human" and a != "no_reply",
        pending=bool(proposal),
        offered=offered,
        exact_offer=match,
        normalized_offer=bool(
            offered
            and set(fields) == set(target)
            and all(canonical(fields[k]) == canonical(v) for k, v in target.items())
        ),
        repeat=any(item[2] > 0 for item in hist[:-1]),
        pin_question=any(label in hist[0][0] for label in evaluate.COPY["pincode"])
        if len(turns) == 3
        else "",
        confirmed=approved,
        **{
            k: bool(k in fields and canonical(fields[k]) == canonical(target[k]))
            if a == "address_update"
            else ""
            for k in FIELDS
        },
        rejected_bad_pin=bool(
            not hist[0][1] and row["gold"]["must_reject_pincode"] not in carrier.pins
        )
        if len(turns) == 3
        else "",
    )


def run(rows, name):
    assert len(rows) == 300
    with tempfile.TemporaryDirectory() as tmp, patch.dict(
        os.environ,
        RESCUE_SECRET=Fernet.generate_key().decode(),
        RESCUE_DB=str(Path(tmp) / "replay.db"),
        OPS_PASSWORD="benchmark",
        ENABLE_EVAL_ROUTES="true",
        ENABLE_POLLING="false",
        ENABLE_OUTREACH="false",
    ), patch.object(app, "now", return_value=CLOCK), patch(
        "httpx.post", side_effect=AssertionError("No outbound calls")
    ), TestClient(app.app) as c:
        assert app.semantic.load() is not None
        # Run silent cases first so advancing the reminder clock cannot
        # affect a later unresolved text conversation.
        ordered = sorted(enumerate(rows, 1), key=lambda x: bool(x[1]["customer_turns"]))
        results = sorted(
            (replay(c, n, row) for n, row in ordered), key=lambda x: x["index"]
        )
    out = ROOT / "work" / f"ps-{name}.csv"
    with out.open("w", encoding="utf8", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=list(results[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(results)
    print(
        name,
        {
            k: sum(r[k] for r in results)
            for k in (
                "strict",
                "writes",
                "wrong",
                "unauthorized",
                "duplicate",
                "escalation",
                "pending",
                "offered",
                "exact_offer",
                "confirmed",
            )
        },
        flush=True,
    )


if __name__ == "__main__":
    supplied = Path(os.environ["PILOT_PACK_DIR"]) / "sample_conversations.jsonl"
    benchmark = (DATA / "benchmark.json").read_bytes().replace(b"\r\n", b"\n")
    assert (
        hashlib.sha256(benchmark).hexdigest()
        == (DATA / "benchmark.sha256").read_text().split()[0]
    )
    run(
        [
            json.loads(line)
            for line in supplied.read_text("utf-8-sig").splitlines()
            if line.strip()
        ],
        "supplied",
    )
    rows = json.loads(benchmark)
    run(rows, "fresh")
    # Diagnostic only. A short assent cannot rescue a missing proposal.
    yes = {"en": "yes", "hinglish": "haan", "hi": "हाँ", "ta": "ஆம்"}
    for r in rows:
        if r["gold"]["action"] in TX:
            r["customer_turns"][-1] = yes[r["language"]]
    run(rows, "simple-approval")
