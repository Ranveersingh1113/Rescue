from concurrent.futures import ThreadPoolExecutor
import os
import app
from language import COPY
from tms import TmsError


class Sandbox:
    def reconcile(self, awb, action, payload):
        return False

    def serviceable(self, pin):
        return pin == "400013"

    calls = []
    broken = False

    def __init__(self, key):
        self.key = key

    def lookup(self, awb):
        return dict(
            awb=awb,
            ndr_id=awb,
            brand="Example",
            payment_mode="COD",
            reason_code="CUSTOMER_NOT_REACHABLE",
            customer=dict(phone="9998887766", preferred_language="en"),
            address=dict(city="Mumbai"),
        )

    def write(self, awb, action, payload, idem):
        self.calls.append((self.key, awb, action, payload, idem))
        if self.broken:
            raise TmsError(0)
        return {"ok": True}


base = "/api/eval/conversations"


def start(c, key="sample-secret", awb="ABC123"):
    r = c.post(base, json=dict(tms_api_key=key, awb=awb))
    assert r.status_code == 200
    return r.json()["conversation_id"]


def send(c, i, t):
    return c.post(f"{base}/{i}/messages", json={"text": t})


def goodbye(response):
    """A withdrawal is confirmed once. Callers check the silence that follows."""
    [message] = response.json()["messages"]
    return message["text"] in COPY["opt_out"]


def test_gate_and_privacy(client, monkeypatch):
    a = start(client)
    assert a == start(client)
    assert a != start(client, "other")
    assert client.get("/api/ops", auth=None).status_code == 401
    assert client.get("/api/chat/" + a).status_code == 404
    assert "sample-secret" not in client.get("/api/ops/" + a).text
    assert b"sample-secret" not in open(os.environ["RESCUE_DB"], "rb").read()
    monkeypatch.setenv("ENABLE_EVAL_ROUTES", "false")
    assert send(client, a, "hello").status_code == 404


def test_confirmation_once(client):
    a = start(client)
    send(client, a, "tomorrow morning")
    assert not Sandbox.calls
    with ThreadPoolExecutor(4) as pool:
        replies = list(pool.map(lambda _: send(client, a, "yes"), range(4)))
    assert all(r.status_code == 200 and "messages" in r.json() for r in replies)
    assert len(Sandbox.calls) == 1
    assert Sandbox.calls[0][2] == "reattempt"
    assert Sandbox.calls[0][3]["date"] == "2026-12-15"
    assert client.get("/api/ops").json()["metrics"]["resolved"] == 1


def test_recovery(client):
    a = start(client)
    send(client, a, "tomorrow evening")
    Sandbox.broken = True
    assert send(client, a, "yes").status_code == 503
    assert client.get("/api/ops/" + a).json()["status"] == "uncertain"
    Sandbox.broken = False
    app.tick(app.now().timestamp() + 180)
    assert len(Sandbox.calls) == 2 and Sandbox.calls[0] == Sandbox.calls[1]
    assert client.get("/api/ops/" + a).json()["status"] == "reattempt"


def test_stop(client):
    a = start(client)
    b = start(client, awb="ABC124")
    assert goodbye(send(client, a, "STOP!"))
    assert send(client, a, "STOP!").json() == {"messages": []}
    assert send(client, b, "tomorrow morning").json() == {"messages": []}
    app.tick(app.now().timestamp() + 4000)
    assert [x[2] for x in Sandbox.calls] == ["opt_out"]
    assert client.get("/api/ops/" + b).json()["status"] == "opt_out"


def test_remind(client):
    a = start(client)
    for seconds in [1801, 1802, 3601, 3602]:
        app.tick(app.now().timestamp() + seconds)
    data = client.get("/api/ops/" + a).json()
    assert len(data["messages"]) == 2 and data["owner"] == "human"


def test_operator(client):
    a = start(client)
    url = "/api/ops/" + a
    assert client.post(url + "/takeover").is_success
    assert send(client, a, "tomorrow morning").json() == {"messages": []}
    assert (
        client.post(url + "/messages", json={"text": "Free delivery!"}).status_code
        == 422
    )
    assert client.post(
        url + "/messages", json={"text": "Please confirm your building number."}
    ).is_success
    assert client.post(url + "/resume").is_success
    send(client, a, "yes")
    assert not Sandbox.calls


def test_demo(client, monkeypatch):
    monkeypatch.setenv("ENABLE_DEMO", "true")
    i = client.post("/api/ops/demo", json={"reason": "COD_NOT_READY"}).json()["id"]
    url = "/api/chat/" + client.get("/api/ops/" + i).json()["customer_id"]
    assert client.get(url).is_success
    for text in ("switch to prepaid", "yes"):
        assert client.post(
            url + "/messages",
            json={"text": text, "revision": client.get(url).json()["revision"]},
        ).is_success
    assert client.get(url).json()["status"] == "prepaid"
    assert not Sandbox.calls
