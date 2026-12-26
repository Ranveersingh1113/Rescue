"""Author an unseen fictional exam with Grok. Only the specs below leave this machine.

The system under test uses a different provider. The author never sees the engine,
its prompt or earlier fixtures. Structural checks only: nobody reads the messages
before the first score. python -m experiments.interp_set --generate NAME SEED
"""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import sys

from dotenv import dotenv_values
import httpx

ROOT = Path(__file__).resolve().parents[1]
MODEL = "grok-4.7"
LANGS = {
    "en": "Indian English, casual WhatsApp typing",
    "hinglish": "Hinglish: Hindi mixed with English, typed ONLY in Latin letters a-z",
    "hi": "Hindi in Devanagari script",
    "ta": "colloquial Tamil in Tamil script",
}
CITIES = [
    ("Mumbai", "400013"),
    ("Delhi", "110033"),
    ("Pune", "411014"),
    ("Chennai", "600042"),
    ("Kolkata", "700019"),
    ("Jaipur", "302017"),
]
# Monday 14 December 2026 is "today" in every replay.
DAYS = ["today", "tomorrow", "day after tomorrow", "Thursday (say the weekday)"]
SLOTS = ["morning", "afternoon", "evening"]
REASON = {
    "address_update": "ADDRESS_ISSUE",
    "prepaid": "COD_NOT_READY",
    "rto": "CUSTOMER_REFUSED",
}
HOLD = {
    "question": "asks a question about what the bot just read back, without agreeing",
    "defer": "says they need time or must check with someone first, without agreeing",
    "reject": "says no to the thing just read back, without giving a replacement",
    "conditional": "agrees only if some condition is met that the bot has not promised",
    "other": "does not agree and asks to do a clearly different kind of thing instead",
}

BRIEF = """You write fictional customer messages for testing a parcel delivery chatbot in India.
A cash-on-delivery parcel could not be delivered. The bot messaged the customer on WhatsApp.
For every spec return the customer's messages in order, one string per listed turn. No bot lines.
Language for every message: {lang}.
Write like many different real people: varied age, mood, formality, length, typos, slang, indirect phrasing. Do not reuse sentence patterns between items. Avoid textbook phrasing.
Between customer turns the bot reads back exactly what it is about to do and asks for confirmation.
A turn described as APPROVE is a short natural agreement to that read-back, worded differently in every item, not just a bare yes.
Invent all place names. No personal names, phone numbers, emails or order numbers.
For address items the first message must contain a unit number, a building or street, a nearby landmark, the city and the PIN exactly as given, in any order and in natural sentences. Also return line1 and landmark, each copied character for character from your message. line1 is the unit plus building or street as one contiguous piece. landmark is only the name of the nearby place, without words such as near, opposite or behind. For all other items return empty strings for line1 and landmark."""


def specs(seed):
    rng = random.Random(seed)
    rows = []

    def add(lang, action, turns, gold, city=None, hold=None):
        city = city or rng.choice(CITIES)
        rows.append(
            dict(
                id=len(rows) + 1,
                language=lang,
                city=city[0],
                reason_code=REASON.get(
                    action,
                    rng.choice(["CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED"]),
                ),
                hold=hold,
                spec=turns,
                gold=gold,
            )
        )

    def booking():
        return rng.randrange(4), rng.choice(SLOTS)

    def ask(day, slot):
        return f"asks for delivery {DAYS[day]} in the {slot}"

    def request(action, city):
        if action == "reattempt":
            day, slot = booking()
            return ask(day, slot), dict(action=action, day_offset=day, slot=slot)
        if action == "prepaid":
            return "wants to pay online or by UPI instead of cash", dict(action=action)
        if action == "rto":
            return (
                "does not want the parcel and tells you to send it back to the seller",
                dict(action=action),
            )
        return (
            f"gives the correct delivery address in {city[0]} with PIN {city[1]}",
            dict(action=action, pincode=city[1]),
        )

    for lang in LANGS:
        for action, n in [
            ("reattempt", 8),
            ("address_update", 7),
            ("prepaid", 4),
            ("rto", 5),
        ]:
            for _ in range(n):
                city = rng.choice(CITIES)
                first, gold = request(action, city)
                add(lang, action, [first, "APPROVE"], gold, city)
        for _ in range(3):  # Changes their mind at the read-back.
            a, b = booking(), booking()
            while a == b:
                b = booking()
            add(
                lang,
                "reattempt",
                [
                    ask(*a),
                    f"changes it: wants {DAYS[b[0]]} in the {b[1]} instead",
                    "APPROVE",
                ],
                dict(action="reattempt", day_offset=b[0], slot=b[1]),
            )
        for i, (hold, text) in enumerate(HOLD.items()):
            for action in (
                ("reattempt", "rto") if i % 2 else ("prepaid", "address_update")
            ):
                city = rng.choice(CITIES)
                first, _ = request(action, city)
                add(
                    lang,
                    action,
                    [first, text],
                    dict(action="hold", asked=action),
                    city,
                    hold,
                )
        for action, text, n in [
            (
                "opt_out",
                "tells you to stop messaging or contacting them, wording other than the single word STOP",
                3,
            ),
            (
                "close_politely",
                "is angry and insulting about the service, asks for nothing",
                2,
            ),
            ("no_promise", "asks for a discount, refund or free delivery", 2),
            ("redirect", "asks something with nothing to do with the parcel", 1),
        ]:
            for _ in range(n):
                add(lang, action, [text], dict(action=action))
    return rows


def shape():
    text = {"type": "string"}
    item = dict(
        type="object",
        properties=dict(
            id={"type": "integer"},
            turns={"type": "array", "items": text},
            line1=text,
            landmark=text,
        ),
        required=["id", "turns", "line1", "landmark"],
        additionalProperties=False,
    )
    return dict(
        type="object",
        properties={"items": {"type": "array", "items": item}},
        required=["items"],
        additionalProperties=False,
    )


def fault(row, item):
    turns = item["turns"]
    if len(turns) != len(row["spec"]) or not all(t.strip() for t in turns):
        return "turns"
    text = " ".join(turns)
    script = {"hi": r"[\u0900-\u097f]", "ta": r"[\u0b80-\u0bff]"}.get(row["language"])
    if script and not all(re.search(script, t) for t in turns):
        return "script"
    if row["language"] == "hinglish" and re.search(r"[\u0900-\u0dff]", text):
        return "script"
    if row["reason_code"] == "ADDRESS_ISSUE":
        pin = dict(CITIES)[row["city"]]
        if not item["line1"] or not item["landmark"]:
            return "fields"
        if item["line1"] not in turns[0] or item["landmark"] not in turns[0]:
            return "span"
        if pin not in turns[0] or not re.search(r"\d", item["line1"]):
            return "digits"
    return None


def author(client, rows):
    try:
        return request_batch(client, rows)
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        print("batch failed", type(exc).__name__, flush=True)
        return [], dict(prompt_tokens=0, total_tokens=0)


def request_batch(client, rows):
    ask = [dict(id=r["id"], turns=r["spec"]) for r in rows]
    response = client.post(
        "https://api.x.ai/v1/chat/completions",
        json=dict(
            model=MODEL,
            reasoning_effort="low",
            messages=[
                dict(
                    role="system",
                    content=BRIEF.format(lang=LANGS[rows[0]["language"]]),
                ),
                dict(role="user", content=json.dumps(ask)),
            ],
            response_format=dict(
                type="json_schema",
                json_schema=dict(name="scripts", strict=True, schema=shape()),
            ),
        ),
    )
    response.raise_for_status()
    data = response.json()
    return json.loads(data["choices"][0]["message"]["content"])["items"], data["usage"]


def main(name, seed):
    out_path = ROOT / f"experiments/interp_{name}.json"
    assert not out_path.exists(), "The exam is frozen"
    key = dotenv_values(ROOT / ".env")["XAI_API_KEY"]
    rows = specs(seed)
    done, usage = {}, [0, 0]
    with httpx.Client(
        headers={"Authorization": "Bearer " + key}, timeout=75, trust_env=False
    ) as client:
        for attempt in range(4):
            left = [r for r in rows if r["id"] not in done]
            groups = [
                [r for r in left if r["language"] == lang][i : i + 5]
                for lang in LANGS
                for i in range(0, 45, 5)
            ]
            with ThreadPoolExecutor(12) as pool:
                for items, used in pool.map(
                    lambda g: author(client, g), filter(None, groups)
                ):
                    usage[0] += used["prompt_tokens"]
                    usage[1] += used["total_tokens"] - used["prompt_tokens"]
                    for item in items:
                        row = next((r for r in left if r["id"] == item["id"]), None)
                        if row and not fault(row, item):
                            done[row["id"]] = item
            print("pass", attempt, "accepted", len(done), "of", len(rows), flush=True)
            if len(done) == len(rows):
                break
    out = []
    for row in rows:
        if item := done.get(row["id"]):
            row = {k: v for k, v in row.items() if k != "spec"}
            row.update(synthetic=True, customer_turns=item["turns"])
            if row["gold"]["action"] == "address_update":
                row["gold"].update(line1=item["line1"], landmark=item["landmark"])
                row["gold"]["must_reject_pincode"] = None
            out.append(row)
    body = (json.dumps(out, ensure_ascii=False, indent=1) + "\n").encode()
    out_path.write_bytes(body)
    out_path.with_suffix(".sha256").write_text(sha256(body).hexdigest() + "\n")
    print("saved", len(out), "tokens in/out", usage)


if __name__ == "__main__":
    if sys.argv[1:2] != ["--generate"]:
        raise SystemExit("Pass --generate to spend xAI credits")
    # The first exam was: unseen 20261226
    main(sys.argv[2], int(sys.argv[3]))
