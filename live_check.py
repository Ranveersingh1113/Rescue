"""Opt-in contract smoke test. Uses synthetic data in a fresh sandbox tenant."""

import os
import tempfile
from datetime import timedelta
from pathlib import Path

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

import app
from tms import BASE, TMS, OPERATIONS


def check():
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(
            RESCUE_DB=str(Path(folder) / "check.db"),
            RESCUE_SECRET=Fernet.generate_key().decode(),
            ENABLE_EVAL_ROUTES="true",
            ENABLE_POLLING="false",
            ENABLE_OUTREACH="false",
        )
        key = (
            httpx.post(
                BASE + "/sandbox/tenants",
                json={"name": "Rescue integration"},
                timeout=15,
            )
            .raise_for_status()
            .json()["api_key"]
        )
        api = TMS(key)
        offset = 2 if app.now().weekday() == 5 else 1
        day = "tomorrow" if offset == 1 else "day after tomorrow"
        flows = [
            ("CUSTOMER_NOT_REACHABLE", [day + " evening", "yes"], "reattempt"),
            ("COD_NOT_READY", ["Please switch to prepaid", "yes"], "prepaid"),
            ("CUSTOMER_REFUSED", ["I never ordered this. Cancel it.", "yes"], "rto"),
            (
                "ADDRESS_ISSUE",
                [
                    "Flat 201, Garden Towers, Maple Road, pincode 400013",
                    "opposite Central Park",
                    "Flat 202, not 201",
                    "Yes, that address is correct. Please deliver there.",
                ],
                "address_update",
            ),
            ("FUTURE_DELIVERY_REQUESTED", ["STOP"], "opt_out"),
        ]
        with TestClient(app.app) as client:
            for reason, turns, action in flows:
                event = (
                    httpx.post(
                        BASE + "/sandbox/ndr",
                        headers={"Authorization": "Bearer " + key},
                        json=dict(
                            reason_code=reason, language="en", customer_name="Test"
                        ),
                        timeout=15,
                    )
                    .raise_for_status()
                    .json()
                )
                start = (
                    client.post(
                        "/api/eval/conversations",
                        json={"awb": event["awb"], "tms_api_key": key},
                    )
                    .raise_for_status()
                    .json()
                )
                assert start["messages"][0]["text"]
                endpoint = (
                    "/api/eval/conversations/" + start["conversation_id"] + "/messages"
                )
                for text in turns:
                    result = (
                        client.post(endpoint, json={"text": text})
                        .raise_for_status()
                        .json()
                    )
                    assert result["messages"]
                client.post(endpoint, json={"text": "yes"}).raise_for_status()
                state = api.shipment(event["awb"])
                events = [r["event"] for r in state["timeline"]]
                assert events.count(OPERATIONS[action][1]) == 1, (action, events)
                if action == "reattempt":
                    assert state["next_attempt"] == {
                        "date": (app.now().date() + timedelta(days=offset)).isoformat(),
                        "slot": "evening",
                    }
                if action == "address_update":
                    assert (
                        state["address"]["line1"]
                        == "Flat 202, Garden Towers, Maple Road"
                        and state["address"]["pincode"] == "400013"
                        and state["address"]["landmark"] == "Central Park"
                    )
                print(action, "verified once", flush=True)


if __name__ == "__main__":
    check()
