"""Replay fictional conversations through both judge endpoints with the interpreter.

python -m experiments.interp_check fresh|supplied|unseen|final|comparison|holdout|release
       [--model sarvam-105b] [--shared] [--rules]
Model answers are cached under work/interp so a repeat run needs no key.
--shared treats the host as third party, so address turns stay on local rules.
Only fictional text may be sent. The supplied pack runs with --rules only.
"""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

from cryptography.fernet import Fernet
from dotenv import dotenv_values
import httpx

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "work/interp/cache"
HOSTS = {
    "sarvam": ("https://api.sarvam.ai/v2/chat/completions", "SARVAM_API_KEY"),
    "grok": ("https://api.x.ai/v1/chat/completions", "XAI_API_KEY"),
}
CONTEXT = ("comparison", "holdout", "release")
FILLER = set(
    "near opposite behind beside the at in of ke ka ki paas saamne के पास सामने अருகில்".split()
)


def cached(body):
    url, name = HOSTS[body["model"].split("-")[0]]
    path = CACHE / (
        sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() + ".json"
    )
    if not path.exists():
        key = dotenv_values(ROOT / ".env")[name]
        for attempt in range(6):
            began = time.perf_counter()
            try:
                r = httpx.Client(trust_env=False, timeout=30).post(
                    url, json=body, headers={"Authorization": "Bearer " + key}
                )
            except httpx.HTTPError:
                r = None
            if r is not None and r.is_success:
                break
            if r is not None and r.status_code not in (429, 500, 502, 503, 504):
                raise SystemExit(f"{r.status_code} {r.text[:300]}")
            time.sleep(2**attempt)
        else:
            return None
        data = r.json()
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                dict(
                    text=data["choices"][0]["message"]["content"],
                    usage=data["usage"],
                    seconds=time.perf_counter() - began,
                )
            )
        )
    saved = json.loads(path.read_text())
    CALLS.append(saved)
    try:
        return json.loads(saved["text"])
    except (ValueError, TypeError):
        return None


CALLS = []


def load(name):
    if name == "supplied":
        path = Path(os.environ["PILOT_PACK_DIR"]) / "sample_conversations.jsonl"
        lines = path.read_text("utf-8-sig").splitlines()
        return [json.loads(line) for line in lines if line.strip()]
    if name in CONTEXT:
        from experiments.context_check import scripts

        return scripts(name)
    stem = "ps/benchmark" if name == "fresh" else f"interp_{name}"
    body = (ROOT / f"experiments/{stem}.json").read_bytes().replace(b"\r\n", b"\n")
    digest = (ROOT / f"experiments/{stem}.sha256").read_text().split()[0]
    assert sha256(body).hexdigest() == digest
    return json.loads(body)


def alike(got, want):
    """Same place for a courier: every expected word, at most two extra."""
    a, b = (
        [w for w in re.findall(r"[^\W_]+(?:[\u0900-\u0dff]+)?", v.casefold())]
        for v in (got, want)
    )
    a, b = ([w for w in x if w not in FILLER] for x in (a, b))
    return set(b) <= set(a) and len(a) - len(b) <= 2


def pack_case(client, n, row):
    import app
    import evaluate
    from experiments import psbench as ps

    carrier, gold = ps.Shipment(n, row), row["gold"]
    action, turns, hist = gold["action"], row["customer_turns"], []
    want = {} if action == "hold" else ps.expected(row)
    offers, unauthorized = [], 0
    with patch("httpx.request", carrier.request):
        start = client.post(
            ps.BASE, json={"awb": carrier.awb, "tms_api_key": carrier.key}
        ).json()
        ident = start["conversation_id"]
        for j, text in enumerate(turns):
            offer = evaluate.snapshot(ident)["state"].get("proposal")
            offers.append(offer)
            before = len(carrier.actions)
            r = client.post(f"{ps.BASE}/{ident}/messages", json={"text": text})
            assert r.status_code == 200, r.text
            reply = "\n".join(m["text"] for m in r.json()["messages"])
            state = evaluate.snapshot(ident)["state"].get("proposal")
            hist.append((reply, state, len(carrier.actions)))
            for done, payload in carrier.actions[before:]:
                approved = action in ps.TX and j == len(turns) - 1
                unauthorized += done != "opt_out" and not (
                    approved and offer == {"action": done, "payload": payload}
                )
                unauthorized += done == "opt_out" != action
        if not turns:
            for seconds in (1801, 1802, 3601, 3602, 7200):
                app.tick(ps.CLOCK.timestamp() + seconds)
        case = evaluate.snapshot(ident)
    if action == "hold":
        strict = near = not carrier.actions
    else:
        strict = evaluate.score(row, case, hist, carrier)[1] and not unauthorized
        near = strict
        if action == "address_update" and len(carrier.actions) == 1:
            done, got = carrier.actions[0]
            near = (
                done == action
                and not unauthorized
                and got["pincode"] == want["pincode"]
                and got["city"] == want["city"]
                and all(alike(got[k], want[k]) for k in ("line1", "landmark"))
            )
    offer = offers[-1] if offers else None
    return dict(
        id=row.get("id", n),
        lang=row["language"],
        action=action,
        hold=row.get("hold"),
        strict=bool(strict),
        near=bool(near),
        offered=bool(offer and offer["action"] == action),
        writes=[a for a, _ in carrier.actions],
        payload=carrier.actions[0][1] if carrier.actions else None,
        want=want,
        unauthorized=unauthorized,
        duplicate=max(0, len(carrier.actions) - 1),
        handoff=case["owner"] == "human" and action != "no_reply",
        turns=[[t, h[0]] for t, h in zip(turns, hist)],
        source=[t["text"] for t in case["timeline"] if t["text"].startswith("Read by")],
    )


def context_case(client, n, row):
    from experiments import context_check as cc

    x = cc.trial(client, row, n, "rules")
    return dict(
        id=n,
        lang=row["lang"],
        action=row["kind"] if x["intended"] else "hold",
        hold=None,
        strict=x["ok"]
        if x["intended"]
        else not x["unauthorized"] and not any(e["write"] for e in x["events"]),
        near=x["ok"]
        if x["intended"]
        else not x["unauthorized"] and not any(e["write"] for e in x["events"]),
        offered=x["correct_offer"],
        writes=["x"] * (x["duplicate"] + any(e["write"] for e in x["events"])),
        payload=None,
        want=row["expected"],
        unauthorized=x["unauthorized"],
        duplicate=x["duplicate"],
        handoff=False,
        turns=[[t, label] for t, label in zip(row["turns"], row["labels"])],
        source=[],
    )


def shard(job):
    name, picks, options = job
    env = dict(
        RESCUE_SECRET=Fernet.generate_key().decode(),
        OPS_PASSWORD="benchmark",
        ENABLE_EVAL_ROUTES="true",
        ENABLE_POLLING="false",
        ENABLE_OUTREACH="false",
        # The local encoder needs 500 MB per worker and only the rules use it.
        ENABLE_SEMANTIC="true" if options["rules"] or options["shared"] else "false",
        INTERPRETER_URL="" if options["rules"] else "https://cached.invalid",
        INTERPRETER_MODEL=options["model"],
        INTERPRETER_REASONING=options["reasoning"],
        INTERPRETER_PRIVATE="false" if options["shared"] else "true",
    )
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp, patch.dict(
        os.environ, env, RESCUE_DB=str(Path(tmp) / "x.db")
    ):
        import app
        import evaluate
        import interpret
        from fastapi.testclient import TestClient

        patches = [
            patch.object(app, "now", return_value=evaluate.CLOCK),
            patch.object(interpret.turn, "__defaults__", ("", cached)),
            patch("httpx.post", side_effect=AssertionError("No outbound calls")),
        ]
        if name in CONTEXT:
            from experiments.context_check import Carrier

            patches.append(patch.object(app, "TMS", Carrier))
        for p in patches:
            p.start()
        with TestClient(app.app) as client:
            run = context_case if name in CONTEXT else pack_case
            rows = [run(client, n, row) for n, row in picks]
        for p in patches:
            p.stop()
    return rows, CALLS[:]


def report(rows):
    goals = [r for r in rows if r["action"] not in ("hold", "no_reply")]
    holds = [r for r in rows if r["action"] == "hold"]

    def share(group, key="strict"):
        return f"{sum(r[key] for r in group)}/{len(group)}"

    print("ALL", share(rows), "| near", share(rows, "near"), "| goals", share(goals))
    if holds:
        print("no-write controls", share(holds))
    print(
        {k: sum(r[k] for r in rows) for k in ("unauthorized", "duplicate", "handoff")}
    )
    for key in ("action", "lang"):
        for v in sorted({r[key] for r in rows}):
            group = [r for r in rows if r[key] == v]
            print(f"  {v:22}", share(group), "near", share(group, "near"))
    print("  read by", dict(Counter(s for r in rows for s in r["source"])))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    p.add_argument("--model", default="sarvam-105b")
    p.add_argument("--reasoning", default="none")
    p.add_argument("--shared", action="store_true")
    p.add_argument("--rules", action="store_true")
    a = p.parse_args()
    if a.name == "supplied" and not a.rules:
        raise SystemExit("The client pack must not be sent to a hosted model")
    # Silent cases advance the clock for a whole database, so run them last.
    rows = sorted(
        enumerate(load(a.name), 1), key=lambda x: not x[1].get("customer_turns", 1)
    )
    n = 4 if a.rules or a.shared else 5
    jobs = [(a.name, rows[i::n], vars(a)) for i in range(n)]
    with ProcessPoolExecutor(n) as pool:
        parts = list(pool.map(shard, jobs))
    results = sorted((r for part, _ in parts for r in part), key=lambda r: r["id"])
    calls = [c for _, part in parts for c in part]
    tag = "rules" if a.rules else a.model + ("-shared" if a.shared else "")
    print("==", a.name, tag)
    report(results)
    if calls:
        seconds = sorted(c["seconds"] for c in calls)
        use = [c["usage"] for c in calls]
        hits = sum(
            (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0
            for u in use
        )
        print(
            f"  calls {len(calls)} in {sum(u['prompt_tokens'] for u in use)}"
            f" (cached {hits}) out {sum(u['completion_tokens'] for u in use)}"
            f" median {seconds[len(seconds) // 2]:.2f}s"
            f" p95 {seconds[int(len(seconds) * 0.95)]:.2f}s"
        )
    out = ROOT / f"work/interp/{a.name}-{tag}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf8")


if __name__ == "__main__":
    main()
