import pytest
import app
from tests.test_app import Sandbox, start, send


def test_address_detail(client):
    i = start(client)
    url = "/api/ops/" + i
    send(client, i, "Flat 202, Garden Towers, near Central Park, pincode 400013")
    send(client, i, "call 9998887766")
    assert client.get(url, auth=None).status_code == 401
    assert "Garden Towers" not in client.get("/api/ops").text
    assert "9998887766" not in client.get(url).text
    assert "Garden Towers" in client.get(url).text


@pytest.mark.parametrize(
    "lang,text",
    [
        ("en", "Which entrance should the driver use?"),
        ("hi", "क्या गार्ड पार्सल ले सकते हैं?"),
        ("hinglish", "Gate ka number bata sakte hain?"),
        ("ta", "எந்த வாசலுக்கு வர வேண்டும்?"),
    ],
)
def test_operator(client, lang, text):
    event = Sandbox("key").lookup("ABC123")
    event["customer"]["preferred_language"] = lang
    url = "/api/ops/" + app.create("key", event, "pilot")["id"]
    assert client.post(url + "/takeover").is_success
    templates = client.get(url).json()["templates"]
    if lang != "en":
        assert not set(templates.values()).intersection(
            app.operator_templates({"state": {"lang": "en"}}).values()
        )
    assert client.post(url + "/messages", json={"text": text}).is_success
    assert client.get(url).json()["messages"][-1]["text"] == text
    for unsafe in [
        "Send the OTP",
        "Delivery is on us",
        "We'll cover shipping",
        "Postage is included",
        "You'll get 100 back",
        "Shipping is complimentary",
        "डिलीवरी फ्री है",
        "டெலிவரி ஃப்ரீ",
        "₹100",
        "No fees",
        "भुगतान",
        "கட்டணம்",
        "https://example.org",
    ]:
        assert client.post(url + "/messages", json={"text": unsafe}).status_code == 422


def test_no_password_means_no_login_except_for_real_customers(client, monkeypatch):
    monkeypatch.delenv("OPS_PASSWORD")
    for path in ("/", "/api/ops"):
        assert client.get(path, auth=None).status_code == 200
    monkeypatch.setenv("TMS_PILOT_KEY", "pilot")
    for path in ("/", "/api/ops"):
        assert client.get(path, auth=None).status_code == 401
        assert client.get(path, auth=("ops", "")).status_code == 401
