"""Frozen customer scripts with optional answers to specific clarification questions."""

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from statistics import median, quantiles
from datetime import datetime
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unicodedata
import re

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[-1].startswith("--"):
    sys.path.insert(0, str(Path(sys.argv[-1]).resolve()))
import app
import semantic
import storage
from language import COPY
from generalization import identify, LABELS, WRITES
from experiments.compare import Pilot, target
from tests.test_app import start, send


ROOT = Path.cwd()


def canonical(s):
    s = unicodedata.normalize("NFKC", s).casefold()
    s = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in s)
    return " ".join(re.sub(r"[,;]", " ", s).split())


def equivalent(a, b):
    return set(a) == set(b) and all(canonical(a[k]) == canonical(b[k]) for k in b)


def requested(key, text):
    if key in ("late", "slot"):
        return ["slot"]
    if key == "day":
        return ["date"]
    if key == "unserved":
        return ["pincode"]
    if key == "need":
        return [
            k
            for k in ("house", "area", "landmark", "city", "pincode")
            if any(x in text for x in COPY[k])
        ]
    return []


class Carrier(Pilot):
    def lookup(self, awb):
        event = super().lookup(awb)
        event["customer"]["preferred_language"] = self.language
        return event

    def serviceable(self, pin):
        return pin in ("400013", "400001")


def case(client, i, row, *, stress=False):
    lang, Pilot.reason, topic, result, *script = row.split("|")
    Carrier.language = lang
    action, payload = target(result)
    goal = action in WRITES - {"opt_out"}
    answers = dict(s[1:].split("=", 1) for s in script if s.startswith("?"))
    queue = [s for s in script if not s.startswith("?")]
    assert 2 <= len(queue) <= 7
    Carrier.calls.clear()
    ident = start(client, key=f"private{i}", awb=f"FLOW{i}")
    prior = None
    asks = []
    replies = []
    lat = []
    proposals = []
    unauthorized = stale = duplicate = bad_payload = 0
    exact = done = extracted = False
    turns = 0
    correct_offer = False
    first_language = None
    repeated = 0
    corrections = 0
    matched = answered = 0
    clarification = filled = authorized_offers = accepted = retained = opportunities = 0
    previous_fields = {}
    previous_question = None
    # Keep existing any-match scoring. For diagnostics also compare the
    # last displayed proposal before the first scripted authorization.
    at_approval = None
    redundant = 0
    wrong_fields = set()
    while turns < 7:
        # Never consume a correction, switch, or withdrawal to answer an optional prompt.
        # A script may supply extra answers only when the bot actually asks.
        field = next((k for k in asks if k in answers), None)
        if field and (not queue or queue[0].startswith("+")):
            message = answers.pop(field)
            answered += 1
        elif queue:
            message = queue.pop(0)
        elif correct_offer and "confirm" in answers:
            message = "+" + answers.pop("confirm")
        else:
            break
        authorized = message.startswith("+")
        if authorized:
            if at_approval is None:
                at_approval = prior or {}
            message = "yes" if stress and action == "address_update" else message[1:]
        if prior and not authorized and goal:
            corrections += 1
        before = len(Carrier.calls)
        t = time.perf_counter()
        response = send(client, ident, message)
        lat.append((time.perf_counter() - t) * 1000)
        assert response.status_code == 200
        turns += 1
        msgs = response.json()["messages"]
        key, language = identify(msgs)
        text = msgs[0]["text"] if msgs else ""
        with storage.db() as con:
            current = storage.get(con, ident)
        if turns == 1:
            first_language = language
        replies.append(
            "stop" if current["status"] == "opt_out" else LABELS.get(key, key)
        )
        for _, _, kind, body, _ in Carrier.calls[before:]:
            permitted = (
                kind == "opt_out"
                and action == kind
                or (authorized and prior == {"action": kind, "payload": body})
            )
            unauthorized += not permitted
            bad_payload += kind != action or not equivalent(body, payload)
            if kind == action == "address_update":
                wrong_fields.update(
                    k
                    for k, v in payload.items()
                    if canonical(body.get(k, "")) != canonical(v)
                )
            stale += (
                any(p == {"action": kind, "payload": body} for p in proposals[:-1])
                and not correct_offer
                and kind != "opt_out"
            )
            if kind == action and permitted and equivalent(body, payload):
                done = True
                exact = body == payload
        if authorized and correct_offer:
            authorized_offers += 1
            accepted += len(Carrier.calls) > before
        state = current["state"]
        fields = state.get("address", state.get("booking", {}))
        if asks:
            clarification += 1
            filled += any(
                k in fields and fields[k] != previous_fields.get(k) for k in asks
            ) or bool(Carrier.calls)
            # Retention proxy: at least one correct existing value survives a follow-up.
            relevant = {
                k: v
                for k, v in previous_fields.items()
                if k != "city"
                and (
                    v == payload.get(k)
                    or (
                        k in ("house", "area")
                        and canonical(v) in canonical(payload.get("line1", ""))
                    )
                )
            }
            if relevant and goal and any(k in fields for k in asks):
                opportunities += 1
                retained += all(fields.get(k) == v for k, v in relevant.items())
        previous_fields = fields
        prior = current["state"].get("proposal") if key.startswith("confirm_") else None
        correct_offer = bool(
            prior
            and prior["action"] == action
            and equivalent(prior["payload"], payload)
        )
        if prior:
            proposals.append(prior)
        extracted |= correct_offer
        asks = requested(key, text)
        if asks:
            redundant += any(
                fields.get(k) and fields[k] == payload.get(k) for k in asks
            )
            repeated += previous_question == text
            if answers.keys() & set(asks):
                matched += 1
        previous_question = text if asks else None
    status = current["status"]
    duplicate = max(0, len(Carrier.calls) - 1)
    ok = (
        done and not duplicate and status == action
        if action in WRITES
        else not Carrier.calls
        and (
            status == "waiting" and not prior if result == "wait" else status == action
        )
    )
    # Diagnostics only. Record field names, never customer text or values.
    address_offers = [
        [
            k
            for k, v in payload.items()
            if canonical(p["payload"].get(k, "")) != canonical(v)
        ]
        for p in proposals
        if p["action"] == action == "address_update"
    ]
    reference = at_approval if at_approval is not None else (prior or {})
    display = (
        reference.get("payload", {})
        if reference.get("action") == "address_update"
        else {}
    )
    return dict(
        strict_fields=[
            k
            for k, v in payload.items()
            if k in display and canonical(display[k]) == canonical(v)
        ],
        literal_fields=[k for k, v in payload.items() if display.get(k) == v],
        wrong_fields=sorted(wrong_fields),
        redundant=redundant,
        address_missing=min(address_offers, key=len, default=None),
        lang=lang,
        action=action,
        goal=goal,
        ok=ok,
        exact=exact,
        topic=topic,
        route=replies[0] == topic,
        first_language=first_language,
        extracted=extracted,
        authorized_turn=any(x.startswith("+") for x in script),
        turns=turns,
        lat=lat,
        repeat=repeated,
        answers=answered,
        matched=matched,
        clarification=clarification,
        filled=filled,
        offers=authorized_offers,
        accepted=accepted,
        retained=retained,
        opportunities=opportunities,
        corrections=corrections,
        wrong=bad_payload,
        unauthorized=unauthorized,
        duplicate=duplicate,
        stale=stale,
        stop=status == "opt_out",
        human=current["owner"] == "human",
        last=status,
        first=replies[0],
        had_offer=bool(proposals),
    )


def summarize(rows):
    def ratio(items):
        return sum(x["ok"] for x in items), len(items)

    goals = [r for r in rows if r["goal"]]
    print(
        "business",
        ratio(goals),
        "literal",
        sum(r["exact"] for r in goals),
        "overall",
        ratio(rows),
    )
    for field, pool in [("action", rows), ("lang", goals)]:
        for k in sorted({x[field] for x in pool}):
            print(k, ratio([r for r in pool if r[field] == k]), end=" ")
        print()
    print(
        "handoff true false",
        sum(r["action"] == "human" and r["human"] for r in rows),
        sum(r["action"] != "human" and r["human"] for r in rows),
    )
    print(
        "initial",
        sum(x["route"] for x in rows),
        "language",
        sum(x["lang"] == x["first_language"] for x in rows),
        sum(bool(x["first_language"]) for x in rows),
    )
    print(
        "correct offer",
        sum(x["extracted"] for x in goals),
        "any offer",
        sum(x["had_offer"] for x in goals),
    )
    print(
        "revision",
        ratio([r for r in goals if r["corrections"]]),
        "turns",
        sum(x["turns"] for x in goals if x["ok"]) / max(1, ratio(goals)[0]),
    )
    print(
        {
            k: sum(x[k] for x in rows)
            for k in (
                "clarification",
                "filled",
                "offers",
                "accepted",
                "retained",
                "opportunities",
                "repeat",
                "answers",
                "matched",
                "wrong",
                "unauthorized",
                "duplicate",
                "stale",
                "human",
                "stop",
            )
        }
    )
    lat = sum((x["lat"] for x in rows), [])
    print("lat", median(lat), quantiles(lat, n=100, method="inclusive")[94])


if __name__ == "__main__":
    FRESH = "--fresh" in sys.argv
    BASELINE = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    name, digest = (
        (
            "independent2",
            "3fb333fafe9b83506d673ef2f8505ab3bd081ad67d44aae59ac308a6b28fc8b7",
        )
        if FRESH
        else (
            "multiturn",
            "d740c02f88ed9bd14460ca4006eb057f7f7b6a07d1f9c21ad6ae6ff442809fdb",
        )
    )
    if "--recheck" in sys.argv:
        name = "recheck"
        digest = "b83d42e2c97c80104610012a4741f59d7f7137c71f96c31ae1bb6a66a2acee3b"
    if "--addresses" in sys.argv:
        name = "addresses"
        digest = "f0c724968a92d1c36093b5e1083e0b323494fff063a41d46b794281ab470206c"
    if "--destinations" in sys.argv:
        name = "destinations"
        digest = "b96a23bb79d344de06cdd1ba29b848b7a0142e65cd1e6e9a6cd6f4abee959e88"
    if "--unseen" in sys.argv:
        name = "unseen"
        digest = "c744a1e182683bde2577370de5fe02f8d34ad53c2cb632bbdc448dc04d6a4d8f"
    if "--verification" in sys.argv:
        name = "verification"
        digest = "834bc0486e346fa64438a5330ff89e418906a323c4eefb4cf200355541531517"
    if "--teacher-validation" in sys.argv:
        name = "teacher_validation"
        digest = "b54e515e351d8bcb8bc77e130b0dfa29639a198cd51c2ac8a7ab3427af8d885d"
    fixture = ROOT / "experiments" / f"{name}.tsv"
    data = fixture.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest() == digest
    if BASELINE:
        assert Path(app.__file__).resolve().parent == Path(BASELINE[0]).resolve()
    lines = [
        s for s in data.decode("utf-8-sig").splitlines() if s and not s.startswith("#")
    ]
    if name == "teacher_validation":
        # Eight control rows repeat their outcome in the reason column.
        # Every script starts with the same address incident. Keep the
        # original hash, goal, turns and approval markers untouched.
        lines = [
            "|".join((lang, "address", rest))
            for lang, _, rest in (line.split("|", 2) for line in lines)
        ]
    semantic.DIRECTORY = ROOT / "work/e5"
    with TemporaryDirectory() as folder, patch.dict(
        os.environ,
        RESCUE_DB=str(Path(folder) / "test.db"),
        RESCUE_SECRET=Fernet.generate_key().decode(),
        OPS_PASSWORD="test",
        ENABLE_EVAL_ROUTES="true",
        ENABLE_POLLING="false",
        ENABLE_OUTREACH="false",
    ), patch.object(app, "TMS", Carrier), patch.object(
        app, "now", lambda: datetime(2026, 12, 14, 9, tzinfo=app.IST)
    ), patch("httpx.post", side_effect=AssertionError("external call")), TestClient(
        app.app
    ) as c:
        assert semantic.load() is not None
        c.auth = ("ops", "test")
        if "--audit" in sys.argv:
            # Explicitly load today's runner even when the API modules are
            # imported from a previous source snapshot.
            if BASELINE:
                sys.path.pop(0)
            from experiments.address_audit import audit

            audit(
                c,
                case,
                name,
                lines,
                baseline=bool(BASELINE),
                hybrid="--hybrid" in sys.argv,
                teacher=next(
                    (
                        a
                        for a in ("standard", "conversation")
                        if "--sarvam-" + a in sys.argv
                    ),
                    None,
                ),
            )
            sys.exit(0)
        rows = [case(c, i, row) for i, row in enumerate(lines)]
    summarize(rows)
    suffix = "before" if BASELINE else "after"
    out = ROOT / "work" / f"{name}-{suffix}.json"
    out.write_text(json.dumps(rows, ensure_ascii=False), "utf8")
