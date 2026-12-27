"""Authored development cases for confirmation and context, independent of the audit."""

import pytest
from tests.test_app import start, send, Sandbox
from storage import db, get
import app


def state(i):
    with db() as con:
        return get(con, i)["state"]


def play(client, *steps):
    i = start(client)
    for text in steps:
        assert not Sandbox.calls
        assert send(client, i, text).is_success
    return i


@pytest.mark.parametrize(
    "request_text,confirmation,expected",
    [
        ("tomorrow evening", "Yes, please go ahead.", "reattempt"),
        ("parso subah", "Haan, wahi kar do.", "reattempt"),
        ("बुधवार शाम", "जी हाँ", "reattempt"),
        ("வியாழக்கிழமை மதியம்", "ஆம் உறுதி", "reattempt"),
        ("16 December afternoon", "That's correct, book it.", "reattempt"),
        ("कल सुबह", "ठीक है कर दीजिए", "reattempt"),
        ("upi please", "Bilkul sahi hai", "prepaid"),
        ("please return my package", "yes, send it back", "rto"),
    ],
)
def test_confirm(client, request_text, confirmation, expected):
    i = play(client, request_text, confirmation)
    send(client, i, confirmation)
    assert [c[2] for c in Sandbox.calls] == [expected]


@pytest.mark.parametrize(
    "response",
    [
        "sure can you check with the driver first?",
        "Yes, I understand.",
        "okay if you can guarantee free shipping",
        "go ahead if the driver calls",
        "no, forget it",
        "yes, don't send it",
        "Yes?",
        "haan lekin ruk jao",
        "வேண்டாம்",
    ],
)
def test_doubt_clears_authority(client, response):
    play(client, "tomorrow evening", response, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "text",
    [
        "yes, send it back",
        "yes book it if possible",
        "please send payment link instead",
    ],
)
def test_different_action_is_not_consent(client, text):
    play(client, "tomorrow evening", text)
    assert not Sandbox.calls


def test_keep_day(client):
    i = play(client, "Wednesday", "afternoon", "same day but later")
    assert state(i).get("booking") == {"date": "2026-12-16"}
    send(client, i, "शाम")
    assert not Sandbox.calls
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["slot"] == "evening"
    assert Sandbox.calls[0][3]["date"] == "2026-12-16"


def test_time_revision(client):
    i = play(client, "tomorrow morning", "same day at 2 pm")
    assert not state(i).get("proposal")
    send(client, i, "afternoon")
    assert state(i)["proposal"]["payload"]["date"] == "2026-12-15"


@pytest.mark.parametrize(
    "text",
    ["14:45", "after 6", "twelve thirty", "tomorrow at 9", "17/12/2026 at 10:15"],
)
def test_unsupported_time(client, text):
    play(client, "tomorrow morning", text, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "first,second,yes",
    [
        (
            "That order is not mine",
            "I've checked. Nobody in my family ordered it",
            "yes please",
        ),
        (
            "maine order nhi kiya",
            "ghar mein kisi ne bhi order nahi kiya",
            "haan wapas bhej do",
        ),
        ("यह मेरा ऑर्डर नहीं है", "घर में किसी ने नहीं मंगाया", "हाँ वापस भेज दो"),
        ("இது என் ஆர்டர் இல்லை", "யாரும் ஆர்டர் செய்யவில்லை", "ஆம் திருப்பி அனுப்புங்கள்"),
    ],
)
def test_insistence(client, first, second, yes):
    i = play(client, first, second)
    assert state(i)["proposal"]["action"] == "rto"
    send(client, i, yes)
    assert [x[2] for x in Sandbox.calls] == ["rto"]


@pytest.mark.parametrize(
    "second",
    [
        "still checking",
        "maybe not",
        "I didn't order it but my wife did",
        "not sure yet",
        "not mine if the price changed",
        "I want to keep it",
        "someone else at home ordered it",
    ],
)
def test_denial_uncertain(client, second):
    play(client, "I didn't order it", second, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "text",
    [
        "500 ka note hai, change milega kya?",
        "I have 2000 but no change",
        "५०० रुपये का नोट है",
        "சில்லறை கிடைக்குமா",
    ],
)
def test_money_not_address(client, text):
    i = play(client, text)
    assert not state(i).get("address") and not state(i).get("proposal")


def test_goal_change(client):
    play(client, "pay online", "no, keep COD, tomorrow afternoon", "yes")
    assert [x[2] for x in Sandbox.calls] == ["reattempt"]


def test_address_repair(client):
    play(
        client,
        "PIN 400013",
        "near Central Library",
        "Flat 8, Cedar House",
        "change flat to 11",
        "yes",
    )
    assert Sandbox.calls[0][3] == dict(
        line1="Flat 11, Cedar House",
        city="Mumbai",
        landmark="Central Library",
        pincode="400013",
    )


def test_incomplete_field(client):
    i = play(client, "Flat 21, North Block, PIN 400013", "I already gave you the PIN")
    assert state(i)["address"]["pincode"] == "400013"
    assert not state(i).get("proposal")
    send(client, i, "Clock Tower")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["landmark"] == "Clock Tower"


def test_change_landmark(client):
    i = play(
        client,
        "Flat 21, North Block, near library, PIN 400013",
        "no, different landmark",
    )
    assert "proposal" not in state(i)
    send(client, i, "West Gate")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["landmark"] == "West Gate"


def test_pin_replacement(client):
    i = play(client, "Room 4, South Lane, City Hospital, 999999")
    assert "pincode" not in state(i)["address"]
    send(client, i, "400013")
    send(client, i, "yes correct")
    assert Sandbox.calls[0][3]["line1"] == "Room 4, South Lane"


def test_ambiguous_address(client):
    i = play(client, "Flat 4, Sun Court, Red Wing, 400013")
    assert not state(i).get("proposal")


def test_interrupted(client):
    i = play(client, "tomorrow evening")
    url = "/api/ops/" + i
    client.post(url + "/takeover")
    client.post(url + "/resume")
    send(client, i, "yes please go ahead")
    assert not Sandbox.calls


def test_uncertain_write_correction(client):
    i = play(client, "tomorrow evening")
    Sandbox.broken = True
    assert send(client, i, "yes please go ahead").status_code == 503
    send(client, i, "please change to afternoon")
    Sandbox.broken = False
    app.tick(app.stamp() + 121)
    assert len(Sandbox.calls) == 1
    assert client.get("/api/ops/" + i).json()["owner"] == "human"


@pytest.mark.parametrize(
    "goal", ["pay online", "return my parcel", "Flat 8, near Lake, 400013"]
)
def test_booking_approval_cannot_accept_other_goals(client, goal):
    play(client, goal, "yes book it", "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "edit",
    ["same day but a different time", "not morning", "no, later", "at 2pm", "शाम नहीं"],
)
def test_reject_slot_only(client, edit):
    i = play(client, "tomorrow morning", edit)
    assert "proposal" not in state(i)
    send(client, i, "afternoon")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["date"] == "2026-12-15"


def test_reject_date_only(client):
    i = play(client, "tomorrow morning", "not tomorrow")
    assert "proposal" not in state(i)
    send(client, i, "17/12/2026")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["slot"] == "morning"


def test_reject_paid_option(client):
    i = play(client, "pay online", "no prepaid, keep COD", "yes")
    assert not Sandbox.calls and "proposal" not in state(i)


def test_multiple_edits(client, monkeypatch):
    monkeypatch.setattr(
        Sandbox, "serviceable", lambda self, pin: pin in ("400013", "400001")
    )
    play(
        client,
        "Flat 9, Lake Apartments, near Market, PIN 400013",
        "different landmark",
        "West Gate",
        "PIN is 400001",
        "yes",
    )
    assert Sandbox.calls[0][3] == dict(
        line1="Flat 9, Lake Apartments",
        landmark="West Gate",
        pincode="400001",
        city="Mumbai",
    )


def test_locality_correction(client):
    play(
        client,
        "House 14, North Street, near Railway, 400013",
        "Actually the locality is different",
        "East Road",
        "yes",
    )
    assert Sandbox.calls[0][3]["line1"] == "House 14, East Road"


def test_reject_address_meta(client):
    i = play(
        client,
        "Flat 4, River View, 400013",
        "Everything else is correct",
        "I already gave the pin",
        "yes",
    )
    assert not Sandbox.calls and not state(i).get("proposal")


def test_repeated_pin_no_house(client):
    i = play(client, "Flat 9, near Lake, 400013", "pin changed to 123", "yes")
    assert not Sandbox.calls and "proposal" not in state(i)


@pytest.mark.parametrize(
    "msg",
    [
        "How does prepaid work?",
        "Is there a fee for paying online?",
        "UPI नहीं चाहिए",
        "ஆன்லைன் வேண்டாம்",
    ],
)
def test_payment_question_not_offer(client, msg):
    play(client, msg, "yes")
    assert not Sandbox.calls


def test_approval_with_edited_goal(client):
    i = play(client, "tomorrow evening", "yes but make that Wednesday")
    assert state(i)["proposal"]["payload"]["date"] == "2026-12-16"
    send(client, i, "yes")
    assert len(Sandbox.calls) == 1


@pytest.mark.parametrize(
    "edit",
    ["hold on", "don't do it", "actually wait", "let me check", "एक मिनट", "பொறுங்கள்"],
)
def test_pause_is_not_a_landmark(client, edit):
    play(client, "Flat 7, North Street, 400013", edit, "yes")
    assert not Sandbox.calls


def test_ambiguous_landmarks(client):
    i = play(client, "House 6, Green Park, Clock Tower, 400013")
    assert not state(i).get("proposal")
    send(client, i, "landmark Clock Tower")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["line1"] == "House 6, Green Park"


def test_unparsed_address_edit(client):
    play(client, "Flat 7, North Street, near Bank, 400013", "different entrance", "yes")
    assert not Sandbox.calls


def test_specific_time_correction(client):
    i = play(client, "tomorrow afternoon", "make it 7 p.m.")
    assert not state(i).get("proposal")
    send(client, i, "evening")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["date"] == "2026-12-15"


def test_no_stale_booking_after_negated_switch(client):
    play(client, "tomorrow morning", "don't switch to prepaid", "evening", "yes")
    assert not Sandbox.calls


def test_negative_date_without_replacement(client):
    play(client, "tomorrow morning", "not tomorrow, evening", "yes")
    assert not Sandbox.calls
