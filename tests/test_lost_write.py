"""External mutation succeeds, response lost, local worker resumes with persisted command."""

from unittest.mock import patch
import httpx
import pytest
from cryptography.fernet import Fernet
import app
from storage import db, get, save, setup


@pytest.mark.parametrize(
    "action,payload,change,event",
    [
        (
            "reattempt",
            {"slot": "evening", "date": "2026-12-15"},
            {
                "next_attempt": {"slot": "evening", "date": "2026-12-15"},
                "status": "REATTEMPT_SCHEDULED",
            },
            "REATTEMPT_SCHEDULED",
        ),
        (
            "address_update",
            {
                "line1": "House 1",
                "landmark": "Tree",
                "city": "Pune",
                "pincode": "411001",
            },
            {
                "address": {
                    "line1": "House 1",
                    "landmark": "Tree",
                    "city": "Pune",
                    "pincode": "411001",
                }
            },
            "ADDRESS_UPDATED",
        ),
        (
            "prepaid",
            {"mode": "prepaid"},
            {"payment_mode": "PREPAID_PENDING"},
            "PAYMENT_LINK_SENT",
        ),
        ("opt_out", {}, {"opted_out": True}, "CUSTOMER_OPTED_OUT"),
        ("rto", {"reason": "Refused"}, {"status": "RTO_CONFIRMED"}, "RTO_CONFIRMED"),
    ],
)
def test_resume_after_crash(tmp_path, monkeypatch, action, payload, change, event):
    from datetime import datetime

    monkeypatch.setattr(app, "now", lambda: datetime(2026, 12, 14, 9, tzinfo=app.IST))
    monkeypatch.setenv("RESCUE_DB", str(tmp_path / "recovery.db"))
    monkeypatch.setenv("RESCUE_SECRET", Fernet.generate_key().decode())
    setup()
    case = app.create(
        "fake",
        dict(
            awb="A1",
            ndr_id="N1",
            brand="Example",
            customer={},
            reason_code="CUSTOMER_NOT_REACHABLE",
        ),
        "eval",
    )
    with db() as con:
        app.queue(case, action, payload, "Done")
        save(con, case)

    def upstream(method, url, **kwargs):
        if method == "POST":
            assert kwargs["headers"]["Idempotency-Key"] == case["pending"]["token"]
            raise SystemExit("crash after upstream accepted request")
        return httpx.Response(
            200, json=dict(awb="A1", timeline=[dict(event=event)], **change)
        )

    with patch("tms.httpx.request", side_effect=upstream) as carrier:
        with pytest.raises(SystemExit):
            app.dispatch(case["id"])
        setup()
        app.tick(app.stamp() + 61)
        app.tick(app.stamp() + 122)
        assert [call.args[0] for call in carrier.call_args_list] == ["POST", "GET"]
    with db() as con:
        c = get(con, case["id"])
        assert c["status"] == action and "pending" not in c
        assert len(c["messages"]) == (1 if action == "opt_out" else 2)
