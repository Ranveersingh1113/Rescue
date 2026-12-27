import pytest
from tests.test_app import start, send, Sandbox
import app
import policy


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("I left my wallet behind", "COD_NOT_READY"),
        ("My building has a different entrance", "ADDRESS_ISSUE"),
        ("Mere paas cash nahi hai", "COD_NOT_READY"),
        ("घर पर कोई नहीं है", "FUTURE_DELIVERY_REQUESTED"),
        ("நான் ஊரில் இல்லை", "FUTURE_DELIVERY_REQUESTED"),
        ("bananas and elephants", None),
        ("yes", None),
    ],
)
def test_classifier(text, label):
    assert policy.suggest(text) == label


def test_profile(client, monkeypatch):
    monkeypatch.setitem(
        policy.PROFILES,
        "Example",
        {"actions": [], "languages": ["en"], "tone": "formal"},
    )
    i = start(client)
    send(client, i, "tomorrow morning")
    send(client, i, "yes")
    assert not Sandbox.calls
    assert client.get("/api/ops/" + i).json()["owner"] == "human"
    send(client, i, "STOP")
    assert Sandbox.calls[-1][2] == "opt_out"


def test_pilot_eval_collision(client):
    event = Sandbox("key").lookup("ABC123")
    pilot = app.create("sample-secret", event, "pilot")
    i = start(client)
    assert i == pilot["id"]
    reply = send(client, i, "tomorrow morning")
    assert reply.status_code == 200
    assert client.get("/api/chat/" + i).status_code == 404


def test_clarification(client):
    i = start(client)
    r = send(client, i, "I left my wallet behind")
    assert "online" in r.json()["messages"][0]["text"]
    send(client, i, "yes")
    assert not Sandbox.calls
