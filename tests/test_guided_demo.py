"""Sandbox pickup, the voice call and the cost estimate."""

from datetime import datetime
import threading

import pytest

import app
import sandbox
from storage import db, get, save
from tests.test_app import Sandbox
import voice


def event(awb, reason="CUSTOMER_NOT_REACHABLE"):
    return {
        **Sandbox("key").lookup("A"),
        "awb": awb,
        "ndr_id": awb,
        "reason_code": reason,
    }


@pytest.fixture
def calls(client, monkeypatch):
    monkeypatch.setenv("ENABLE_VOICE", "true")
    return client


def start(reason="CUSTOMER_NOT_REACHABLE", awb="DLVS1", key="key"):
    c = app.create(key, event(awb, reason), "sandbox")
    return c, "/api/chat/" + c["id"] + "." + app.tag("chat", c["id"])


def load(c):
    with db() as con:
        return get(con, c["id"])


def said(c):
    return [t["text"] for t in load(c)["timeline"]]


def test_pickup_skips_backlog_and_stops_watching(client, monkeypatch):
    starts = []

    class Carrier:
        def __init__(self, key):
            pass

        def pages(self, page=1):
            starts.append(page)
            yield [event("DLV1487100000"), event("DLVS77")]

    stop = threading.Event()

    def create(*args):
        stop.set()
        return app.create(*args)

    monkeypatch.setattr(sandbox, "TMS", Carrier)
    monkeypatch.setattr(stop, "wait", lambda seconds: stop.is_set())
    monkeypatch.setitem(sandbox.WATCHED, "acct", (41, app.stamp() + 1e9))
    sandbox.poll(create, stop)
    cases = client.get("/api/ops").json()["cases"]
    assert [(c["awb"], c["channel"]) for c in cases] == [("DLVS77", "sandbox")]
    assert starts == [41] and not sandbox.WATCHED


def test_failure_route_is_demo_only(client, monkeypatch):
    body = dict(reason="ADDRESS_ISSUE", language="ta")
    monkeypatch.setattr(sandbox, "fail_delivery", lambda *a: "DLVS5")
    monkeypatch.delenv("ENABLE_DEMO", raising=False)
    assert client.post("/api/ops/failure", json=body).status_code == 404
    monkeypatch.setenv("ENABLE_DEMO", "true")
    assert client.post("/api/ops/failure", json=body).json() == {"awb": "DLVS5"}
    assert (
        client.post("/api/ops/failure", json={**body, "reason": "x"}).status_code == 422
    )


def test_stop_stays_inside_one_demo(client):
    a, link = start(key="one")
    b, _ = start(key="two")
    client.post(link + "/messages", json=dict(text="STOP", revision=a["revision"]))
    assert load(a)["status"] == "opt_out" and load(b)["status"] == "waiting"


def test_silence_reminds_then_calls_then_hands_over(calls):
    c, link = start()
    app.tick(c["due"])
    app.tick(load(c)["due"])
    assert calls.get(link).json()["call"] == {"state": "ringing"}
    app.tick(load(c)["due"])
    assert load(c)["status"] == "human" and calls.get(link).json()["call"] is None
    assert said(c).count("Voice call placed") == 1
    assert "No answer to the voice call" in said(c)


def test_no_call_at_night_to_judges_or_when_off(calls, monkeypatch):
    night = datetime(2026, 12, 14, 21, 0, tzinfo=app.IST)
    day = night.replace(hour=20)
    case = {"mode": "sandbox"}
    assert voice.callable_now(case, day) and not voice.callable_now(case, night)
    assert not voice.callable_now({"mode": "eval"}, day)
    assert not voice.callable_now({"mode": "pilot"}, day)
    monkeypatch.delenv("ENABLE_VOICE")
    assert not voice.callable_now(case, day)


def test_spoken_answer_still_needs_a_yes(calls, monkeypatch):
    monkeypatch.setenv("VOICE_URL", "https://voice.test")
    monkeypatch.setenv("INTERPRETER_KEY", "k")
    heard = iter(["tomorrow evening", "yes"])
    monkeypatch.setattr(voice, "listen", lambda *a: next(heard))
    c, link = start()

    def speak(kind="audio/webm"):
        revision = calls.get(link).json()["revision"]
        return calls.post(
            f"{link}/speech?revision={revision}",
            content=b"x",
            headers={"Content-Type": kind},
        )

    assert speak().status_code == 404
    assert calls.post(f"/api/ops/{c['id']}/call", json={}).is_success
    assert calls.post(f"/api/ops/{c['id']}/call", json={}).status_code == 409
    assert speak().status_code == 404
    assert calls.post(link + "/call", json=dict(answer=True)).is_success
    assert calls.post(link + "/call", json=dict(answer=True)).status_code == 409
    assert speak("text/plain").status_code == 409
    assert speak().json() == {"heard": "tomorrow evening"}
    call = calls.get(link).json()["call"]
    assert (
        load(c)["status"] == "waiting" and call["listen"] and "2026" not in call["say"]
    )
    assert speak().is_success
    assert load(c)["status"] == "reattempt"
    assert calls.get(link).json()["call"]["over"]
    assert speak().status_code == 409
    assert calls.post(link + "/call", json=dict(answer=False)).is_success
    assert calls.get(link).json()["call"] is None


def test_addresses_never_reach_the_voice_service(calls, monkeypatch):
    monkeypatch.setenv("VOICE_URL", "https://voice.test")
    monkeypatch.setenv("INTERPRETER_KEY", "k")
    c, link = start("ADDRESS_ISSUE")
    calls.post(f"/api/ops/{c['id']}/call", json={})
    calls.post(link + "/call", json=dict(answer=True))
    for text in ("Flat 9, Rose Heights, Birch Road, near Moon School, 400013", "yes"):
        call = calls.get(link).json()["call"]
        assert call["say"] in voice.TYPE_IT.values() and not call["listen"]
        revision = load(c)["revision"]
        calls.post(link + "/messages", json=dict(text=text, revision=revision))
    assert load(c)["status"] == "address_update"
    assert calls.get(link).json()["call"]["say"] in voice.TYPE_IT.values()


def test_decline_and_chat_reply_both_end_the_ring(calls):
    c, link = start(awb="DLVS1")
    calls.post(f"/api/ops/{c['id']}/call", json={})
    calls.post(link + "/call", json=dict(answer=False))
    assert load(c)["status"] == "human"
    c, link = start(awb="DLVS2", key="other")
    calls.post(f"/api/ops/{c['id']}/call", json={})
    revision = load(c)["revision"]
    calls.post(
        link + "/messages", json=dict(text="tomorrow evening", revision=revision)
    )
    assert load(c)["status"] == "waiting" and load(c)["call"] == "missed"


def test_estimate_spreads_all_costs_over_rescues(client):
    def case(awb, mode, **fields):
        c = app.create("key" + awb, event(awb), mode)
        c.update(fields)
        app.log(c, "Read by model")
        with db() as con:
            save(con, c)

    case("A", "eval", status="reattempt", outcome="reattempt", resolved_at=1)
    case("B", "sandbox", reminded=True)
    m = client.get("/api/ops").json()["metrics"]
    # Two openings, one reminder and two reads, over one rescue.
    assert m["cohort"] == "eval" and m["contacted"] == 2
    assert m["estimated_cost_per_rescue"] == round((3 * 58 + 2 * 10) / 100, 2)
    case("C", "pilot")
    assert client.get("/api/ops").json()["metrics"]["estimated_cost_per_rescue"] is None
