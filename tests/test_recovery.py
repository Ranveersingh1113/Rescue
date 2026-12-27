from tests.test_app import goodbye, start, send, Sandbox
import app


def pending(client):
    i = start(client)
    send(client, i, "tomorrow morning")
    Sandbox.broken = True
    assert send(client, i, "yes").status_code == 503
    Sandbox.broken = False
    return i


def test_lost_receipt(client, monkeypatch):
    i = pending(client)
    monkeypatch.setattr(Sandbox, "reconcile", lambda *args: True)
    app.tick(app.stamp() + 121)
    assert len(Sandbox.calls) == 1
    assert client.get("/api/ops/" + i).json()["status"] == "reattempt"


def test_pause_on_correction(client):
    i = pending(client)
    send(client, i, "no, change to evening")
    app.tick(app.stamp() + 121)
    assert len(Sandbox.calls) == 1
    assert client.get("/api/ops/" + i).json()["owner"] == "human"


def test_stop_outage(client):
    i = start(client)
    Sandbox.broken = True
    assert goodbye(send(client, i, "STOP"))
    assert send(client, i, "hello").json() == {"messages": []}
    Sandbox.broken = False
    app.tick(app.stamp() + 121)
    assert len(Sandbox.calls) == 2 and Sandbox.calls[0] == Sandbox.calls[1]


def test_stale_tab(client, monkeypatch):
    monkeypatch.setenv("ENABLE_DEMO", "true")
    i = client.post("/api/ops/demo", json={"reason": "COD_NOT_READY"}).json()["id"]
    url = "/api/chat/" + client.get("/api/ops/" + i).json()["customer_id"]
    assert client.post(
        url + "/messages", json={"text": "prepaid", "revision": 0}
    ).is_success
    assert (
        client.post(url + "/messages", json={"text": "yes", "revision": 0}).status_code
        == 409
    )
    assert client.post(
        url + "/messages", json={"text": "STOP", "revision": 0}
    ).is_success
    assert client.get(url).json()["status"] == "opt_out"
