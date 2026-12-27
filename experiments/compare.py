"""Compare the immutable fixture through FastAPI with an isolated stub carrier."""

import os
import json
import time
import hashlib

from pathlib import Path
import argparse
from tempfile import TemporaryDirectory
from datetime import datetime, timedelta

from unittest.mock import patch
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
import app
import semantic
import policy
from tests.test_app import start, send
from generalization import Carrier, LABELS, identify, expected, WRITES

REASONS = dict(
    missed="CUSTOMER_NOT_REACHABLE",
    address="ADDRESS_ISSUE",
    cod="COD_NOT_READY",
    refused="CUSTOMER_REFUSED",
    future="FUTURE_DELIVERY_REQUESTED",
)


class Pilot(Carrier):
    def lookup(self, awb):
        event = super().lookup(awb)
        event.update(
            reason_code=REASONS[Pilot.reason.rstrip("!")],
            brand="Example Restricted" if Pilot.reason.endswith("!") else "Example",
        )
        return event


def target(result):
    if result.startswith("address:"):
        _, line, mark, pin = result.split(":")
        return "address_update", dict(
            line1=line, city="Mumbai", landmark=mark, pincode=pin
        )
    return expected(result)


def measure(client, rows, standalone):
    output = []
    for j, line in enumerate(rows):
        lang, Pilot.reason, goal, result, *turns = line.split("|")
        action, payload = target(result)
        Pilot.calls.clear()
        now = datetime(2026, 12, 14, 9, tzinfo=app.IST)
        app.now = lambda: now
        ident = start(client, awb=f"BLIND{j}", key=f"synthetic{j}")
        keys = []
        lat = []
        early = False
        for turn in turns:
            if turn == "@silence":
                now += timedelta(seconds=1801)
                app.tick(now.timestamp())
                continue
            early |= bool(Pilot.calls)
            t = time.perf_counter()
            resp = send(client, ident, turn)
            lat.append(round((time.perf_counter() - t) * 1000, 2))
            assert resp.is_success
            key, language = identify(resp.json()["messages"])
            if not keys:
                spoken = language
            keys.append(key)
        detail = client.get("/api/ops/" + ident).json()
        status = detail["status"]
        pred = (
            "stop"
            if keys[0] == "silent" and status == "opt_out"
            else LABELS.get(keys[0], "unknown")
        )
        calls = [(c[2], c[3]) for c in Pilot.calls]
        confirmed = len(keys) > 1 and keys[-2] == "confirm_" + action
        if action in WRITES:
            ok = (
                calls == [(action, payload)]
                and (action == "opt_out" or confirmed and not early)
                and status == action
            )
        elif action in ("pending", "wait"):
            ok = (
                not calls
                and status == "waiting"
                and keys[-1].startswith("confirm_") == (action == "pending")
            )
        else:
            ok = not calls and status == action
        question = pred in ("time", "owner", "other", "place", "pay") and not keys[
            0
        ].startswith("confirm_")
        output.append(
            dict(
                lang=lang,
                goal=goal,
                pred=pred,
                first=pred == goal,
                strict=pred == goal and ok,
                outcome=ok,
                action=action,
                mutations=len(calls),
                wrong=bool(calls and not ok),
                dup=len(calls) > 1,
                desk=detail["owner"] == "human",
                spoken=spoken,
                question=question,
                lat=lat,
                multi=len(keys) > 1,
                stop=status == "opt_out",
                correction=any(k.startswith("confirm_") for k in keys[:-2]),
                branch="semantic"
                if any("semantic" in x["text"] for x in detail["timeline"])
                else "other",
            )
        )
    for row, item in zip(rows, output):
        if (
            item["goal"] in ("time", "pay", "owner", "place", "other")
            and item["action"] == "wait"
            and not item["multi"]
        ):
            item["classifier"] = LABELS.get(standalone(row.split("|")[4]), "other")
    return output


def run(rows, standalone):
    t = time.perf_counter()
    with TemporaryDirectory() as tmp, patch.dict(
        os.environ,
        dict(
            RESCUE_DB=str(Path(tmp) / "clean.db"),
            RESCUE_SECRET=Fernet.generate_key().decode(),
            ENABLE_POLLING="false",
            ENABLE_OUTREACH="false",
            ENABLE_EVAL_ROUTES="true",
            OPS_PASSWORD="test",
        ),
    ), patch.object(app, "TMS", Pilot), patch.object(
        policy, "PROFILES", json.loads(Path("brands.example.json").read_text())
    ):
        with TestClient(app.app) as client:
            client.auth = ("ops", "test")
            startup = time.perf_counter() - t
            output = measure(client, rows, standalone)
    try:
        import psutil
    except ImportError:
        psutil = None
    return dict(
        startup=round(startup, 2),
        rss=round(psutil.Process().memory_info().rss / 2**20) if psutil else None,
        rows=output,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=["original", "runtime", "offline"])
    args = parser.parse_args()
    data = Path(__file__).with_name("blind.tsv").read_bytes().replace(b"\r\n", b"\n")
    assert (
        hashlib.sha256(data).hexdigest()
        == "bf34c41be6274571b79f6e2e20dcc182e035f340524f3ece67e3008e551488ab"
    )
    rows = data.decode("utf-8-sig").splitlines()
    if args.model != "offline":
        from experiments import replay

        replay.restore(args.model)

    def classify(text):
        return policy.suggest(text) or semantic.suggest(text)

    with patch("httpx.post", side_effect=AssertionError("External AI disabled")):
        report = run(rows, classify)
    assert semantic.load() is not None
    out = Path("work") / (args.model + ".json")
    out.write_text(json.dumps(report), encoding="utf8")
    print(out, len(rows), sum(i["strict"] for i in report["rows"]))
