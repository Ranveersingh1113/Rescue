from datetime import timedelta
import pytest
import app
from tests.test_app import start, send, Sandbox


def test_missed_deadlines(client, monkeypatch):
    i = start(client)
    send(client, i, "tomorrow evening")
    advance(monkeypatch, 7200)
    c = client.get("/api/ops/" + i).json()
    assert c["owner"] == "human" and len(c["messages"]) == 4
    send(client, i, "yes")
    assert not Sandbox.calls


def advance(monkeypatch, seconds):
    later = app.now() + timedelta(seconds=seconds)
    monkeypatch.setattr(app, "now", lambda: later)
    app.tick(app.stamp())


@pytest.mark.parametrize(
    "text",
    [
        "tomorrow evening",
        "morning",
        "Flat 4",
        "what's the score?",
        "I never ordered this",
    ],
)
def test_silent_after_reply(client, monkeypatch, text):
    i = start(client)
    advance(monkeypatch, 1500)
    send(client, i, text)
    url = "/api/ops/" + i
    advance(monkeypatch, 1799)
    assert len(client.get(url).json()["messages"]) == 3
    advance(monkeypatch, 1)
    assert len(client.get(url).json()["messages"]) == 4
    advance(monkeypatch, 5400)
    assert client.get(url).json()["owner"] == "human"
    send(client, i, "yes")
    assert not Sandbox.calls


def test_at_most_one_even_after_reply(client, monkeypatch):
    i = start(client)
    advance(monkeypatch, 1800)
    send(client, i, "tomorrow evening")
    advance(monkeypatch, 1801)
    case = client.get("/api/ops/" + i).json()
    assert len(case["messages"]) == 4 and case["owner"] == "human"


def test_resume_rearms_and_stale_operator_cannot_send(client, monkeypatch):
    i = start(client)
    url = "/api/ops/" + i
    client.post(url + "/takeover")
    rev = client.get(url).json()["revision"]
    send(client, i, "Hello")
    assert (
        client.post(url + "/messages", json={"text": "Hi", "revision": rev}).status_code
        == 409
    )
    client.post(url + "/resume")
    advance(monkeypatch, 1801)
    assert len(client.get(url).json()["messages"]) == 3
    advance(monkeypatch, 1801)
    assert client.get(url).json()["owner"] == "human"


def test_no_followup_after_success(client, monkeypatch):
    i = start(client)
    send(client, i, "tomorrow evening")
    send(client, i, "yes")
    advance(monkeypatch, 7201)
    case = client.get("/api/ops/" + i).json()
    assert len(case["messages"]) == 5 and case["status"] == "reattempt"
