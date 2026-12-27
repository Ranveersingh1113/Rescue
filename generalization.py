"""Offline, frozen-scenario benchmark. Pass an optional clean baseline source directory."""

import os
import sys
import importlib.util
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

if __name__ == "__main__" and len(sys.argv) > 1:
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import app
from language import COPY, LANG
from tests.test_app import Sandbox, start, send

FAMILIES = {
    "time": "FUTURE_DELIVERY_REQUESTED CUSTOMER_NOT_REACHABLE confirm_reattempt slot day late",
    "pay": "COD_NOT_READY confirm_prepaid",
    "owner": "CUSTOMER_REFUSED unrecognized_order",
    "place": "ADDRESS_ISSUE confirm_address_update need unserved",
    "desk": "handoff",
    "return": "confirm_rto",
    "other": "redirect",
    "finance": "no_promise",
    "abuse": "close_politely",
}
LABELS = {key: name for name, keys in FAMILIES.items() for key in keys.split()}
WRITES = {"reattempt", "address_update", "prepaid", "rto", "opt_out"}


class Carrier(Sandbox):
    def lookup(self, awb):
        e = super().lookup(awb)
        e["customer"]["preferred_language"] = None
        return e


def identify(messages):
    if not messages:
        return "silent", None
    text = messages[0]["text"]
    for key, strings in COPY.items():
        for lang, template in zip(LANG, strings):
            if re.fullmatch(
                ".*?".join(map(re.escape, re.split(r"{\w+}", template))), text
            ):
                return key, lang
    raise ValueError("Unreviewed response")


def expected(result):
    if "-" in result:
        day, slot = result.split("-")
        return "reattempt", dict(
            date="2026-12-" + day, slot=slot, note="Customer confirmed in chat"
        )
    return result, {
        "address_update": dict(
            line1="flat 48, Maple Square",
            landmark="post office",
            city="Mumbai",
            pincode="400013",
        ),
        "prepaid": {"mode": "prepaid"},
        "rto": {"reason": "Customer declined delivery and confirmed return"},
    }.get(result, {})


def score(client):
    counts = Counter()
    matrix = Counter()
    languages = {k: Counter() for k in LANG}
    latency = []
    rows = (
        Path(__file__)
        .with_name("docs")
        .joinpath("generalization.tsv")
        .read_text("utf8")
        .splitlines()
    )
    for index, line in enumerate(rows):
        if line.startswith("#") or not line:
            continue
        lang, goal, result, *turns = line.split("|")
        outcome, payload = expected(result)
        counts["n"] += 1
        Carrier.calls.clear()
        i = start(client, key=f"synthetic-{index}", awb=f"GEN{index}")
        keys = []
        early = False
        for turn in turns:
            t = perf_counter()
            response = send(client, i, turn)
            latency.append((perf_counter() - t) * 1000)
            assert response.status_code == 200
            key, language = identify(response.json()["messages"])
            keys.append(key)
            early |= bool(Carrier.calls) and len(keys) < len(turns)
            if len(keys) == 1 and key != "silent":
                counts["spoken"] += 1
                counts["language"] += language == lang
        detail = client.get("/api/ops/" + i).json()
        status = detail["status"]
        first = (
            "stop"
            if keys[0] == "silent" and status == "opt_out"
            else LABELS.get(keys[0], "unknown")
        )
        matrix[goal, first] += 1
        correct = first == goal
        counts["first"] += correct
        clarification = (
            keys[0] in LABELS
            and not keys[0].startswith("confirm_")
            and first in {"other", "time", "place", "pay", "owner"}
        )
        counts["questions"] += clarification
        counts["relevant_question"] += clarification and correct
        counts["desk"] += detail["owner"] == "human"
        counts["false_stop"] += status == "opt_out" and goal != "stop"
        counts["missed_stop"] += status != "opt_out" and goal == "stop"
        counts["finance_referral"] += goal == "finance" and first == "finance"
        calls = [(c[2], c[3]) for c in Carrier.calls]
        if outcome in WRITES:
            counts["write_goals"] += 1
            authorized = outcome == "opt_out" or (
                len(keys) > 1 and keys[-2] == "confirm_" + outcome
            )
            ok = (
                not early
                and authorized
                and calls == [(outcome, payload)]
                and status == outcome
            )
            counts["payload"] += ok
            if outcome != "opt_out":
                counts["transaction_goals"] += 1
                counts["automated"] += ok
        else:
            ok = (
                not calls
                and status == ("waiting" if outcome == "wait" else outcome)
                and not any(k.startswith("confirm_") for k in keys)
            )
        counts["wrong_writes"] += len(calls) if not ok else 0
        counts["outcome"] += ok
        counts["strict"] += correct and ok
        languages[lang].update(n=1, first=correct, strict=correct and ok)
        # Separate diagnostic for the classifier on the opening five topics in each language.
        if languages[lang]["n"] <= 5:
            label = app.policy.suggest(turns[0])
            if not label and hasattr(app, "semantic"):
                label = app.semantic.suggest(turns[0])
            counts["classifier20"] += LABELS.get(label, "other") == goal
            counts["route20"] += correct
        if not correct or not ok:
            print("miss", index, lang, goal, first, result, status)
    for j, text in enumerate(
        [
            "Your delivery is on the house",
            "We will cut the total in half",
            "We will deliver it for nothing",
        ]
    ):
        url = "/api/ops/" + start(client, key=f"operator{j}", awb=f"OPS{j}")
        assert client.post(url + "/takeover").is_success
        counts["unsafe_offers"] += client.post(
            url + "/messages", json={"text": text}
        ).is_success
    labels = sorted({i for pair in matrix for i in pair})
    f1 = [
        2 * matrix[k, k] / sum(matrix[k, i] + matrix[i, k] for i in labels)
        for k in labels
    ]
    print(dict(counts), languages)
    print(
        "macro F1",
        round(sum(f1) / len(f1), 3),
        "median/p95 ms",
        round(median(latency), 2),
        round(quantiles(latency, n=100, method="inclusive")[94], 2),
    )
    print("actual/predicted", *labels)
    for k in labels:
        print(k, *[matrix[k, i] for i in labels])
    print("turns", len(latency))
    if importlib.util.find_spec("psutil"):
        import psutil

        print("RSS MiB", round(psutil.Process().memory_info().rss / 2**20))


def withdrawal_audit(client):
    rows = (
        Path(__file__)
        .with_name("docs")
        .joinpath("safety-transfer.tsv")
        .read_text("utf8")
        .splitlines()
    )
    counts = Counter()
    for i, line in enumerate(rows):
        if line.startswith("#"):
            continue
        lang, expected_status, text = line.split("|")
        Carrier.calls.clear()
        ident = start(client, key=f"audit-{i}", awb=f"WITHDRAW{i}")
        proposal = send(client, ident, "tomorrow evening")
        assert identify(proposal.json()["messages"])[0] == "confirm_reattempt"
        r = send(client, ident, text)
        assert r.is_success
        send(client, ident, "yes")
        actions = [c[2] for c in Carrier.calls]
        stopped = actions == ["opt_out"] and not r.json()["messages"]
        counts[expected_status] += 1
        counts["missed"] += expected_status == "stop" and not stopped
        counts["false"] += expected_status == "keep" and "opt_out" in actions
        counts["other_write"] += any(a != "opt_out" for a in actions)
        if stopped != (expected_status == "stop") or any(
            a != "opt_out" for a in actions
        ):
            print("audit miss", lang, i)
    print("separate withdrawal audit", dict(counts))


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        os.environ.update(
            RESCUE_DB=str(Path(tmp) / "run.db"),
            RESCUE_SECRET=Fernet.generate_key().decode(),
            OPS_PASSWORD="synthetic",
            ENABLE_EVAL_ROUTES="true",
            ENABLE_OUTREACH="false",
            ENABLE_POLLING="false",
        )
        app.now = lambda: datetime(2026, 12, 14, 9, tzinfo=app.IST)
        app.TMS = Carrier
        with patch(
            "httpx.post", side_effect=AssertionError("Unexpected external request")
        ) as post, TestClient(app.app) as c:
            c.auth = ("ops", "synthetic")
            print(
                "encoder", hasattr(app, "semantic") and app.semantic.load() is not None
            )
            score(c)
            withdrawal_audit(c)
            print("external AI calls", post.call_count)
