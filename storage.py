"""Single-process pilot. Transactions are short and never span network I/O."""

from contextlib import contextmanager
from hashlib import sha256
import hmac
import json
import os
import sqlite3
from cryptography.fernet import Fernet


def cipher():
    return Fernet(os.environ["RESCUE_SECRET"].encode())


def tag(*parts):
    return hmac.digest(
        os.environ["RESCUE_SECRET"].encode(), json.dumps(parts).encode(), sha256
    ).hex()


@contextmanager
def db():
    con = sqlite3.connect(os.getenv("RESCUE_DB", "rescue.db"), timeout=15)
    con.row_factory = sqlite3.Row
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            yield con
    finally:
        con.close()


def setup():
    import impact

    cipher()
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS cases(
            id TEXT PRIMARY KEY, incident TEXT UNIQUE, contact TEXT,
            status TEXT, updated REAL, due REAL, summary TEXT, body BLOB);
        CREATE INDEX IF NOT EXISTS contacts ON cases(contact);
        CREATE INDEX IF NOT EXISTS jobs ON cases(due);
        CREATE TABLE IF NOT EXISTS suppressed(contact TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS whatsapp_jobs(id TEXT,kind TEXT,due REAL,PRIMARY KEY(id,kind));
        CREATE INDEX IF NOT EXISTS whatsapp_due ON whatsapp_jobs(due);
        """)
        impact.setup(con)
        row = con.execute("SELECT body FROM cases LIMIT 1").fetchone()
        if row:
            cipher().decrypt(row[0])
        # Repair missing silence deadlines on upgrade without initiating historical WhatsApp.
        for row in con.execute(
            "SELECT id FROM cases WHERE json_type(summary,'$.outreach') IS NULL "
            "OR json_type(summary,'$.estimate_paise') IS NULL"
        ).fetchall():
            c = get(con, row[0])
            if c["mode"] == "pilot" and not c.get("outreach"):
                c["outreach"] = "unconfigured"
            if (
                c["status"] == "waiting"
                and c["owner"] == "bot"
                and c["due"] is None
                and not c.get("pending")
            ):
                c["due"] = c["updated"] + 1800
            save(con, c)


def get(con, ident):
    row = con.execute("SELECT body FROM cases WHERE id=?", (ident,)).fetchone()
    return json.loads(cipher().decrypt(row[0])) if row else None


# Assumed prices in paise, for sandbox estimates only. See docs/impact.md.
INVITE, MODEL_READ, CALL = 58, 10, 50


def estimate(c):
    done = [t["text"] for t in c["timeline"]]
    invites = any(m["role"] == "bot" for m in c["messages"]) + bool(c.get("reminded"))
    return (
        INVITE * invites
        + MODEL_READ * done.count("Read by model")
        + CALL * done.count("Customer answered the call")
    )


def summary(c):
    s = {k: c[k] for k in ["id", "status", "owner", "started", "updated", "demo"]}
    e = c["event"]
    return dict(
        s,
        awb=e["awb"],
        channel=c["mode"],
        failed_at=c["timeline"][0]["at"],
        outcome=c.get("outcome"),
        brand=e["brand"],
        reason=e["reason_code"],
        lang=c["state"].get("lang")
        or e["customer"].get("preferred_language")
        or "auto",
        contacted=(
            c.get("whatsapp_delivered", False)
            or any(m["role"] == "customer" for m in c["messages"])
        )
        if c["mode"] == "pilot"
        else any(m["role"] != "customer" for m in c["messages"]),
        outreach_cost_paise=c.get("outreach_cost_paise"),
        outreach=c.get("outreach"),
        outreach_late=c.get("outreach_late", False),
        resolved_at=c.get("resolved_at"),
        estimate_paise=estimate(c),
    )


def save(con, c):
    for kind, job in c.get("notifications", {}).items():
        if job["due"] is None:
            con.execute(
                "DELETE FROM whatsapp_jobs WHERE id=? AND kind=?", (c["id"], kind)
            )
        else:
            con.execute(
                "INSERT OR REPLACE INTO whatsapp_jobs VALUES(?,?,?)",
                (c["id"], kind, job["due"]),
            )
    c["updated"] = c["timeline"][-1]["at"]
    con.execute(
        """INSERT INTO cases VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET status=excluded.status,updated=excluded.updated,
        due=excluded.due,summary=excluded.summary,body=excluded.body""",
        (
            c["id"],
            c["incident"],
            c["contact"],
            c["status"],
            c["updated"],
            c["due"],
            json.dumps(summary(c)),
            cipher().encrypt(json.dumps(c).encode()),
        ),
    )


def blocked(con, contact):
    return (
        con.execute("SELECT 1 FROM suppressed WHERE contact=?", (contact,)).fetchone()
        is not None
    )
