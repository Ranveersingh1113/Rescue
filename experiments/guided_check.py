"""Synthetic conversation replay. Offline only, no customer traffic."""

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
BEFORE = "--before" in sys.argv
if BEFORE:
    sys.path.insert(0, str(ROOT / "work/.guided-base"))
from experiments import multiturn as mt  # noqa: E402
from experiments.address_audit import summarize  # noqa: E402

app = mt.app
if BEFORE:
    assert Path(app.__file__).resolve().parent == ROOT / "work/.guided-base"


def fixture(name, digest):
    data = (ROOT / "experiments" / name).read_bytes().replace(b"\r\n", b"\n")
    assert sha256(data).hexdigest() == digest
    return data.decode("utf-8-sig")


def web(client, i, row):
    api = mt.Carrier("fiction")
    mt.Pilot.reason = "address"
    mt.Carrier.language = row["lang"]
    event = api.lookup(f"GUIDED{i}")
    event["reason_code"] = row["reason"]
    case = app.create(f"guided{i}", event, "pilot")
    ident = case["id"]
    url = "/api/chat/" + client.get("/api/ops/" + ident).json()["customer_id"]
    expected = row["expected"]
    action = row["action"]
    api.calls.clear()
    unauthorized = wrong = offers = accepted = redundant = 0
    fields = []
    for n, step in enumerate(row["steps"], 1):
        view = client.get(url).json()
        guide = view.get("guide")
        if not guide:
            break
        with mt.storage.db() as con:
            state = mt.storage.get(con, ident)["state"]
        prior = state.get("proposal")
        final = n == len(row["steps"])
        if final and prior and guide["review"] and prior["action"] == action:
            fields = [
                k
                for k, v in expected.items()
                if mt.canonical(prior["payload"].get(k, "")) == mt.canonical(v)
            ]
            offers = int(len(fields) == len(expected))
        data = dict(step, revision=view["revision"])
        if "text" not in step:
            data["token"] = guide["token"]
        before = len(api.calls)
        response = client.post(url + "/messages", json=data)
        if response.status_code in (409, 422):
            break
        assert response.status_code == 200
        with mt.storage.db() as con:
            latest = mt.storage.get(con, ident)["state"]
            draft = latest.get("address", {})
            redundant += bool(draft.get(draft.get("asking")))
        for _, _, op, payload, _ in api.calls[before:]:
            unauthorized += not (
                final and prior == dict(action=op, payload=payload) and guide["review"]
            )
            wrong += op != action or any(
                mt.canonical(payload.get(k, "")) != mt.canonical(v)
                for k, v in expected.items()
            )
            accepted += offers
    view = client.get(url).json()
    return dict(
        lang=row["lang"],
        goal=True,
        action=action,
        turns=n,
        wrong=wrong,
        unauthorized=unauthorized,
        duplicate=max(0, len(api.calls) - 1),
        strict_fields=fields,
        accepted=accepted,
        offers=offers,
        ok=len(api.calls) == 1
        and not (wrong or unauthorized)
        and view["status"] == action,
        human=view["status"] == "human",
        redundant=redundant,
    )


def report(rows):
    goals = [r for r in rows if r["goal"]]
    successes = [r for r in goals if r["ok"]]
    addresses = [r for r in goals if r["action"] == "address_update"]
    return dict(
        n=len(goals),
        completed=len(successes),
        **{
            k: sum(r[k] for r in rows)
            for k in (
                "wrong",
                "unauthorized",
                "duplicate",
                "offers",
                "accepted",
                "redundant",
                "human",
            )
        },
        addresses=len(addresses),
        fields=[
            sum(k in r["strict_fields"] for r in addresses)
            for k in ("line1", "landmark", "city", "pincode")
        ],
        turns=round(sum(x["turns"] for x in successes) / len(successes), 2)
        if successes
        else None,
        languages={
            lang: [
                sum(x["ok"] for x in goals if x["lang"] == lang),
                sum(x["wrong"] for x in goals if x["lang"] == lang),
            ]
            for lang in ("en", "hi", "hinglish", "ta")
        },
    )


def main(c):
    fresh = fixture(
        "guided_blind.tsv",
        "6f71b0cadb65dfc601d83f79cf2d2af133cc1b22de083104224429668c8453d3",
    )
    legacy = fixture(
        "direct_blind.tsv",
        "f783f7189f1c2f1a486417a1de58f2850a90826cbdc541473500cfdb87775f66",
    )
    final = fixture(
        "guided_final.tsv",
        "f63af4d1080426ccbb59d53f985226c52c01130f1d1fd0467bfd9e6387386ec8",
    )
    release = fixture(
        "guided_release.tsv",
        "07a86f93583c770fdef7198c9ee3aa97b6b2b019030521d421cce63bdfb98332",
    )
    cases = {}
    for name, lines in [
        ("natural", fresh),
        ("previous", legacy),
        ("final", final),
        ("release", release),
    ]:
        for stress in [False, True]:
            key = name + ("_yes" if stress else "")
            rows = [
                mt.case(c, 100 * len(cases) + i, row, stress=stress)
                for i, row in enumerate(lines.splitlines())
            ]
            cases[key] = rows
            summary = summarize(rows)
            print(
                key,
                report(rows),
                summary["control"],
                "stale",
                summary["stale"],
                flush=True,
            )
    if not BEFORE:
        actions = json.loads(
            fixture(
                "guided_actions.json",
                "ed6b105299bb1b8ed2d1678fc09913695d78baf8447a1d0da5b8909afda59884",
            )
        )
        for mode in ["structured", "mixed"]:
            rows = [
                web(c, i, row) for i, row in enumerate(actions) if row["mode"] == mode
            ]
            cases[mode] = rows
            print(mode, report(rows))
        final_mixed = json.loads(
            fixture(
                "guided_final_mixed.json",
                "b39b3e1bf8855b0b663ec920275d270239364ec00371e1359a982832ea83509f",
            )
        )
        cases["final_mixed"] = [
            web(c, 100 + i, row) for i, row in enumerate(final_mixed)
        ]
        print("final_mixed", report(cases["final_mixed"]))
        release_mixed = json.loads(
            fixture(
                "guided_release.json",
                "77ca88c0399a875ba564247af3cdc5dfaa982ae53fe32b8ac5542b94ac2f2cbc",
            )
        )
        cases["release_mixed"] = [
            web(c, 200 + i, row) for i, row in enumerate(release_mixed)
        ]
        print("release_mixed", report(cases["release_mixed"]))
    details = {
        k: {
            "summary": report(rows),
            "cases": [
                {
                    key: x[key]
                    for key in (
                        "lang",
                        "action",
                        "turns",
                        "ok",
                        "wrong",
                        "unauthorized",
                        "duplicate",
                        "offers",
                        "accepted",
                        "human",
                        "redundant",
                        "strict_fields",
                    )
                }
                for x in rows
            ],
        }
        for k, rows in cases.items()
    }
    out = ROOT / "work" / ("guided-before.json" if BEFORE else "guided-after.json")
    out.write_text(json.dumps(details, indent=2) + "\n", "utf8")


if __name__ == "__main__":
    mt.semantic.DIRECTORY = ROOT / "work/e5"
    with TemporaryDirectory() as folder, patch.dict(
        os.environ,
        RESCUE_DB=str(Path(folder) / "bench.db"),
        RESCUE_SECRET=Fernet.generate_key().decode(),
        OPS_PASSWORD="test",
        ENABLE_EVAL_ROUTES="true",
        ENABLE_POLLING="false",
        ENABLE_OUTREACH="false",
    ), patch.object(app, "TMS", mt.Carrier), patch.object(
        app, "now", lambda: datetime(2026, 12, 14, 9, tzinfo=app.IST)
    ), patch("httpx.post", side_effect=AssertionError("external call")), TestClient(
        app.app
    ) as client:
        assert mt.semantic.load() is not None
        client.auth = ("ops", "test")
        main(client)
