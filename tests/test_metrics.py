from concurrent.futures import ThreadPoolExecutor

import pytest

import app
from storage import db, save, setup
from tests.test_app import Sandbox


@pytest.fixture
def feed(client, monkeypatch):
    monkeypatch.setenv("IMPACT_TOKEN", "feed-key")

    def post(case, event_id, kind, **fields):
        body = dict(awb=case["event"]["awb"], event_id=event_id, kind=kind)
        return client.post(
            "/api/impact/" + case["id"],
            auth=None,
            headers={"Authorization": "Bearer feed-key"},
            json={**body, **fields},
        )

    return post


def make_case(awb, status="reattempt", mode="pilot"):
    case = app.create("key", Sandbox("key").lookup(awb), mode)
    if status != "waiting":
        case.update(status=status, outcome=status, resolved_at=app.stamp())
        with db() as con:
            save(con, case)
    return case


def report(client):
    return client.get("/api/ops").json()["metrics"]


def test_distinct_rates(client, feed):
    a, b = make_case("A"), make_case("B")
    make_case("C", "rto")
    d = make_case("D", "prepaid")
    make_case("E", "waiting")
    assert feed(a, "a", "delivered").is_success
    assert feed(d, "d", "delivered").is_success
    m = report(client)
    assert m["delivered_rescues"] == 2 and m["delivery_pending"] == 1
    assert m["recovery_actions"] == 3 and m["rescued_pct"] is None
    assert m["reattempt_success_pct"] == 100 and m["reattempt_pending"] == 1
    assert m["cohort_rto_pct"] is None
    assert feed(b, "b", "rto").is_success
    m = report(client)
    assert m["reattempt_success_pct"] == 50 and m["reattempt_completed"] == 2
    assert m["ndr_rto_pct"] == 40 and m["ndr_rto_count"] == 2
    data = [{"awb": a, "status": "rto" if a in "BC" else "delivered"} for a in "ABCDEF"]

    def put(rows):
        return client.put(
            "/api/impact/cohort",
            auth=None,
            headers={"Authorization": "Bearer feed-key"},
            json={"shipments": rows},
        )

    assert put(data + [data[0]]).status_code == 422
    assert put(data[1:]).status_code == 409
    assert put(data).is_success
    assert put(data).is_success
    assert report(client)["cohort_rto_pct"] == 33.33
    assert report(client)["cohort_shipments"] == 6
    assert put(data + [{"awb": "G", "status": "pending"}]).is_success
    assert report(client)["cohort_rto_pct"] is None
    assert client.put("/api/impact/cohort", json={"shipments": data}).status_code == 401


def test_metrics(client, monkeypatch, feed):
    monkeypatch.setenv("PILOT_COST_INR", "36")
    monkeypatch.setenv("DELIVERED_RESCUES", "4")
    cases = []
    for i, status in enumerate(["reattempt"] * 6 + ["rto"] * 2 + ["waiting"] * 2):
        case = make_case(str(i), status)
        case["timeline"][0]["at"] = 0
        case["started"] = 600
        if i < 8:
            case["resolved_at"] = (i + 1) * 600
        if i != 9:
            app.chat(case, "customer", "hi")
        with db() as con:
            save(con, case)
        cases.append(case)
    make_case("demo", mode="demo")
    make_case("judge", mode="eval")
    result = report(client)
    assert result["contacted"] == 9 and result["resolved"] == 8
    assert result["median_minutes"] == 45
    assert result["recovery_rate"] == 60
    assert result["rescued_pct"] is None and result["cost_per_action"] is None
    assert result["delivery_pending"] == 6 and result["cost_pending"] == 10
    for i, case in enumerate(cases):
        assert feed(case, f"sms-{i}", "outreach_cost", amount_paise=360).is_success
        if i < 6:
            assert feed(case, f"scan-{i}", "delivered" if i < 4 else "rto").is_success
    setup()
    result = report(client)
    assert result["rescued_pct"] == 40
    assert result["delivered_rescues"] == 4 and result["verified_rto"] == 2
    assert result["recorded_cost_paise"] == 3600
    assert result["cost_per_action"] == 6
    assert result["cost_per_rescue"] == 9
    assert feed(cases[0], "labour", "cost", amount_paise=400).is_success
    assert report(client)["cost_per_rescue"] == 10
    assert feed(cases[1], "extra", "cost", amount_paise=200).is_success
    assert report(client)["cost_per_rescue"] == 10.50
    assert app.metrics([])["rescued_pct"] is None


def test_partial_coverage_and_zero(client, feed):
    a, b = make_case("A"), make_case("B", "address_update")
    assert feed(a, "scan-A", "rto").is_success
    assert feed(a, "sms-A", "outreach_cost", amount_paise=0).is_success
    result = report(client)
    assert result["delivery_pending"] == result["cost_pending"] == 1
    assert result["rescued_pct"] is None and result["cost_per_action"] is None
    assert feed(b, "scan-B", "rto").is_success
    assert feed(b, "sms-B", "outreach_cost", amount_paise=0).is_success
    result = report(client)
    assert result["rescued_pct"] == result["cost_per_action"] == 0
    assert result["cost_per_rescue"] is None


def test_feed_authorization_and_binding(client, feed, monkeypatch):
    case = make_case("A")
    assert (
        client.post(
            "/api/impact/" + case["id"],
            json=dict(event_id="scan", awb="A", kind="delivered"),
        ).status_code
        == 401
    )
    assert feed(case, "scan", "delivered", awb="B").status_code == 404
    for mode in ("demo", "eval"):
        assert feed(make_case(mode, mode=mode), "scan", "delivered").status_code == 404
    for status in ("waiting", "rto"):
        assert feed(make_case(status, status), "scan", "delivered").status_code == 409
    monkeypatch.delenv("IMPACT_TOKEN")
    assert feed(case, "scan", "delivered").status_code == 404


def test_replay_and_costs(client, feed):
    case = make_case("A", "prepaid")
    other = make_case("B", "waiting")
    for _ in range(2):
        assert feed(case, "scan", "delivered").is_success
        assert feed(case, "bill", "cost", amount_paise=35).is_success
    assert feed(case, "scan2", "rto").status_code == 409
    assert feed(case, "bill", "cost", amount_paise=34).status_code == 409
    assert feed(other, "bill", "cost", amount_paise=35).status_code == 409
    assert feed(other, "bill2", "cost", amount_paise=55).is_success
    assert feed(other, "sms", "outreach_cost", amount_paise=10).is_success
    assert feed(other, "sms2", "outreach_cost", amount_paise=10).status_code == 409
    assert report(client)["recorded_cost_paise"] == 100
    with db() as con:
        for c in (case, other):
            c["outreach_cost_paise"] = 50
            save(con, c)
    assert feed(case, "sms3", "outreach_cost", amount_paise=50).status_code == 409
    result = report(client)
    assert result["delivered_rescues"] == 1
    assert result["cost_per_rescue"] == 1.9


def test_invalid_events(feed):
    case = make_case("A")
    for amount in (None, -1, "50", True, 1.5, 2**63):
        assert feed(case, "bill", "cost", amount_paise=amount).status_code == 422
    assert feed(case, "bill", "cost").status_code == 422
    assert feed(case, "", "delivered").status_code == 422
    assert feed(case, "scan", "delivered", amount_paise=20).status_code == 422
    assert feed(case, "scan", "scheduled").status_code == 422


def test_concurrent_billing_and_filtered_reports(client, feed):
    a, b = make_case("A"), make_case("B")
    with ThreadPoolExecutor(4) as pool:
        attempts = list(
            pool.map(lambda _: feed(a, "bill", "cost", amount_paise=75), range(4))
        )
    assert all(r.is_success for r in attempts)
    assert sum(r.json()["recorded"] for r in attempts) == 1
    assert feed(a, "sms-a", "outreach_cost", amount_paise=0).is_success
    assert feed(a, "scan-a", "delivered").is_success
    assert feed(b, "sms-b", "outreach_cost", amount_paise=126).is_success
    full = report(client)
    assert full["cost_per_action"] == 1.01
    assert full["cost_per_rescue"] is None
    subset = app.metrics([app.summary(a)])
    assert subset["cost_per_rescue"] == 0.75
    assert subset["rescued_pct"] == 100
