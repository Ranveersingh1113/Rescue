"""Downstream evidence for pilot cases. Never infer delivery from a TMS write."""

from decimal import Decimal, ROUND_HALF_UP
import os
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field

from storage import db, get, tag
import json

RECOVERIES = {"reattempt", "address_update", "prepaid"}


def setup(con):
    con.execute(
        "CREATE TABLE IF NOT EXISTS cohort_shipments(awb_tag TEXT PRIMARY KEY,status TEXT NOT NULL)"
    )
    con.execute("""CREATE TABLE IF NOT EXISTS impact_events(
        event_key TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id),
        kind TEXT NOT NULL, amount_paise INTEGER,
        received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    con.execute(
        "CREATE INDEX IF NOT EXISTS impact_cases ON impact_events(case_id, kind)"
    )


def authenticate(auth=Depends(HTTPBearer(auto_error=False))):
    token = os.getenv("IMPACT_TOKEN")
    if not token:
        raise HTTPException(404)
    if not auth or not secrets.compare_digest(
        auth.credentials.encode(), token.encode()
    ):
        raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})


router = APIRouter(dependencies=[Depends(authenticate)])


class Shipment(BaseModel, extra="forbid"):
    awb: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    status: Literal["delivered", "rto", "pending"]


class Cohort(BaseModel, extra="forbid"):
    shipments: list[Shipment] = Field(min_length=1, max_length=50000)


@router.put("/api/impact/cohort")
def replace_cohort(body: Cohort):
    snapshot = {tag("shipment", s.awb): s.status for s in body.shipments}
    if len(snapshot) != len(body.shipments):
        raise HTTPException(422, "Duplicate shipment")
    with db() as con:
        pilot = {
            tag("shipment", r["awb"])
            for (raw,) in con.execute("SELECT summary FROM cases")
            if (r := json.loads(raw))["channel"] == "pilot"
        }
        if not pilot or not pilot.issubset(snapshot):
            raise HTTPException(409, "Snapshot must include every pilot AWB")
        con.execute("DELETE FROM cohort_shipments")
        con.executemany("INSERT INTO cohort_shipments VALUES (?,?)", snapshot.items())
    return {"shipments": len(snapshot)}


class Event(BaseModel, extra="forbid"):
    event_id: str = Field(pattern=r"^[A-Za-z0-9._:/-]{1,160}$")
    awb: str = Field(min_length=1, max_length=128)


class Scan(Event):
    kind: Literal["delivered", "rto"]


class Charge(Event):
    kind: Literal["cost", "outreach_cost"]
    amount_paise: int = Field(strict=True, ge=0, le=10**12)


@router.post("/api/impact/{ident}")
def record(ident: str, body: Scan | Charge):
    key = tag("impact", body.event_id)
    amount = body.amount_paise if isinstance(body, Charge) else None
    with db() as con:
        case = get(con, ident)
        if not case or case["mode"] != "pilot" or case["event"]["awb"] != body.awb:
            raise HTTPException(404)
        prior = con.execute(
            "SELECT case_id, kind, amount_paise FROM impact_events WHERE event_key=?",
            (key,),
        ).fetchone()
        if prior:
            if tuple(prior) != (ident, body.kind, amount):
                raise HTTPException(409, "Event ID already used")
            return {"recorded": False}
        # db() holds a write lock through the check and insert, including on retries.
        if isinstance(body, Scan):
            if case.get("outcome") not in RECOVERIES:
                raise HTTPException(409, "No confirmed recovery action")
            if con.execute(
                "SELECT 1 FROM impact_events WHERE case_id=? AND kind IN ('delivered','rto')",
                (ident,),
            ).fetchone():
                raise HTTPException(409, "Final outcome already recorded")
        elif body.kind == "outreach_cost" and (
            case.get("outreach_cost_paise") is not None
            or con.execute(
                "SELECT 1 FROM impact_events WHERE case_id=? AND kind='outreach_cost'",
                (ident,),
            ).fetchone()
        ):
            raise HTTPException(409, "Outreach already priced")
        con.execute(
            "INSERT INTO impact_events(event_key,case_id,kind,amount_paise) VALUES(?,?,?,?)",
            (key, ident, body.kind, amount),
        )
    return {"recorded": True}


def metrics(rows):
    pilot = [row for row in rows if row["channel"] == "pilot"]
    events = {}
    snapshot = {}
    if pilot:
        with db() as con:
            snapshot = dict(con.execute("SELECT awb_tag,status FROM cohort_shipments"))
            events = {
                ident: (outcome, outreach, extra)
                for ident, outcome, outreach, extra in con.execute("""
                    SELECT case_id,
                        MAX(CASE WHEN kind IN ('delivered','rto') THEN kind END),
                        MAX(CASE WHEN kind='outreach_cost' THEN amount_paise END),
                        SUM(CASE WHEN kind='cost' THEN amount_paise ELSE 0 END)
                    FROM impact_events GROUP BY case_id""")
            }

    actions = delivered = returned = total = unpriced = 0
    attempts = successful = completed = 0
    shipment_ids = set()
    rto_ids = set()
    for row in pilot:
        outcome, fallback, extra = events.get(row["id"], (None, None, 0))
        action = row.get("outcome") or row["status"]
        shipment_ids.add(row["awb"])
        if action == "rto" or outcome == "rto":
            rto_ids.add(row["awb"])
        if action == "reattempt":
            attempts += 1
            completed += outcome in ("delivered", "rto")
            successful += outcome == "delivered"
        if (row.get("outcome") or row["status"]) in RECOVERIES:
            actions += 1
            delivered += outcome == "delivered"
            returned += outcome == "rto"
        outreach = row.get("outreach_cost_paise")
        if outreach is None:
            outreach = fallback
        unpriced += outreach is None
        total += extra + (outreach or 0)

    def cost_per(count):
        if unpriced or not count:
            return None
        return float((Decimal(total) / count).quantize(Decimal(1), ROUND_HALF_UP) / 100)

    pending = actions - delivered - returned
    covered = bool(snapshot) and all(
        tag("shipment", awb) in snapshot for awb in shipment_ids
    )
    cohort_returns = sum(v == "rto" for v in snapshot.values())
    cohort_open = sum(v == "pending" for v in snapshot.values())
    return dict(
        ndr_rto_count=len(rto_ids) if pilot else None,
        ndr_shipments=len(shipment_ids),
        ndr_rto_pct=round(100 * len(rto_ids) / len(shipment_ids), 2) if pilot else None,
        cohort_shipments=len(snapshot) if covered else None,
        cohort_rto_count=cohort_returns if covered else None,
        cohort_pending=cohort_open if covered else None,
        cohort_rto_pct=round(100 * cohort_returns / len(snapshot), 2)
        if covered and not cohort_open
        else None,
        reattempt_completed=completed,
        reattempt_succeeded=successful,
        reattempt_pending=attempts - completed,
        reattempt_success_pct=round(100 * successful / completed, 2)
        if completed
        else None,
        delivered_rescues=delivered if pilot else None,
        verified_rto=returned if pilot else None,
        delivery_pending=pending if pilot else None,
        recorded_cost_paise=total if pilot else None,
        cost_pending=unpriced if pilot else None,
        cost_per_action=cost_per(actions),
        cost_per_rescue=cost_per(delivered) if not pending else None,
        rescued_pct=round(100 * delivered / len(pilot), 1)
        if actions and not pending
        else None,
    )
