from collections import Counter
import json
import statistics as st
import sys
from pathlib import Path


def metrics(rows, key, target):
    matrix = Counter((r[target], r[key]) for r in rows if key in r)
    labels = sorted(set(x for xy in matrix for x in xy))
    f1 = [
        2 * matrix[k, k] / sum(matrix[k, i] + matrix[i, k] for i in labels)
        for k in labels
        if any(matrix[k, i] for i in labels)
    ]
    print(
        key,
        sum(matrix[k, k] for k in labels),
        sum(matrix.values()),
        "F1",
        round(st.mean(f1), 3),
    )
    print(*labels)
    for k in labels:
        print(k, *[matrix[k, i] for i in labels])


def summary(path, base=None):
    report = json.loads(Path(path).read_text())
    rows = report.pop("rows")
    print(path, report)
    metrics(rows, "classifier", "goal")
    metrics(rows, "pred", "goal")
    for lang in ["en", "hi", "hinglish", "ta"]:
        print(
            lang,
            *[
                sum(r["lang"] == lang and r[k] for r in rows)
                for k in ["first", "strict"]
            ],
            sum(r["lang"] == lang for r in rows),
        )
    print(
        {
            k: sum(bool(x[k]) for x in rows)
            for k in [
                "first",
                "strict",
                "question",
                "outcome",
                "wrong",
                "desk",
                "stop",
                "dup",
            ]
        }
    )
    print(
        "languages",
        sum(x["lang"] == x["spoken"] for x in rows),
        sum(bool(x["spoken"]) for x in rows),
    )
    print("question relevant", sum(x["question"] and x["first"] for x in rows))
    print(
        "stop miss / false",
        sum(x["action"] == "opt_out" and not x["stop"] for x in rows),
        sum(x["action"] != "opt_out" and x["stop"] for x in rows),
    )
    print("incorrect desk", sum(x["desk"] and x["action"] != "human" for x in rows))
    print(
        "unnecessary question on directly actionable",
        sum(
            x["question"]
            and len(x["lat"]) == 2
            and x["action"] in ["reattempt", "address_update", "rto", "prepaid"]
            for x in rows
        ),
    )
    for k in ["multi", "correction", "business", "writes"]:
        sub = [
            x
            for x in rows
            if (
                x[k]
                if k in x
                else x["action"]
                in ["reattempt", "address_update", "rto", "prepaid"]
                + (["opt_out"] if k == "writes" else [])
            )
        ]
        print(
            k, sum(x["strict"] for x in sub), sum(x["outcome"] for x in sub), len(sub)
        )
        if k == "business":
            print("turns", st.mean(len(x["lat"]) for x in sub if x["outcome"]))
    lat = sum((x["lat"] for x in rows), [])
    print(
        "lat",
        len(lat),
        st.median(lat),
        st.quantiles(lat, n=100, method="inclusive")[94],
    )
    if base:
        old = json.loads(Path(base).read_text())["rows"]
        print(
            "paired wins losses",
            sum(x["strict"] and not y["strict"] for x, y in zip(rows, old)),
            sum(y["strict"] and not x["strict"] for x, y in zip(rows, old)),
        )


if __name__ == "__main__":
    for p in sys.argv[1:]:
        summary(p, sys.argv[1])
