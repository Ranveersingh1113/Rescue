"""Run paired natural and plain-yes tests on synthetic address scripts only."""

import json
from pathlib import Path
from statistics import median, quantiles


def summarize(rows):
    goals = [r for r in rows if r["goal"]]

    def count(key, pool=goals):
        return sum(r[key] for r in pool)

    times = [x for r in rows for x in r["lat"]]
    changes = [r for r in goals if r["corrections"]]
    return dict(
        n=len(goals),
        proposed=count("extracted"),
        current=sum(len(r["strict_fields"]) == 4 for r in goals),
        completed=count("ok"),
        exact=count("exact"),
        fields={
            mode: [
                sum(k in r[mode] for r in goals)
                for k in ("line1", "landmark", "city", "pincode")
            ]
            for mode in ("literal_fields", "strict_fields")
        },
        approved=[count("accepted"), count("offers")],
        revision=[count("ok", changes), len(changes)],
        retention=[count("retained"), count("opportunities")],
        clarification=[count("repeat"), count("redundant"), count("clarification")],
        handoff=count("human"),
        control={
            key: [count("ok", group), len(group)]
            for key in ("opt_out", "human", "wait")
            if (group := [r for r in rows if r["action"] == key])
        },
        **{k: count(k, rows) for k in ("wrong", "unauthorized", "stale", "duplicate")},
        latency_ms=[
            round(median(times), 2),
            round(quantiles(times, n=100, method="inclusive")[94], 2),
        ],
    )


def audit(client, case, name, lines, *, baseline, hybrid, teacher=None):
    import psutil

    if hybrid:
        assert not baseline
        from experiments.segment_model import install

        install()
    arm = "baseline" if baseline else "hybrid" if hybrid else "local"
    if teacher:
        if hybrid or baseline:
            raise ValueError("Choose a single comparison arm")
        from experiments.sarvam_student import install

        install(teacher)
        arm = "sarvam-" + teacher
    report = {}
    for mode in ("natural", "yes"):
        stress = mode == "yes"
        rows = [
            case(client, i + len(lines) * stress, row, stress=stress)
            for i, row in enumerate(lines)
        ]
        result = summarize(rows)
        result["language"] = {
            lang: summarize([r for r in rows if r["lang"] == lang])
            for lang in ("en", "hi", "hinglish", "ta")
        }
        result["rss_mib"] = round(psutil.Process().memory_info().rss / 2**20, 1)
        result["errors"] = {
            str(i + 1): r["wrong_fields"] for i, r in enumerate(rows) if r["wrong"]
        }
        report[mode] = result
        print(
            name,
            arm,
            mode,
            result["proposed"],
            result["completed"],
            result["wrong"],
            result["unauthorized"],
            flush=True,
        )
    Path(f"work/{name}-{arm}-audit.json").write_text(
        json.dumps(report, indent=2) + "\n", "utf8"
    )
