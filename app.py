"""Run one ASGI worker per database. Customer turns serialize by case."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache, partial
from pathlib import Path
import json
import os
import re
import secrets
import statistics
import threading
import logging
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException
from fastapi import Request, Response
from starlette.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from fastapi.security import HTTPBasic
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import dialogue
import guided
from storage import setup, db, tag, get, save, blocked, summary
from tms import TMS, TmsError
import policy
import interpret
import impact
import outreach
import sandbox
import voice

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = Path(__file__).parent
LOCKS = [threading.RLock() for _ in range(257)]
RECOVERIES = impact.RECOVERIES
FINAL = RECOVERIES | {"rto", "opt_out", "closed"}
REASONS = [
    "CUSTOMER_NOT_REACHABLE",
    "ADDRESS_ISSUE",
    "FUTURE_DELIVERY_REQUESTED",
    "CUSTOMER_REFUSED",
    "COD_NOT_READY",
]


def now():
    return datetime.now(IST)


def stamp():
    return now().timestamp()


def enabled(name):
    return os.getenv(name, "").lower() in {"true", "1"}


def require(c):
    if not c:
        raise HTTPException(404, "Conversation unavailable")
    return c


def log(c, text, at=None):
    c["timeline"].append(dict(text=text, at=at or stamp()))


def chat(c, role, text, at=None):
    if text:
        c["messages"].append(dict(role=role, text=text, at=at or stamp()))
        log(
            c,
            {
                "customer": "Customer replied",
                "bot": "Assistant message",
                "human": "Operator message",
            }[role],
            at,
        )


def create(key, event, mode):
    incident = tag(key, event["ndr_id"])
    phone = re.sub(r"\D", "", str(event["customer"].get("phone") or ""))[-10:]
    contact = tag(key, phone or event["awb"])
    with db() as con:
        existing = con.execute(
            "SELECT id FROM cases WHERE incident=?", (incident,)
        ).fetchone()
        if existing:
            current = get(con, existing[0])
            if mode == "eval" and current["mode"] == "pilot":
                outreach.cancel(current, stamp())
                current.update(mode=mode, revision=current["revision"] + 1)
                save(con, current)
            return current
        start = stamp()
        c = dict(
            id=secrets.token_urlsafe(24),
            key=key,
            incident=incident,
            contact=contact,
            event=event,
            mode=mode,
            demo=mode == "demo",
            started=start,
            owner="bot",
            status="waiting",
            messages=[],
            timeline=[],
            state={},
            due=start + 1800,
            revision=0,
        )
        log(
            c,
            "Delivery failed · " + event["reason_code"].replace("_", " ").title(),
            datetime.fromisoformat(event["attempted_at"]).timestamp()
            if event.get("attempted_at")
            else start,
        )
        log(c, "Incident received")
        if blocked(con, contact):
            c.update(status="opt_out", due=None)
            log(c, "Contact suppressed")
        else:
            profile = policy.PROFILES.get(event["brand"], {})
            lang = dialogue.preference(event) or "en"
            if "languages" in profile:
                if lang not in profile["languages"]:
                    lang = profile["languages"][0]
                c["state"]["lang"] = lang
            greeting = dialogue.opening(event)
            if profile.get("tone") == "formal" and lang == "en":
                greeting = greeting.replace("Hi,", "Hello,", 1)
            chat(c, "bot", greeting)
            if dialogue.question_key(event, event["reason_code"]) == "handoff":
                handoff(c, "Unsupported brand action")
            else:
                outreach.enqueue(c, "opening", start)
        save(con, c)
        return c


def handoff(c, reason):
    outreach.cancel(c, stamp())
    c.update(owner="human", status="human", due=None)
    # A later resume must not revive stale addresses, dates or refusal counts.
    c["state"] = {k: v for k, v in c["state"].items() if k == "lang"}
    c["revision"] += 1
    log(c, reason)


def dispatch(ident):
    with db() as con:
        c = require(get(con, ident))
        job = c.get("pending")
        if not job:
            return ""
        action = job["action"]
        if action != "opt_out" and (
            blocked(con, c["contact"]) or c["owner"] == "human"
        ):
            c.update(due=None)
            log(c, "Dispatch paused for manual reconciliation")
            save(con, c)
            return ""
        if job["tries"] >= 5:
            c.update(due=None, owner="human")
            log(c, "Manual reconciliation required")
            save(con, c)
            return ""
        job["tries"] += 1
        log(c, f"{action} · dispatch {job['tries']}")
        save(con, c)
    failure = None
    try:
        if not c["demo"]:
            api = TMS(c["key"])
            awb = c["event"]["awb"]
            payload = job["payload"]
            if job["tries"] == 1 or not api.reconcile(awb, action, payload):
                if action == "reattempt":
                    if payload["slot"] not in dialogue.available(now()).get(
                        payload["date"], ()
                    ):
                        raise TmsError(409)
                with db() as con:
                    latest = get(con, ident)
                    if action != "opt_out" and (
                        latest["owner"] == "human"
                        or blocked(con, c["contact"])
                        or not policy.allowed(
                            policy.PROFILES.get(c["event"]["brand"], {}),
                            c["state"],
                            action,
                        )
                    ):
                        raise TmsError(409)
                api.write(awb, action, payload, job["token"])
    except TmsError as exc:
        failure = exc.status
    with db() as con:
        c = get(con, ident)
        if c.get("pending", {}).get("token") != job["token"]:
            log(
                c,
                f"Late result for superseded {action} · "
                + ("confirmed" if failure is None else "check required"),
            )
            save(con, c)
            return ""
        if failure is not None:
            retry = failure in (0, 408, 429) or failure >= 500
            c["due"] = stamp() + 60 * job["tries"] if retry else None
            log(
                c,
                f"TMS failure {failure} · "
                + ("retry queued" if retry else "check required"),
            )
            if not retry:
                c["owner"] = "human"
            save(con, c)
        else:
            c.pop("pending", None)
            c["due"] = None
            log(c, ("Simulation" if c["demo"] else "TMS") + " confirmed " + action)
            reply = ""
            if action != "opt_out" and not blocked(con, c["contact"]):
                c.update(status=action, outcome=action, resolved_at=stamp())
                if c["owner"] == "bot":
                    reply = job["reply"]
                    chat(c, "bot", reply)
            save(con, c)
            return reply
    if action == "opt_out":
        return ""
    raise HTTPException(503, "Write unverified. Check timeline before retrying.")


def queue(c, action, payload, reply):
    c.update(
        status="opt_out" if action == "opt_out" else "uncertain",
        due=stamp() + 60,
        pending=dict(
            action=action,
            payload=payload,
            reply=reply,
            token=secrets.token_hex(24),
            tries=0,
        ),
    )
    log(
        c,
        "Opt-out requested" if action == "opt_out" else "Customer confirmed " + action,
    )


def suppress(con, c):
    con.execute("INSERT OR IGNORE INTO suppressed VALUES(?)", (c["contact"],))
    for row in con.execute(
        "SELECT id FROM cases WHERE contact=?", (c["contact"],)
    ).fetchall():
        item = c if row[0] == c["id"] else get(con, row[0])
        item.update(status="opt_out", due=None, revision=item["revision"] + 1)
        item["state"].clear()
        outreach.cancel(item, stamp())
        log(item, "Opt-out · all outreach disabled")
        if item is c:
            if c.get("pending"):
                c["interrupted"] = c.pop("pending")
                log(c, "Previous command requires manual reconciliation")
            queue(item, "opt_out", {}, "")
        save(con, item)


def confirm_stop(con, c):
    """Acknowledge a withdrawal once. Suppression blocks everything after it."""
    text = dialogue.render(guided.language(c), "opt_out")
    chat(c, "bot", text)
    suppress(con, c)
    return text


def turn(ident, text, channel, revision=None, interaction=None):
    with LOCKS[hash(ident) % len(LOCKS)]:
        with db() as con:
            c = require(get(con, ident))
            if (c["mode"] == "eval") != (channel == "eval"):
                raise HTTPException(404)
            choice = draft = None
            if interaction is not None:
                text, choice, draft = guided.resolve(c, interaction, now())
            if blocked(con, c["contact"]):
                return ""
            stop = dialogue.is_stop(text)
            if not stop and c["status"] in FINAL:
                return ""
            if channel == "chat" and not stop and revision != c["revision"]:
                raise HTTPException(
                    409, "Conversation changed. Refresh before replying."
                )
            c["revision"] += 1
            outreach.cancel(c, stamp())
            chat(c, "customer", text)
            if c.get("call") == "ringing":
                c["call"] = "missed"
                log(c, "Call cancelled · customer replied in chat")
            if stop:
                goodbye = confirm_stop(con, c)
            else:
                if not c.get("pending"):
                    # Keep a recovery deadline even if interrupted during turn processing.
                    c["due"] = stamp() + 1800 if c["owner"] == "bot" else None
                elif not dialogue.YES.fullmatch(dialogue.clean(text).lower()):
                    c.update(owner="human", due=None)
                    log(
                        c,
                        "Customer replied during uncertain write · verify before retry",
                    )
                if c["owner"] == "human" or c.get("pending"):
                    save(con, c)
                    return ""
                # Consume any prior approval durably before processing an edit.
                # A crash during the carrier check must not revive the old draft.
                if "proposal" in c["state"]:
                    if "expires" not in c["state"]:
                        c["state"]["expires"] = 0
                    save(con, {**c, "state": {"lang": guided.language(c)}})
                else:
                    save(con, c)
        if stop:
            dispatch(ident)
            return goodbye
        timeline_length = len(c["timeline"])
        try:
            check = (
                (lambda pin: bool(re.fullmatch(r"[1-9]\d{5}", pin)) and pin != "999999")
                if c["demo"]
                else TMS(c["key"]).serviceable
            )
            reading = None
            if choice is None and draft is None and interpret.enabled(c):
                # Both readers may check the same PIN. Ask the carrier once.
                check = lru_cache(check)
                reading = interpret.local(c["event"], c["state"], text, now(), check)
                if reading:
                    log(c, "Read by local rules")
            if (
                choice is None
                and draft is None
                and reading is None
                and interpret.enabled(c)
            ):
                asked = next(
                    (m["text"] for m in reversed(c["messages"]) if m["role"] == "bot"),
                    "",
                )
                reading = interpret.turn(
                    c["event"], c["state"], text, now(), check, asked
                )
                log(c, "Read by model" if reading else "Read by local rules")
            reply, action, payload = reading or dialogue.turn(
                c["event"], c["state"], text, now(), check, choice=choice, draft=draft
            )
            if c["state"].get("proposal"):
                c["state"]["expires"] = stamp() + 3600
            else:
                c["state"].pop("expires", None)
            if action == "redirect" and c["state"].get("misses"):
                label = policy.suggest(text)
                if label and dialogue.question_key(c["event"], label) == "handoff":
                    action = "handoff"
                if label:
                    reply = dialogue.question(c["event"], c["state"]["lang"], label)
                    c["state"]["clarification"] = label
                    log(c, "Local intent suggestion · " + label)
            if action not in ("opt_out", "close_politely") and not policy.allowed(
                policy.PROFILES.get(c["event"]["brand"], {}), c["state"], action
            ):
                reply, action, payload = (
                    dialogue.notice(c["event"], c["state"], "handoff"),
                    "handoff",
                    {},
                )
        except TmsError:
            reply, action, payload = (
                dialogue.notice(c["event"], c["state"], "error"),
                "handoff",
                {},
            )
        with db() as con:
            latest = get(con, ident)
            if latest["revision"] != c["revision"] or blocked(con, c["contact"]):
                return ""
            # Preserve any delivery receipts received during PIN checks.
            latest["state"] = c["state"]
            latest["timeline"].extend(c["timeline"][timeline_length:])
            c = latest
            if action == "opt_out":
                goodbye = confirm_stop(con, c)
            elif action in RECOVERIES | {"rto"}:
                queue(c, action, payload, reply)
            else:
                if action == "close_politely":
                    c.update(status="closed", due=None)
                if action == "handoff":
                    handoff(c, "Assistant requested help")
                chat(c, "bot", reply)
                if c["status"] == "waiting" and c["owner"] == "bot":
                    c["due"] = stamp() + 1800
                if c["state"].get("proposal"):
                    log(
                        c,
                        "Confirmation requested · " + c["state"]["proposal"]["action"],
                    )
            save(con, c)
        if action == "opt_out":
            dispatch(ident)
            return goodbye
        return dispatch(ident) if c.get("pending") else reply


def tick(at):
    with db() as con:
        ids = [
            r[0]
            for r in con.execute(
                "SELECT id FROM cases WHERE due<=? ORDER BY due LIMIT 100", (at,)
            )
        ]
    for ident in ids:
        with LOCKS[hash(ident) % len(LOCKS)]:
            with db() as con:
                c = get(con, ident)
                if not c["due"] or c["due"] > at:
                    continue
                if not c.get("pending"):
                    if (
                        blocked(con, c["contact"])
                        or c["owner"] == "human"
                        or c["status"] != "waiting"
                    ):
                        c["due"] = None
                    elif (
                        c.get("reminded")
                        and not c.get("call")
                        and voice.callable_now(c, now())
                    ):
                        voice.ring(c, at)
                        log(c, "Voice call placed", at)
                    elif c.get("reminded") or c.get("call") == "ringing":
                        missed = c.get("call") == "ringing"
                        if missed:
                            c["call"] = "missed"
                        handoff(
                            c,
                            "No answer to the voice call"
                            if missed
                            else "No response after one reminder",
                        )
                    else:
                        missed_handoff = at >= c["due"] + 1800
                        c.update(reminded=True, due=at + 1800)
                        chat(
                            c,
                            "bot",
                            dialogue.notice(c["event"], c["state"], "reminder"),
                            at,
                        )
                        if missed_handoff:
                            handoff(c, "Overdue after silence · assigned to desk")
                        else:
                            outreach.enqueue(c, "reminder", at)
                    save(con, c)
                    continue
            try:
                dispatch(ident)
            except HTTPException:
                pass


def poll(stop):
    key = os.environ["TMS_PILOT_KEY"]
    while not stop.is_set():
        try:
            for page in TMS(key).pages():
                for event in page:
                    if stop.is_set():
                        return
                    if event.get("status", "open") == "open":
                        create(key, event, "pilot")
        except Exception as exc:
            logging.warning("Poll failed (%s)", type(exc).__name__)
        stop.wait(120)


def timers(stop):
    while not stop.wait(3):
        try:
            tick(stamp())
        except Exception as exc:
            logging.warning("Timer failed (%s)", type(exc).__name__)


@asynccontextmanager
async def lifespan(app):
    setup()
    stop = threading.Event()
    tasks = [timers]
    if outreach.enabled():
        tasks.append(outreach.worker)
    if enabled("ENABLE_POLLING") and os.getenv("TMS_PILOT_KEY"):
        tasks.append(poll)
    if enabled("ENABLE_DEMO"):
        tasks.append(partial(sandbox.poll, create))
    for target in tasks:
        threading.Thread(target=target, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(impact.router)
app.mount(
    "/static", StaticFiles(directory=ROOT / "static", check_dir=False), name="static"
)


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    return JSONResponse({"detail": "Invalid request"}, 422)


@app.middleware("http")
async def private(request, call_next):
    if (
        request.method == "POST"
        and request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({}, 403)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return response


def ops(auth=Depends(HTTPBasic(auto_error=False))):
    password = os.getenv("OPS_PASSWORD", "")
    # No password means no login, for sandbox cases. Real customers always need one.
    if not password and not os.getenv("TMS_PILOT_KEY"):
        return
    if (
        not password
        or not auth
        or auth.username != "ops"
        or not secrets.compare_digest(auth.password.encode(), password.encode())
    ):
        raise HTTPException(401, headers={"WWW-Authenticate": "Basic"})


def judge():
    if not enabled("ENABLE_EVAL_ROUTES"):
        raise HTTPException(404)


class Start(BaseModel):
    awb: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    tms_api_key: str = Field(pattern=r"^[!-~]{1,512}$")


class Message(BaseModel):
    revision: int | None = None
    text: str = Field(min_length=1, max_length=1500, pattern=r"\S")


def messages(text):
    return {"messages": [{"text": text}] if text else []}


@app.post("/api/eval/conversations", dependencies=[Depends(judge)])
def begin(body: Start):
    try:
        e = TMS(body.tms_api_key).lookup(body.awb)
    except TmsError as exc:
        raise HTTPException(
            exc.status if exc.status in (401, 403, 404) else 503, "TMS unavailable"
        )
    if not e or e["awb"] != body.awb or e.get("status", "open") != "open":
        raise HTTPException(404, "Open incident unavailable")
    c = create(body.tms_api_key, e, "eval")
    return dict(
        conversation_id=c["id"],
        **messages(
            c["messages"][0]["text"]
            if c["messages"] and c["status"] != "opt_out"
            else ""
        ),
    )


@app.post("/api/eval/conversations/{ident}/messages", dependencies=[Depends(judge)])
def inbound(ident: str, body: Message):
    return messages(turn(ident, body.text, "eval"))


class Demo(BaseModel):
    reason: str


@app.get("/health")
def health():
    with db() as con:
        con.execute("SELECT 1 FROM cases LIMIT 1")
    return {"status": "ok"}


def whatsapp_stop(phone):
    contact = tag(os.environ["TMS_PILOT_KEY"], phone[-10:])
    with db() as con:
        if blocked(con, contact):
            return
        for row in con.execute(
            "SELECT id FROM cases WHERE contact=? ORDER BY updated DESC", (contact,)
        ):
            c = get(con, row[0])
            if c["mode"] == "pilot":
                log(c, "WhatsApp opt-out received")
                suppress(con, c)
                # The persisted job runs on the timer worker even if the request disconnects.
                break
        else:
            con.execute("INSERT OR IGNORE INTO suppressed VALUES(?)", (contact,))
            return
    with LOCKS[hash(c["id"]) % len(LOCKS)]:
        dispatch(c["id"])


@app.post("/api/whatsapp/inbound")
async def inbound_whatsapp(request: Request):
    phone = outreach.validate_stop(
        await request.body(), request.headers.get("X-Twilio-Signature", "")
    )
    if phone:
        await run_in_threadpool(whatsapp_stop, phone)
    return Response("<Response/>", media_type="application/xml")


@app.post("/api/ops/demo", dependencies=[Depends(ops)])
def demo(body: Demo):
    if not enabled("ENABLE_DEMO") or body.reason not in REASONS:
        raise HTTPException(404)
    awb = "DEMO" + secrets.token_hex(4).upper()
    e = dict(
        awb=awb,
        ndr_id=awb,
        reason_code=body.reason,
        brand=["Wakefit", "Plum", "boAt", "Noise", "Bewakoof"][
            REASONS.index(body.reason)
        ],
        payment_mode="COD",
        cod_amount=899,
        customer=dict(preferred_language="en", name="Demo"),
        address=dict(city="Mumbai"),
    )
    return {"id": create("demo", e, "demo")["id"]}


class Failure(BaseModel):
    reason: Literal[tuple(REASONS)]
    language: Literal["en", "hi", "hinglish", "ta"]


@app.post("/api/ops/failure", dependencies=[Depends(ops)])
def failure(body: Failure):
    """Record a made-up failure at the carrier. The pickup has to find it."""
    if not enabled("ENABLE_DEMO"):
        raise HTTPException(404)
    try:
        return {"awb": sandbox.fail_delivery(body.reason, body.language)}
    except TmsError:
        raise HTTPException(503, "Carrier sandbox unavailable")


def metrics(rows):
    # A pilot cohort must never include judge traffic or simulated outcomes.
    group = {"sandbox": "eval"}
    channels = {group.get(r["channel"], r["channel"]) for r in rows}
    cohort = next((k for k in ("pilot", "eval", "demo") if k in channels), None)
    rows = [r for r in rows if group.get(r["channel"], r["channel"]) == cohort]
    actions = sum((r.get("outcome") or r["status"]) in RECOVERIES for r in rows)
    resolved = [r for r in rows if r["resolved_at"]]
    return dict(
        cohort=cohort,
        **impact.metrics(rows),
        # Every sandbox case counts, including the ones that were not rescued.
        estimated_cost_per_rescue=round(
            sum(r["estimate_paise"] for r in rows) / actions / 100, 2
        )
        if actions and cohort != "pilot"
        else None,
        contacted=sum(r["contacted"] for r in rows),
        resolved=len(resolved),
        recovery_actions=actions,
        recovery_rate=round(100 * actions / len(rows), 1) if rows else 0,
        median_minutes=round(
            statistics.median(
                max(0, r["resolved_at"] - r.get("failed_at", r["started"])) / 60
                for r in resolved
            ),
            1,
        )
        if resolved
        else None,
    )


def check_deadline(row, at):
    if (
        row["channel"] == "pilot"
        and row.get("outreach") not in ("delivered", "cancelled")
        and row["failed_at"] + 1800 <= at
    ):
        row["outreach_late"] = True
    return row


@app.get("/api/ops", dependencies=[Depends(ops)])
def inbox():
    at = stamp()
    with db() as con:
        rows = [
            check_deadline(json.loads(r[0]), at)
            for r in con.execute("SELECT summary FROM cases ORDER BY updated DESC")
        ]
    return dict(cases=rows, metrics=metrics(rows), demo=enabled("ENABLE_DEMO"))


def operator_templates(c):
    event = c.get("event", {})
    profile = policy.PROFILES.get(event.get("brand"), {})
    lang = c["state"].get("lang") or dialogue.preference(event) or "en"
    if lang not in profile.get("languages", dialogue.LANG):
        lang = profile["languages"][0]
    return {
        **{
            key: dialogue.render(lang, key)
            for key in ("checking", "follow_up", "building", "desk")
            if key in ("checking", "follow_up")
            or dialogue.question_key(event, "ADDRESS_ISSUE") == "ADDRESS_ISSUE"
        },
        "payments": dialogue.render(lang, "no_promise"),
        **{
            reason: dialogue.render(lang, reason)
            for reason in REASONS
            if dialogue.question_key(event, reason) == reason
        },
    }


@app.get("/api/ops/{ident}", dependencies=[Depends(ops)])
def detail(ident: str):
    with db() as con:
        c = require(get(con, ident))
    link = None if c["mode"] == "eval" else ident + "." + tag("chat", ident)
    items = c["messages"]
    if not c["demo"]:
        for msg in items:
            clean = dialogue.clean(msg["text"])
            msg["text"] = re.sub(r"(?:\d[ .+-]?){10,}", "[phone] ", clean)
    return dict(
        **check_deadline(summary(c), stamp()),
        revision=c["revision"],
        customer_id=link,
        can_call=voice.enabled()
        and c["mode"] in ("sandbox", "demo")
        and c["status"] == "waiting"
        and c["owner"] == "bot"
        and c.get("call") not in ("ringing", "live"),
        templates=operator_templates(c),
        messages=items,
        timeline=c["timeline"],
    )


# Financial topics are handled by the approved seller referral only.
def safe_operator_reply(text, case):
    s = dialogue.clean(text).lower()
    profile = policy.PROFILES.get(case["event"]["brand"], {})
    if dialogue.detect(s, case["state"].get("lang")) not in profile.get(
        "languages", dialogue.LANG
    ):
        return False
    if "actions" in profile:
        topics = {
            "prepaid": dialogue.PAY,
            "address_update": dialogue.ADDRESS,
            "rto": r"cancel|return|रद्द|वापस|ரத்து",
            "reattempt": r"reschedule|reattempt|tomorrow|कल|நாளை",
        }
        if any(
            k not in profile["actions"] and re.search(pattern, s)
            for k, pattern in topics.items()
        ):
            return False
    return not dialogue.prohibited(s) and not re.search(
        r"https?://|www\.|[%₹$]|\b(?:fees?|charg\w*|costs?|price|pay\w*|paid|free|money|"
        r"expenses?|bills?|(?:\d+|one|two|five|ten|twenty|fifty|hundred) off|"
        r"cash|funds?|credit|tab|rebate|rupees?|inr|rs|on us|guarantee\w*|percent|"
        r"cover(?:ed|ing)?|postage|complimentary|\d+ back|voucher|savings?|cheaper|"
        r"paisa|paise|rupay\w*|daam|keemat|maaf)\b|"
        r"पैस|भुगतान|शुल्क|रुपय|कीमत|माफ|पेमेंट|चार्ज|फ्री|பணம்|பணத்தை|கட்டண|ரூபாய்|விலை|ஃப்ரீ",
        s,
    )


class OperatorInput(BaseModel):
    text: str | None = Field(None, min_length=1, max_length=1500, pattern=r"\S")
    revision: int | None = None


@app.post("/api/ops/{ident}/{operation}", dependencies=[Depends(ops)])
def operator(ident: str, operation: str, body: OperatorInput | None = None):
    with db() as con:
        c = require(get(con, ident))
        if c["status"] in FINAL or blocked(con, c["contact"]):
            raise HTTPException(409, "Conversation closed")
        if body and body.revision is not None and body.revision != c["revision"]:
            raise HTTPException(409, "Conversation changed. Refresh before replying.")
        c["revision"] += 1
        if operation == "takeover":
            handoff(c, "Operator took over")
            if c.get("pending"):
                c["status"] = "uncertain"
        elif operation == "call":
            if (
                not voice.enabled()
                or c["mode"] not in ("sandbox", "demo")
                or c["status"] != "waiting"
                or c["owner"] != "bot"
                or c.get("call") in ("ringing", "live")
            ):
                raise HTTPException(409, "This customer cannot be called now")
            voice.ring(c, stamp())
            log(c, "Voice call placed by operator")
        elif c["owner"] != "human" or c.get("pending"):
            raise HTTPException(409, "Take over a writable conversation first")
        elif operation == "resume":
            c.update(owner="bot", status="waiting", due=stamp() + 1800)
            log(c, "Assistant resumed")
        elif operation == "messages" and body and body.text:
            if body.text not in operator_templates(
                c
            ).values() and not safe_operator_reply(body.text, c):
                raise HTTPException(422, "Message blocked by policy")
            chat(c, "human", body.text)
        else:
            raise HTTPException(422)
        save(con, c)
    return {"ok": True}


def chat_id(token):
    ident, _, sig = token.partition(".")
    if not secrets.compare_digest(sig.encode(), tag("chat", ident).encode()):
        raise HTTPException(404)
    return ident


@app.get("/api/chat/{ident}")
def customer(ident: str):
    ident = chat_id(ident)
    with db() as con:
        c = require(get(con, ident))
    if c["mode"] == "eval" or stamp() - c["started"] > 7 * 86400:
        raise HTTPException(404)
    return dict(
        brand=c["event"]["brand"],
        awb=c["event"]["awb"],
        messages=c["messages"],
        lang=guided.language(c),
        guide=guided.guide(c, now()),
        call=voice.view(c, now()),
        status=c["status"],
        revision=c["revision"],
    )


class ChatMessage(Message):
    model_config = {"extra": "forbid"}


@app.post("/api/chat/{ident}/messages")
def customer_send(ident: str, body: ChatMessage | guided.Form | guided.Tap):
    customer(ident)
    typed = isinstance(body, ChatMessage)
    return messages(
        turn(
            chat_id(ident),
            body.text if typed else "",
            "chat",
            body.revision,
            None if typed else body,
        )
    )


class Answer(BaseModel):
    answer: bool


@app.post("/api/chat/{ident}/call")
def answer_call(ident: str, body: Answer):
    customer(ident)
    with db() as con:
        c = require(get(con, chat_id(ident)))
        if not voice.view(c, now()) or (body.answer and c["call"] != "ringing"):
            raise HTTPException(409, "The call has ended")
        if body.answer:
            c.update(call="live", due=stamp() + 1800)
            log(c, "Customer answered the call")
        elif c["call"] == "live":
            c["call"] = "ended"
            log(c, "Call ended")
        else:
            c["call"] = "missed"
            handoff(c, "Customer declined the call")
        save(con, c)
    return {"ok": True}


def on_call(ident):
    customer(ident)
    with db() as con:
        c = require(get(con, chat_id(ident)))
    call = voice.view(c, now())
    if not call or call["state"] != "live":
        raise HTTPException(404)
    return c, call


@app.get("/api/chat/{ident}/speech")
def hear(ident: str):
    _, call = on_call(ident)
    return Response(voice.speak(call["say"], call["lang"]), media_type="audio/mpeg")


@app.post("/api/chat/{ident}/speech")
async def spoken(ident: str, revision: int, request: Request):
    _, call = await run_in_threadpool(on_call, ident)
    kind = request.headers.get("content-type", "")
    if not call["listen"] or kind not in ("audio/webm", "audio/mp4", "audio/ogg"):
        raise HTTPException(409, "Not listening")
    audio = bytearray()
    async for part in request.stream():
        audio += part
        if len(audio) > 1_000_000:
            raise HTTPException(413)
    text = await run_in_threadpool(voice.listen, bytes(audio), kind, call["lang"])
    await run_in_threadpool(turn, chat_id(ident), text, "chat", revision)
    return {"heard": text}


@app.get("/", dependencies=[Depends(ops)])
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/chat/{ident}")
def channel(ident: str):
    return FileResponse(ROOT / "static" / "chat.html")
