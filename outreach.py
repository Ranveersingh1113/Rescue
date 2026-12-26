"""Opt-in pilot WhatsApp invitations. One durable claim for each notification.
A lost API response is ambiguous. Never resend it without operator review.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import logging
import os
import re
import time
from urllib.parse import parse_qsl
from fastapi import HTTPException
import dialogue

import httpx

from storage import blocked, db, get, save, tag

import json


def enabled():
    return os.getenv("ENABLE_OUTREACH", "").lower() in ("true", "1")


def validate_stop(raw, signature):
    from twilio.request_validator import RequestValidator

    token = os.getenv("TWILIO_AUTH_TOKEN")
    origin = os.getenv("CHAT_ORIGIN", "").rstrip("/")
    if not (
        token
        and origin
        and os.getenv("TMS_PILOT_KEY")
        and os.getenv("TWILIO_FROM")
        and os.getenv("TWILIO_ACCOUNT_SID")
    ):
        raise HTTPException(404)
    if not signature or len(raw) > 16384:
        raise HTTPException(403)
    try:
        fields = parse_qsl(raw.decode(), keep_blank_values=True, max_num_fields=100)
    except ValueError:
        raise HTTPException(400)
    data = dict(fields)
    if (
        len(fields) != len(data)
        or data.get("AccountSid") != os.environ["TWILIO_ACCOUNT_SID"]
        or data.get("To") != "whatsapp:" + os.environ["TWILIO_FROM"]
        or not RequestValidator(token).validate(
            origin + "/api/whatsapp/inbound", data, signature
        )
    ):
        raise HTTPException(403)
    if not data.get("From", "").startswith("whatsapp:"):
        return None
    phone = data["From"].removeprefix("whatsapp:")
    if re.fullmatch(r"\+91[6-9][0-9]{9}", phone) and (
        data.get("OptOutType") == "STOP" or dialogue.is_stop(data.get("Body", ""))
    ):
        return phone


def recipient(phone):
    number = re.sub(r"[ ()-]", "", str(phone or ""))
    if re.fullmatch(r"[6-9][0-9]{9}", number):
        number = "+91" + number
    elif re.fullmatch(r"91[6-9][0-9]{9}", number):
        number = "+" + number
    if re.fullmatch(r"\+91[6-9][0-9]{9}", number) and number in {
        v.strip() for v in os.getenv("WHATSAPP_ALLOWED_TO", "").split(",")
    }:
        return number


def config(c, job):
    if not enabled() or c["mode"] != "pilot" or c["key"] != os.getenv("TMS_PILOT_KEY"):
        return
    to = recipient(c["event"]["customer"].get("phone"))
    origin = os.getenv("CHAT_ORIGIN", "").rstrip("/")
    sender = os.getenv("TWILIO_FROM", "")
    account = os.getenv("TWILIO_ACCOUNT_SID", "")
    token = os.getenv("TWILIO_AUTH_TOKEN", "")
    lang = c["state"].get("lang") or dialogue.preference(c["event"]) or "en"
    suffix = "" if lang == "en" else "_" + lang.upper()
    content_sid = os.getenv(f"WHATSAPP_{job['kind'].upper()}_SID{suffix}", "")
    if (
        to
        and re.fullmatch(r"https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?", origin)
        and re.fullmatch(r"\+[1-9][0-9]{7,14}", sender)
        and re.fullmatch(r"AC[0-9a-fA-F]{32}", account)
        and token
        and ("sid" in job or re.fullmatch("HX[0-9a-fA-F]{32}", content_sid))
    ):
        return to, origin, sender, account, token, content_sid


def record(c, job, state, at, due=None):
    job.update(status=state, due=due)
    c["timeline"].append(dict(at=at, text=f"WhatsApp {job['kind']} · {state}"))
    opening = c["notifications"]["opening"]
    c["outreach"] = opening["status"]
    if opening["status"] == "delivered":
        c["outreach_late"] = opening["delivered_at"] > opening["deadline"]
    elif at >= opening["deadline"]:
        c["outreach_late"] = True
    jobs = [j for j in c["notifications"].values() if j["status"] != "cancelled"]
    c["outreach_cost_paise"] = (
        sum(j["price"] for j in jobs)
        if jobs and all("price" in j for j in jobs)
        else None
    )


def enqueue(c, kind, at):
    if c["mode"] != "pilot":
        return
    jobs = c.setdefault("notifications", {})
    if kind == "reminder" and "opening" not in jobs:
        return
    if kind in jobs:
        return
    if kind == "reminder" and not (
        c.get("whatsapp_delivered")
        or any(m["role"] == "customer" for m in c["messages"])
    ):
        return
    deadline = (
        at + 1800 if kind == "reminder" else min(at, c["timeline"][0]["at"]) + 1800
    )
    job = jobs[kind] = dict(
        kind=kind,
        channel="whatsapp",
        revision=c["revision"],
        tries=0,
        deadline=deadline,
    )
    if deadline - at < 2:
        record(c, job, "expired", at)
    elif not config(c, job):
        record(c, job, "unconfigured", at)
    else:
        record(c, job, "queued", at, at)


def cancel(c, at):
    for job in c.get("notifications", {}).values():
        if job["status"] in ("queued", "retry"):
            record(c, job, "cancelled", at)


def _request(c, job, settings, at):
    to, origin, sender, account, token, content_sid = settings
    base = f"https://api.twilio.com/2010-04-01/Accounts/{account}/Messages"
    auth = (account, token)
    if "sid" in job:
        return httpx.request(
            "GET", base + "/" + job["sid"] + ".json", auth=auth, timeout=5
        )
    ident = c["id"]
    link = f"{origin}/chat/{ident}." + tag("chat", ident)
    return httpx.request(
        "POST",
        base + ".json",
        auth=auth,
        timeout=5,
        data={
            "From": "whatsapp:" + sender,
            "To": "whatsapp:" + to,
            "ContentSid": content_sid,
            "ContentVariables": json.dumps({"1": link}),
            "ValidityPeriod": int(job["deadline"] - at),
        },
    )


def _receipt(c, job, response, at):
    checking = "sid" in job
    if response is not None and response.status_code == 429 and not checking:
        raw = response.headers.get("Retry-After", "")
        delay = max(1, int(raw)) if re.fullmatch("[0-9]{1,7}", raw) else 60
        if job["tries"] < 4 and at + delay < job["deadline"]:
            return record(c, job, "retry", at, at + delay)
        return record(c, job, "failed", at)
    if (
        response is not None
        and 400 <= response.status_code < 500
        and not checking
        and response.status_code != 408
    ):
        return record(c, job, "failed", at)
    try:
        data = response.json() if response is not None and response.is_success else {}
    except ValueError:
        data = {}
    sid = data.get("sid") if isinstance(data, dict) else None
    if (
        not isinstance(sid, str)
        or not re.fullmatch(r"(?:SM|MM)[a-fA-F0-9]{32}", sid)
        or sid != job.get("sid", sid)
    ):
        if checking and at < job["deadline"] + 3600:
            return record(c, job, "accepted", at, at + 120)
        return record(c, job, "uncertain", at)
    job["sid"] = sid
    if data.get("price_unit") == "INR":
        try:
            price = abs(Decimal(str(data["price"])))
            if price.is_finite() and price <= 100000:
                job["price"] = int((price * 100).quantize(1, rounding=ROUND_HALF_UP))
        except (InvalidOperation, KeyError):
            pass
    status = data.get("status")
    if status in ("delivered", "read"):
        c["whatsapp_delivered"] = True
        job["delivered_at"] = at
        return record(c, job, "delivered", at)
    if status in ("undelivered", "failed", "canceled"):
        return record(c, job, "failed", at)
    if at > job["deadline"] + 3600:
        return record(c, job, "uncertain", at)
    return record(c, job, "accepted", at, at + (30 if not checking else 120))


def process(ident, kind, at=None):
    live = at is None
    with db() as con:
        if live:
            at = time.time()
        c = get(con, ident)
        job = c["notifications"][kind]
        if job["due"] is None or job["due"] > at:
            return
        settings = config(c, job)
        if job["status"] == "sending":
            # A previous worker vanished after claiming this POST.
            record(c, job, "uncertain", at)
        elif not settings or job.get("channel") != "whatsapp":
            record(c, job, "unconfigured", at)
        elif "sid" in job:
            job["due"] = at + 60
        elif (
            c["status"] != "waiting"
            or c["owner"] != "bot"
            or job["revision"] != c["revision"]
            or blocked(con, c["contact"])
        ):
            record(c, job, "cancelled", at)
        elif job["deadline"] - at < 2:
            record(c, job, "expired", at)
        else:
            job["tries"] += 1
            record(c, job, "sending", at, at + 60)
        save(con, c)
        if job["due"] is None:
            return
    try:
        response = _request(c, job, settings, at)
    except httpx.HTTPError:
        response = None
    observed = time.time() if live else at
    with db() as con:
        c = get(con, ident)
        job = c["notifications"][kind]
        _receipt(c, job, response, observed)
        save(con, c)


def drain(at=None):
    with db() as con:
        jobs = con.execute(
            "SELECT id,kind FROM whatsapp_jobs WHERE due<=? ORDER BY due LIMIT 50",
            (time.time() if at is None else at,),
        ).fetchall()
    for ident, kind in jobs:
        process(ident, kind, at)


def worker(stop):
    while not stop.wait(1):
        try:
            drain()
        except Exception as exc:
            logging.warning("Outreach worker error (%s)", type(exc).__name__)
