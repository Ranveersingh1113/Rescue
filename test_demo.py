from local_demo import seed
import app


def test_seed(client, monkeypatch):
    monkeypatch.setenv("ENABLE_DEMO", "true")
    seed()
    data = client.get("/api/ops").json()
    assert len(data["cases"]) == 5
    assert all(c["demo"] for c in data["cases"])
    assert data["metrics"]["resolved"] == 2
    assert {c["status"] for c in data["cases"]} == {
        "prepaid",
        "reattempt",
        "waiting",
        "human",
    }
    assert all(c["channel"] == "demo" for c in data["cases"])
    assert not app.enabled("ENABLE_POLLING")
