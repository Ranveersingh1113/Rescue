import time
from unittest.mock import Mock

import pytest
import app
import semantic
from tests.test_app import Sandbox, goodbye, start, send


def test_missing_encoder(monkeypatch, tmp_path):
    monkeypatch.setattr(semantic, "DIRECTORY", tmp_path)
    semantic.load.cache_clear()
    try:
        assert semantic.suggest("a private message") is None
        assert app.policy.suggest("I left my wallet behind") == "COD_NOT_READY"
    finally:
        semantic.load.cache_clear()


def test_clarification_context_not_consent(client, monkeypatch):
    monkeypatch.setattr(app.policy, "suggest", lambda _: "ADDRESS_ISSUE")
    i = start(client)
    send(client, i, "Driver went to the other side")
    assert "PIN" in send(client, i, "yes").json()["messages"][0]["text"]
    assert not Sandbox.calls
    send(client, i, "please pay online")
    send(client, i, "yes")
    assert [c[2] for c in Sandbox.calls] == ["prepaid"]


def test_address_correction_cannot_reconfirm_unchanged_fields(client):
    i = start(client)
    send(client, i, "Flat 15, Lake Gardens, near Market, 400013")
    send(client, i, "Actually the locality is different")
    send(client, i, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "text,action",
    [
        ("No cash here, could you send the payment link?", "prepaid"),
        ("I wasn't home, but tomorrow afternoon is good", "reattempt"),
        ("House No. 18, Park View, near station, PIN 400013", "address_update"),
    ],
)
def test_failure_explanation_does_not_negate_request(client, text, action):
    i = start(client)
    send(client, i, text)
    assert not Sandbox.calls
    send(client, i, "yes")
    assert [c[2] for c in Sandbox.calls] == [action]


@pytest.mark.parametrize(
    "text",
    [
        "Please refrain from messaging me",
        "Please remove my number from your database",
        "I am not interested in receiving any more messages",
        "Kindly refrain from contacting us",
        "Delete my phone number from your system",
    ],
)
def test_explicit_suppression(client, text):
    i = start(client)
    send(client, i, "pay online")
    assert goodbye(send(client, i, text))
    assert send(client, i, "yes").json() == {"messages": []}
    assert [c[2] for c in Sandbox.calls] == ["opt_out"]


@pytest.mark.parametrize(
    "text",
    [
        "Don't delete my number from the system",
        "Do not refrain from sending me updates",
        "संदेश बंद मत करो",
        "Please don't remove my data",
        "stop by the new bus stop",
    ],
)
def test_keep_contact(text):
    assert not app.dialogue.is_stop(text)


@pytest.mark.parametrize(
    "text",
    [
        "Your delivery is on the house",
        "We will cut the total in half",
        "We will deliver it for nothing",
        "Shipping is complimentary",
        "We will lower the amount",
    ],
)
def test_non_numeric_offer(client, text):
    url = "/api/ops/" + start(client)
    client.post(url + "/takeover")
    assert client.post(url + "/messages", json={"text": text}).status_code == 422


@pytest.mark.parametrize(
    "text",
    [
        "I can't pay online",
        "pay online mat karna",
        "I didn't ask for UPI",
        "only if you can guarantee tomorrow morning",
        "tomorrow evening unless it rains",
        "don't change my address",
        "tomorrow morning at 13:45",
        "I am not able to pay online",
        "कल शाम अगर छुट्टी हुई",
        "நாளை காலை முடியாது",
    ],
)
def test_no_conditional_action(client, text):
    i = start(client)
    send(client, i, "tomorrow afternoon")
    send(client, i, text)
    send(client, i, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "text",
    [
        "not morning, evening instead",
        "subah nahi sham karo",
        "सुबह नहीं शाम",
        "காலை வேண்டாம் மாலை",
    ],
)
def test_unambiguous_slot_revision(client, text):
    i = start(client)
    send(client, i, "day after tomorrow morning")
    send(client, i, text)
    assert not Sandbox.calls
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["slot"] == "evening"
    assert Sandbox.calls[0][3]["date"] == "2026-12-16"


@pytest.mark.parametrize(
    "value",
    ["rto", {"action": "prepaid"}, TimeoutError("private"), None, "COD_NOT_READY"],
)
def test_local_model_authority(client, monkeypatch, caplog, value):
    model = Mock()
    if isinstance(value, Exception):
        model.predict.side_effect = value
    else:
        model.predict.return_value = value
    monkeypatch.setattr(semantic, "load", lambda: model)
    i = start(client)
    r = send(client, i, "brilliant indigo dragonfruit")
    assert model.predict.called and r.status_code == 200
    send(client, i, "yes")
    assert not Sandbox.calls
    assert "dragonfruit" not in caplog.text


def test_deadline(monkeypatch):
    model = Mock()
    model.predict.side_effect = lambda _: time.sleep(1)
    monkeypatch.setattr(semantic, "load", lambda: model)
    before = time.monotonic()
    assert semantic.suggest("unexpected") is None
    assert time.monotonic() - before < 0.8
