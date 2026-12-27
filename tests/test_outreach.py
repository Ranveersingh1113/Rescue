from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from types import SimpleNamespace
import httpx
import pytest
import app
import storage
from tests.test_app import Sandbox

SID = "SM" + "b" * 32


def test_pre_upgrade_case(client, whatsapp):
    import json

    i = create()
    with storage.db() as con:
        c = storage.get(con, i)
        c["messages"].append(
            {"role": "customer", "text": "tomorrow", "at": app.stamp()}
        )
        for field in ("notifications", "outreach", "outreach_cost_paise"):
            c.pop(field, None)
        c["due"] = None
        con.execute("DELETE FROM whatsapp_jobs")
        con.execute(
            "UPDATE cases SET due=NULL,summary='{}',body=? WHERE id=?",
            (storage.cipher().encrypt(json.dumps(c).encode()), i),
        )
    storage.setup()
    storage.setup()
    app.tick(app.stamp() + 1801)
    assert len(case(client, i)["messages"]) == 3
    run(1802)
    assert whatsapp == []
    app.tick(app.stamp() + 3602)
    assert case(client, i)["owner"] == "human"


def test_switch_tenant_cancels_send(client, whatsapp, monkeypatch):
    i = create()
    monkeypatch.setenv("TMS_PILOT_KEY", "different")
    run()
    assert not whatsapp
    assert case(client, i)["outreach"] == "unconfigured"


@pytest.fixture
def whatsapp(client, monkeypatch):
    monkeypatch.setenv("TMS_PILOT_KEY", "key")
    for name, value in dict(
        ENABLE_OUTREACH="true",
        WHATSAPP_OPENING_SID="HX" + "1" * 32,
        WHATSAPP_REMINDER_SID="HX" + "2" * 32,
        WHATSAPP_ALLOWED_TO="+919998887766",
        TWILIO_FROM="+15005550006",
        TWILIO_ACCOUNT_SID="AC" + "a" * 32,
        TWILIO_AUTH_TOKEN="fake-test",
        CHAT_ORIGIN="https://chat.example.com",
    ).items():
        monkeypatch.setenv(name, value)
    calls = []

    def request(method, url, **kw):
        calls.append((method, url, kw))
        return httpx.Response(
            201 if method == "POST" else 200,
            json={
                "sid": SID,
                "status": "queued" if method == "POST" else "delivered",
                "price": "-1.25",
                "price_unit": "INR",
            },
        )

    monkeypatch.setattr(httpx, "request", request)
    return calls


def create(awb="TEST", mode="pilot", **extra):
    return app.create("key", dict(Sandbox("key").lookup(awb), **extra), mode)["id"]


def case(client, i):
    return client.get("/api/ops/" + i).json()


def run(seconds=0):
    app.outreach.drain(app.stamp() + seconds)


@pytest.mark.parametrize(
    "pref,code", [("Hindi", "HI"), ("ta", "TA"), ("Hinglish", "HINGLISH")]
)
def test_localized_notifications(client, whatsapp, monkeypatch, pref, code):
    monkeypatch.setenv(f"WHATSAPP_OPENING_SID_{code}", "HX" + "3" * 32)
    monkeypatch.setenv(f"WHATSAPP_REMINDER_SID_{code}", "HX" + "4" * 32)
    create(customer=dict(phone="9998887766", preferred_language=pref))
    run()
    run(30)
    app.tick(app.stamp() + 1800)
    run(1801)
    assert [kw["data"]["ContentSid"] for m, _, kw in whatsapp if m == "POST"] == [
        "HX" + "3" * 32,
        "HX" + "4" * 32,
    ]


def test_reminder_uses_chat_language(client, whatsapp, monkeypatch):
    monkeypatch.setenv("WHATSAPP_REMINDER_SID_TA", "HX" + "5" * 32)
    i = create()
    app.turn(i, "Tamil", "chat", 0)
    app.tick(app.stamp() + 1800)
    run(1801)
    assert whatsapp[0][2]["data"]["ContentSid"] == "HX" + "5" * 32


def test_missing_localized_template(client, whatsapp, monkeypatch):
    monkeypatch.delenv("WHATSAPP_OPENING_SID_HI", raising=False)
    i = create(customer=dict(phone="9998887766", preferred_language="hi"))
    run()
    assert not whatsapp and case(client, i)["outreach"] == "unconfigured"


@pytest.mark.parametrize("receipt_delay,late", [(2, False), (3, True)])
def test_attempt_to_receipt_sla(client, whatsapp, monkeypatch, receipt_delay, late):
    # Poll a duplicate event 28 minutes after failure, then simulate worker and network delays.
    attempted = app.now() - timedelta(minutes=28)
    event = dict(Sandbox("key").lookup("SLA"), attempted_at=attempted.isoformat())
    monkeypatch.setattr(Sandbox, "pages", lambda self: [[event, event]], raising=False)
    stop = Event()
    monkeypatch.setattr(stop, "wait", lambda _: stop.set())
    app.poll(stop)
    rows = client.get("/api/ops").json()["cases"]
    assert len(rows) == 1
    i = rows[0]["id"]
    clock = attempted.timestamp() + 1768
    monkeypatch.setattr(app.outreach, "time", SimpleNamespace(time=lambda: clock))
    request = httpx.request

    def delayed(method, url, **kwargs):
        nonlocal clock
        if method == "GET":
            clock += receipt_delay
        return request(method, url, **kwargs)

    monkeypatch.setattr(httpx, "request", delayed)
    app.outreach.drain()
    assert whatsapp[0][2]["data"]["ValidityPeriod"] == 32
    assert not case(client, i)["contacted"]
    clock += 30
    app.outreach.drain()
    assert [m for m, *_ in whatsapp] == ["POST", "GET"]
    row = case(client, i)
    assert row["contacted"] and row["outreach_late"] is late


def test_no_provider_not_contacted(client):
    i = create()
    assert not case(client, i)["contacted"]
    assert case(client, i)["outreach"] == "unconfigured"


def test_whatsapp_stop_during_inflight_write(client, whatsapp, monkeypatch):
    monkeypatch.setenv("TMS_PILOT_KEY", "key")
    original = Sandbox.write

    def interrupt(self, awb, action, payload, idem):
        if action == "reattempt":
            app.whatsapp_stop("+919998887766")
        return original(self, awb, action, payload, idem)

    monkeypatch.setattr(Sandbox, "write", interrupt)
    i = create()
    app.turn(i, "tomorrow morning", "chat", 0)
    app.turn(i, "yes", "chat", 1)
    assert case(client, i)["status"] == "opt_out"
    assert "Previous command" in str(case(client, i)["timeline"])
    assert any("superseded" in t["text"] for t in case(client, i)["timeline"])


def test_late_unconfigured(client, monkeypatch):
    i = create()
    later = app.now() + timedelta(seconds=1820)
    monkeypatch.setattr(app, "now", lambda: later)
    assert case(client, i)["outreach_late"]
    assert client.get("/api/ops").json()["cases"][0]["outreach_late"]


def test_outreach_crash_after_claim(client, whatsapp, monkeypatch):
    i = create()

    def crash(*args, **kwargs):
        whatsapp.append("POST")
        raise SystemExit()

    monkeypatch.setattr(httpx, "request", crash)
    with pytest.raises(SystemExit):
        run()
    storage.setup()
    run(180)
    assert case(client, i)["outreach"] == "uncertain"
    assert whatsapp == ["POST"]


def test_delivered_and_cost(client, whatsapp):
    i = create()
    assert i == create()
    storage.setup()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(run, [1, 1, 1]))
    assert [m for m, *_ in whatsapp] == ["POST"]
    data = whatsapp[0][2]["data"]
    assert data["To"] == "whatsapp:+919998887766"
    assert data["From"] == "whatsapp:+15005550006" and "Body" not in data
    assert data["ContentSid"] == "HX" + "1" * 32
    assert 0 < int(data["ValidityPeriod"]) <= 1800
    assert (
        "https://chat.example.com/chat/" + case(client, i)["customer_id"]
        in data["ContentVariables"]
    )
    assert "TEST" not in data["ContentVariables"]
    assert (
        case(client, i)["outreach"] == "accepted" and not case(client, i)["contacted"]
    )
    run(65)
    c = case(client, i)
    assert c["outreach"] == "delivered" and c["contacted"]
    assert c["outreach_cost_paise"] == 125
    assert c["outreach_late"] is False
    assert client.get("/api/ops").json()["metrics"]["recorded_cost_paise"] == 125
    app.tick(app.stamp() + 1800)
    run(1801)
    assert [m for m, *_ in whatsapp] == ["POST", "GET", "POST"]
    run(1900)
    assert case(client, i)["outreach_cost_paise"] == 250
    app.tick(app.stamp() + 3600)
    run(3601)
    assert len(whatsapp) == 4


def test_exclusions(client, whatsapp, monkeypatch):
    create("AA", "demo")
    create("BB", "eval")
    i = create("OLD", attempted_at="2026-12-01T00:00:00Z")
    assert case(client, i)["outreach"] == "expired"
    create("NO", customer={"phone": "9990001122"})
    j = create("TAKE")
    client.post("/api/ops/" + j + "/takeover")
    k = create("REPLY")
    app.turn(k, "tomorrow evening", "chat", 0)
    run()
    assert not whatsapp
    n = create()
    app.turn(n, "STOP", "chat", 0)
    app.tick(app.stamp() + 1801)
    run(1802)
    assert not whatsapp


def test_ambiguous_timeout_never_redials(client, whatsapp, monkeypatch):
    i = create()

    def timeout(*args, **kwargs):
        whatsapp.append("POST")
        raise httpx.ReadTimeout("with sensitive credentials")

    monkeypatch.setattr(httpx, "request", timeout)
    run()
    storage.setup()
    run(1700)
    assert len(whatsapp) == 1
    assert case(client, i)["outreach"] == "uncertain"
    assert "credentials" not in str(case(client, i)["timeline"])


def test_429_honoured_and_stop_blocks_retry(client, whatsapp, monkeypatch):
    i = create()

    def limit(*args, **kwargs):
        whatsapp.append("POST")
        return httpx.Response(429, headers={"Retry-After": "80"})

    monkeypatch.setattr(httpx, "request", limit)
    run()
    run(79)
    assert len(whatsapp) == 1 and case(client, i)["outreach"] == "retry"
    app.turn(i, "STOP", "chat", 0)
    run(90)
    assert len(whatsapp) == 1


def test_deadline_after_queue(client, whatsapp):
    i = create()
    run(1801)
    assert case(client, i)["outreach"] == "expired" and case(client, i)["outreach_late"]
    assert not whatsapp


def test_authenticated_whatsapp_stop(client, whatsapp, monkeypatch):
    from twilio.request_validator import RequestValidator

    monkeypatch.setenv("TMS_PILOT_KEY", "key")
    i = create()
    run()
    path = "/api/whatsapp/inbound"
    body = {
        "From": "whatsapp:+919998887766",
        "To": "whatsapp:+15005550006",
        "Body": "Dont message me again",
        "AccountSid": "AC" + "a" * 32,
    }
    assert client.post(path, data=body).status_code == 403
    signature = RequestValidator("fake-test").compute_signature(
        "https://chat.example.com" + path, body
    )
    for _ in range(2):
        assert (
            client.post(
                path, data=body, headers={"X-Twilio-Signature": signature}
            ).status_code
            == 200
        )
    assert case(client, i)["status"] == "opt_out"
    assert [x[2] for x in Sandbox.calls] == ["opt_out"]
    assert case(client, create("NEXT"))["status"] == "opt_out"
    app.tick(app.stamp() + 1900)
    run(1901)
    assert len([m for m, *_ in whatsapp if m == "POST"]) == 1
