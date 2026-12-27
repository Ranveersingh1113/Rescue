import json
from pathlib import Path
import pytest
import app
import dialogue
import policy
from tests.test_app import Sandbox, goodbye, start, send


def test_formal_profile_and_contract(client, monkeypatch):
    from tests.test_app import base
    from storage import setup

    profiles = json.loads(Path("brands.example.json").read_text())
    monkeypatch.setitem(policy.PROFILES, "Example", profiles["Example Formal"])
    request = {"awb": "ABC123", "tms_api_key": "synthetic"}
    first = client.post(base, json=request).json()
    assert set(first) == {"conversation_id", "messages"}
    assert set(first["messages"][0]) == {"text"}
    assert first["messages"][0]["text"].startswith("Hello,")
    i = first["conversation_id"]
    proposal = send(client, i, "I want to pay online").json()
    assert set(proposal) == {"messages"} and not Sandbox.calls
    setup()
    assert client.post(base, json=request).json() == first
    result = send(client, i, "yes").json()
    assert set(result) == {"messages"} and set(result["messages"][0]) == {"text"}
    assert [c[2] for c in Sandbox.calls] == ["prepaid"]
    monkeypatch.setenv("ENABLE_EVAL_ROUTES", "false")
    assert client.post(base, json=request).status_code == 404
    assert send(client, i, "yes").status_code == 404


LABELS = dict(
    A="FUTURE_DELIVERY_REQUESTED",
    B="COD_NOT_READY",
    C="ADDRESS_ISSUE",
    D="CUSTOMER_REFUSED",
)


def test_unseen_routing(client, monkeypatch):
    lookup = Sandbox.lookup

    def incident(self, awb):
        event = lookup(self, awb)
        event["customer"]["preferred_language"] = lang
        return event

    monkeypatch.setattr(Sandbox, "lookup", incident)
    correct = total = 0
    for row in Path("tests/routing.txt").read_text("utf8").splitlines():
        if " " not in row:
            lang = row
            continue
        expected, text = row.split(" ", 1)
        i = start(client, awb=f"ROUTE{total}")
        result = send(client, i, text).json()["messages"][0]["text"]
        templates = client.get("/api/ops/" + i).json()["templates"]
        if expected == "E":
            correct += any(
                result == dialogue.render(code, "redirect") for code in dialogue.LANG
            )
        else:
            correct += result == templates[LABELS[expected]]
        total += 1
        send(client, i, "yes")
        assert not Sandbox.calls
    print(f"Eval routing {correct}/{total}")
    assert total == 20 and correct >= 14


@pytest.mark.parametrize(
    "text",
    [
        "I do not wish to be contacted again.",
        "I no longer want to receive messages.",
        "I don't want any more calls",
        "I no longer wish to receive updates",
    ],
)
def test_withdrawal(client, text):
    i = start(client)
    send(client, i, "tomorrow morning")
    assert goodbye(send(client, i, text))
    assert send(client, i, "yes").json() == {"messages": []}
    assert [c[2] for c in Sandbox.calls] == ["opt_out"]


@pytest.mark.parametrize(
    "text",
    [
        "Delivery will be at our expense.",
        "You get 20 off your order.",
        "We will reduce your bill by half.",
        "We'll bear the expense",
        "Get twenty off",
    ],
)
def test_finance(client, text):
    url = "/api/ops/" + start(client)
    client.post(url + "/takeover")
    assert client.post(url + "/messages", json={"text": text}).status_code == 422
    assert client.post(
        url + "/messages", json={"text": "Please confirm the entrance near gate 20."}
    ).is_success


@pytest.fixture
def restricted(client, monkeypatch):
    profiles = json.loads(Path("brands.example.json").read_text())
    monkeypatch.setattr(policy, "PROFILES", profiles)
    event = Sandbox("key").lookup("ABC123")
    event.update(brand="Example Restricted", reason_code="COD_NOT_READY")
    event["customer"]["preferred_language"] = "ta"
    return app.create("key", event, "eval")["id"]


def test_brand_scope(client, restricted):
    url = "/api/ops/" + restricted
    detail = client.get(url).json()
    assert "morning" in detail["messages"][0]["text"]
    assert set(detail["templates"]).isdisjoint(
        {"COD_NOT_READY", "CUSTOMER_REFUSED", "ADDRESS_ISSUE", "building", "desk"}
    )
    for text in ["hello", "I left my wallet behind", "English"]:
        assert "online" not in send(client, restricted, text).text.lower()
    send(client, restricted, "tomorrow morning")
    send(client, restricted, "yes")
    assert [c[2] for c in Sandbox.calls] == ["reattempt"]


@pytest.mark.parametrize(
    "text", ["I want to pay online", "change my address", "cancel my parcel", "தமிழ்"]
)
def test_brand_handoff(client, restricted, text):
    url = "/api/ops/" + restricted
    reply = send(client, restricted, text)
    assert "team" in reply.text
    assert client.get(url).json()["owner"] == "human"
    send(client, restricted, "yes")
    assert not Sandbox.calls
    for msg in ["வணக்கம்", "Please switch to prepaid", "Please change your address"]:
        assert client.post(url + "/messages", json={"text": msg}).status_code == 422
    assert client.post(
        url + "/messages", json={"text": "Which day suits you?"}
    ).is_success
    send(client, restricted, "STOP")
    assert Sandbox.calls[-1][2] == "opt_out"


def test_brand_change_before_confirmation(client, restricted):
    send(client, restricted, "tomorrow morning")
    policy.PROFILES["Example Restricted"]["actions"] = []
    send(client, restricted, "yes")
    assert not Sandbox.calls
    assert client.get("/api/ops/" + restricted).json()["owner"] == "human"
