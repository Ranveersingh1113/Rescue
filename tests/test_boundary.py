import pytest
from tests.test_app import start, send, Sandbox


@pytest.mark.parametrize(
    "text",
    [
        "Cancel all future texts",
        "Please take me off your messaging list",
        "Cancel any more future SMS alerts",
        "Take me off the WhatsApp list",
    ],
)
def test_optout(client, text):
    i = start(client)
    send(client, i, text)
    send(client, i, "yes")
    assert [c[2] for c in Sandbox.calls] == ["opt_out"]


@pytest.mark.parametrize(
    "text",
    [
        "Cancel my return request",
        "Cancel",
        "Cancel everything",
        "Cancel my order update request",
        "Undo my return",
        "Cancel it",
        "Cancel this order if late",
        "cancel my pickup",
        "रद्द कीजिए",
        "ரத்து செய்யவும்",
    ],
)
def test_review(client, text):
    i = start(client)
    send(client, i, "tomorrow evening")
    send(client, i, text)
    send(client, i, "yes")
    assert not Sandbox.calls
    assert client.get("/api/ops/" + i).json()["owner"] == "human"


def test_financial_topics_require_approved_reply(client):
    url = "/api/ops/" + start(client)
    client.post(url + "/takeover")
    for text in [
        "We will cover the shipping fee",
        "Your delivery fee will be zero",
        "We pick up the tab",
        "Checking your shipment now — payment guaranteed",
    ]:
        assert client.post(url + "/messages", json={"text": text}).status_code == 422
    template = client.get(url).json()["templates"]["payments"]
    assert client.post(url + "/messages", json={"text": template}).is_success


def test_old_unsafe_proposal_is_not_authorized(client):
    from storage import db, get, save

    i = start(client)
    with db() as con:
        c = get(con, i)
        c["state"]["proposal"] = {"action": "rto", "payload": {"reason": "legacy"}}
        save(con, c)
    send(client, i, "yes")
    assert not Sandbox.calls
    assert client.get("/api/ops/" + i).json()["owner"] == "human"


@pytest.mark.parametrize(
    "text",
    [
        "I didn't order this, please cancel it",
        "Please send my parcel back",
        "Maine order nahi kiya, cancel kar do",
        "मेरा पार्सल रद्द करो",
    ],
)
def test_explicit_return(client, text):
    i = start(client)
    send(client, i, text)
    assert not Sandbox.calls
    send(client, i, "yes")
    assert [c[2] for c in Sandbox.calls] == ["rto"]
