from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
import app
from tests.test_app import Sandbox, goodbye, start, send

FORM = dict(
    house="Flat 204B",
    area="Rose Heights, Birch Road",
    city="Mumbai",
    landmark="Opposite Moon School",
    pincode="४०००१३",
)
WITHDRAW = "இனிமேல் என்னைத் தொடர்பு கொள்ள அனுமதி இல்லை. போன் செய்யவோ மெசேஜ் அனுப்பவோ வேண்டாம்."


def create(client, reason="ADDRESS_ISSUE", key="tenant", awb="web", **updates):
    event = Sandbox(key).lookup(awb)
    event.update(reason_code=reason, **updates)
    ident = app.create(key, event, "pilot")["id"]
    return "/api/chat/" + client.get("/api/ops/" + ident).json()["customer_id"]


def data(client, url):
    return client.get(url).json()


def body(client, url, **kwargs):
    c = data(client, url)
    return dict(token=c["guide"]["token"], revision=c["revision"], **kwargs)


def post(client, url, **kwargs):
    return client.post(url + "/messages", json=body(client, url, **kwargs))


def text(client, url, value):
    return client.post(
        url + "/messages", json=dict(text=value, revision=data(client, url)["revision"])
    )


def options(client, url):
    g = data(client, url)["guide"]
    assert len(g["buttons"]) <= 3
    return {b["id"] for b in g["buttons"] + g["more"]}


def test_form_then_text_and_stale_tabs(client):
    url = create(client)
    assert data(client, url)["guide"]["address"]["city"] == "Mumbai"
    form = body(client, url, address=FORM)
    assert client.post(url + "/messages", json=form).is_success
    assert client.post(url + "/messages", json=form).status_code == 409
    assert options(client, url) == {"confirm", "change", "cancel"}
    old = body(client, url, choice="confirm")
    assert text(client, url, "change landmark to Sunrise Tower").is_success
    assert client.post(url + "/messages", json=old).status_code == 409
    assert not Sandbox.calls
    assert text(
        client, url, "Yes, everything is correct. Please save this address."
    ).is_success
    assert [x[3] for x in Sandbox.calls] == [
        dict(
            line1="Flat 204B, Rose Heights, Birch Road",
            city="Mumbai",
            landmark="Sunrise Tower",
            pincode="400013",
        )
    ]


def test_invalid_pin_recollection_and_double_click(client):
    url = create(client)
    assert post(client, url, address={**FORM, "pincode": "999999"}).is_success
    a = data(client, url)["guide"]["address"]
    assert a["house"] == FORM["house"] and not a["pincode"]
    assert text(client, url, "400013").is_success
    tap = body(client, url, choice="confirm")
    with ThreadPoolExecutor(2) as pool:
        statuses = sorted(
            pool.map(
                lambda _: client.post(url + "/messages", json=tap).status_code, range(2)
            )
        )
    assert statuses == [200, 409] and len(Sandbox.calls) == 1


@pytest.mark.parametrize("mode", ["pending", "human", "uncertain", "queued", "open"])
def test_withdrawal(client, mode):
    url = create(client)
    ident = url.split("/")[-1].split(".")[0]
    opening = body(client, url, address=FORM)
    second = create(client, awb="sibling")
    if mode in ("pending", "uncertain"):
        assert post(client, url, address=FORM).is_success
    if mode == "human":
        assert client.post("/api/ops/" + ident + "/takeover").is_success
    if mode == "uncertain":
        Sandbox.broken = True
        assert post(client, url, choice="confirm").status_code == 503
        Sandbox.broken = False
    if mode == "queued":
        app.tick(app.stamp() + 1801)
    assert goodbye(
        client.post(url + "/messages", json={"revision": 0, "text": WITHDRAW})
    )
    assert client.post(url + "/messages", json=opening).status_code == 409
    count = len(data(client, url)["messages"])
    app.tick(app.stamp() + 7200)
    assert len(data(client, url)["messages"]) == count
    assert all(
        data(client, u)["status"] == "opt_out" and data(client, u)["guide"] is None
        for u in (url, second, create(client, awb="later"))
    )
    assert [x[2] for x in Sandbox.calls] == (
        ["address_update"] if mode == "uncertain" else []
    ) + ["opt_out"]
    assert data(client, create(client, key="other"))["status"] == "waiting"


@pytest.mark.parametrize(
    "s",
    [
        WITHDRAW,
        "இனி எனக்கு போன் செய்ய வேண்டாம்",
        "தொடர்பு கொள்ள அனுமதி இல்லை",
        "மெசேஜ் அனுப்பவோ அழைக்கவோ வேண்டாம்",
    ],
)
def test_stop_variants(s):
    assert app.dialogue.is_stop(s)


def test_schedule_options_and_cancel(client, monkeypatch):
    time = app.now().replace(day=18, hour=13)
    monkeypatch.setattr(app, "now", lambda: time)
    url = create(client, "FUTURE_DELIVERY_REQUESTED")
    assert options(client, url) - {"more"} == {"2026-12-18", "2026-12-19", "2026-12-21"}
    assert post(client, url, choice="2026-12-18").is_success
    assert options(client, url) == {"afternoon", "evening"}
    assert text(client, url, "evening").is_success
    assert post(client, url, choice="change").is_success
    assert text(client, url, "tomorrow").is_success
    assert "2026-12-19" in str(data(client, url)["guide"]["review"])
    assert post(client, url, choice="cancel").is_success
    text(client, url, "yes")
    assert not Sandbox.calls


def test_tampered_and_cross_chat(client):
    url = create(client)
    other = create(client, awb="other")
    bad = body(client, url, address=FORM)
    assert client.post(other + "/messages", json=bad).status_code == 409
    assert post(client, url, choice="confirm").status_code == 409
    assert post(client, url, choice="prepaid").status_code == 409
    assert post(client, url, address={**FORM, "action": "rto"}).status_code == 422
    assert (
        post(
            client, url, address={**FORM, "area": "please call me on arrival"}
        ).status_code
        == 422
    )
    assert not Sandbox.calls


def test_expired_proposal(client, monkeypatch):
    url = create(client, "COD_NOT_READY")
    assert post(client, url, choice="prepaid").is_success
    tap = body(client, url, choice="confirm")
    later = app.now() + timedelta(hours=2)
    monkeypatch.setattr(app, "now", lambda: later)
    assert client.post(url + "/messages", json=tap).status_code == 409
    text(client, url, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "reply",
    [
        "okay",
        "noted",
        "yes if it is free",
        "yes?",
        "yes but change the house to 205",
        "please wait",
    ],
)
def test_not_consent(client, reply):
    url = create(client)
    post(client, url, address=FORM)
    text(client, url, reply)
    assert not Sandbox.calls


def test_payment_refusal_and_restricted(client, monkeypatch):
    monkeypatch.setitem(
        app.policy.PROFILES, "Example Restricted", dict(actions=["reattempt"])
    )
    url = create(client, "COD_NOT_READY", brand="Example Restricted")
    assert "prepaid" not in options(client, url)
    assert post(client, url, choice="prepaid").status_code == 409
    u = create(client, "COD_NOT_READY", awb="paid", payment_mode="PREPAID")
    assert "prepaid" not in options(client, u)
    u = create(client, "CUSTOMER_REFUSED", awb="unknown")
    assert options(client, u) == {"family", "return", "agent"}
    assert post(client, u, choice="return").is_success and not Sandbox.calls
    assert post(client, u, choice="confirm").is_success
    assert [x[2] for x in Sandbox.calls] == ["rto"]


def test_text_eval_stays_text(client):
    ident = start(client)
    for s in ["tomorrow", "evening", "yes"]:
        result = send(client, ident, s).json()
        assert set(result) == {"messages"} and set(result["messages"][0]) == {"text"}
    assert len(Sandbox.calls) == 1


def test_edit_slot_recheck_expiry(client, monkeypatch):
    url = create(client, "CUSTOMER_NOT_REACHABLE")
    for tap in ["2026-12-14", "afternoon", "change", "change_slot", "morning"]:
        assert post(client, url, choice=tap).is_success
    assert "2026-12-14" in str(data(client, url)["guide"]["review"])
    later = app.now().replace(hour=11, minute=55)
    monkeypatch.setattr(app, "now", lambda: later)
    # Reopen the day and make a new morning proposal before the cutoff.
    text(client, url, "today morning")
    later = later + timedelta(minutes=6)
    post(client, url, choice="confirm")
    assert not Sandbox.calls and options(client, url) == {"afternoon", "evening"}


def test_lost_form_write_reconciles(client, monkeypatch):
    url = create(client)
    post(client, url, address=FORM)
    tap = body(client, url, choice="confirm")
    Sandbox.broken = True
    assert client.post(url + "/messages", json=tap).status_code == 503
    assert client.post(url + "/messages", json=tap).status_code == 409
    monkeypatch.setattr(Sandbox, "reconcile", lambda *args: True)
    app.tick(app.stamp() + 120)
    assert len(Sandbox.calls) == 1 and data(client, url)["status"] == "address_update"


def test_form_takeover_and_resume(client):
    url = create(client)
    ident = url.split("/")[-1].split(".")[0]
    post(client, url, address=FORM)
    tap = body(client, url, choice="confirm")
    for op in ["takeover", "resume"]:
        client.post("/api/ops/" + ident + "/" + op).raise_for_status()
        assert client.post(url + "/messages", json=tap).status_code == 409
    text(client, url, "yes")
    assert not Sandbox.calls


def test_text_and_guided_same_destination(client):
    i = start(client)
    for s in [
        "change address",
        "Bungalow 12, Pearl Lane in Mumbai",
        "near Gold Clinic in Mumbai",
        "400013",
        "yes",
    ]:
        send(client, i, s)
    url = create(client)
    post(
        client,
        url,
        address=dict(
            house="Bungalow 12",
            area="Pearl Lane",
            landmark="Near Gold Clinic",
            city="Mumbai",
            pincode="400013",
        ),
    )
    post(client, url, choice="confirm")
    assert [x[3] for x in Sandbox.calls] == [
        dict(
            line1="Bungalow 12, Pearl Lane",
            landmark="Gold Clinic",
            city="Mumbai",
            pincode="400013",
        )
    ] * 2


def test_form_brand_change_and_failure(client, monkeypatch):
    url = create(client)
    post(client, url, address=FORM)
    tap = body(client, url, choice="confirm")
    monkeypatch.setitem(app.policy.PROFILES, "Example", dict(actions=["reattempt"]))
    assert client.post(url + "/messages", json=tap).status_code == 409
    text(client, url, "yes")
    assert data(client, url)["status"] == "human" and not Sandbox.calls


def test_no_stale_approval_after_interrupted_edit(client, monkeypatch):
    url = create(client)
    post(client, url, address=FORM)
    with monkeypatch.context() as m:
        m.setattr(Sandbox, "serviceable", lambda *args: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            text(client, url, "change landmark to Rose Tower")
    text(client, url, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "unit,edit,want",
    [
        ("Flat 61", "The flat number is 14.", "Flat 14"),
        ("Office 501", "office 520 kar do", "Office 520"),
        ("அறை எண் 76", "அறை எண் 18 என்று மாற்றவும்", "அறை எண் 18"),
        ("Shop 1", "shop number is 5. Please change it to Shop 5.", "Shop 5"),
    ],
)
def test_only_correct_unit_value(client, unit, edit, want):
    url = create(client)
    assert post(client, url, address={**FORM, "house": unit}).is_success
    text(client, url, edit)
    text(client, url, "yes")
    assert [x[3]["line1"] for x in Sandbox.calls] == [want + ", " + FORM["area"]]


@pytest.mark.parametrize(
    "part",
    [
        "एक मिनट",
        "மாற்றுங்கள்",
        "कृपया आना",
        "बदल गया",
        "ஒரு நிமிஷம்",
        "go straight and then left",
    ],
)
def test_no_instruction_as_form_value(client, part):
    url = create(client)
    assert post(client, url, address={**FORM, "landmark": part}).status_code == 422


@pytest.mark.parametrize(
    "answer",
    [
        "Yes, I want to pay online, please send the link",
        "Haan online payment karna hai, link bhejo",
        "हाँ ऑनलाइन भुगतान करना है, लिंक भेजें",
        "ஆம் ஆன்லைனில் பணம் கட்டுகிறேன் லிங்க் அனுப்புங்க",
    ],
)
def test_confirm_specific_payment(client, answer):
    url = create(client, "COD_NOT_READY")
    post(client, url, choice="prepaid")
    text(client, url, answer)
    assert [x[2] for x in Sandbox.calls] == ["prepaid"]


@pytest.mark.parametrize(
    "answer",
    [
        "Yes, I want to pay online if you can deliver",
        "Wait don't send the link",
        "Can I pay online?",
        "yes prepaid but first change the address",
        "yes pay online tomorrow",
    ],
)
def test_qualified_payment(client, answer):
    url = create(client, "COD_NOT_READY")
    post(client, url, choice="prepaid")
    text(client, url, answer)
    assert not Sandbox.calls


def test_no_chatter_in_unit_patch():
    from address_fields import from_form, collect, payload

    for unit, edit, want in [
        ("मकान 62", "ध्यान दिया, मकान 26 है।", "मकान 26"),
        ("அறை 8", "அறை 18 என்று போட்டுக்கோங்க.", "அறை 18"),
        ("Flat 36", "I've just noticed, Flat 63.", "Flat 63"),
    ]:
        draft = from_form({**FORM, "house": unit})
        collect(draft, edit)
        assert payload(draft)["line1"] == want + ", " + FORM["area"]


def test_pin_explanation_cannot_supply_missing_area():
    from address_fields import collect, payload

    draft = dict(
        house="Door 3", area="", landmark="West Mill", city="Mumbai", asking="area"
    )
    collect(draft, "PIN 400013, I missed a digit")
    assert not payload(draft) and draft["pincode"] == "400013"
    collect(draft, "PIN 400013, ek digit kam tha")
    assert not payload(draft)


def test_preserve_literal_house_label_in_replacement():
    from address_fields import collect

    draft = dict(house="House 22", area="West Gate", city="Mumbai")
    collect(draft, "correction, house 23")
    assert draft["house"] == "house 23"


@pytest.mark.parametrize(
    "approval",
    [
        "Yes, you can ship it there",
        "Yes, please go ahead and use that address",
        "Yes, proceed with this address",
    ],
)
def test_permission_with_explicit_target(client, approval):
    url = create(client)
    post(client, url, address=FORM)
    text(client, url, approval)
    assert [r[2] for r in Sandbox.calls] == ["address_update"]


@pytest.mark.parametrize(
    "approval",
    [
        "yes you can send a link",
        "yes you can change the street",
        "you can use that address if I am home",
        "yes confirm the old address",
    ],
)
def test_no_cross_action_or_qualification(client, approval):
    url = create(client)
    post(client, url, address=FORM)
    text(client, url, approval)
    assert not Sandbox.calls
