"""Pending reviews are decisions about one displayed payload."""

from datetime import date
import pytest

import app
import dialogue
from tests.test_app import start, send, Sandbox
from tests.test_guided import create, post, text, FORM, data, body

DEST = "Flat 78, Sycamore Place, near Library, 400013"


def state(i):
    with app.db() as db:
        return app.get(db, i)["state"]


@pytest.mark.parametrize(
    "opening,approval,action",
    [
        (DEST, "I approve the updated address", "address_update"),
        (DEST, "हाँ, नए पते की पुष्टि करता हूँ", "address_update"),
        (DEST, "haan naya pata confirm kar do", "address_update"),
        (DEST, "ஆம் புதிய முகவரியை உறுதி செய்கிறேன்", "address_update"),
        ("tomorrow afternoon", "Yes I confirm the delivery slot", "reattempt"),
        ("please return my order", "I confirm the return", "rto"),
        ("pay online", "Yes I approve the payment method", "prepaid"),
    ],
)
def test_targeted_assent(client, opening, approval, action):
    i = start(client)
    send(client, i, opening)
    assert not Sandbox.calls and state(i)["proposal"]["action"] == action
    send(client, i, approval)
    assert [x[2] for x in Sandbox.calls] == [action]


@pytest.mark.parametrize(
    "reply,intent",
    [
        ("I approve this address", "confirm"),
        ("That's fine but use Flat 46", "correct"),
        ("No, do not do it", "reject"),
        ("Will that arrive on time?", "question"),
        ("Let me check with the office", "defer"),
        ("Maybe", "ambiguous"),
        ("Yes if possible", "ambiguous"),
        ("I confirm the return", "ambiguous"),
    ],
)
def test_pending_meaning(reply, intent):
    p = dict(
        action="address_update",
        payload=dict(
            line1="Flat 3, Quay Lane",
            city="Mumbai",
            landmark="Garden",
            pincode="400013",
        ),
    )
    assert (
        dialogue.review_intent(dialogue.normalized(reply), p, date(2026, 12, 14))
        == intent
    )


@pytest.mark.parametrize(
    "reply",
    [
        "yes if approved",
        "I confirm the previous address",
        "I will let you know",
        "maybe",
        "is this right?",
        "I confirm the address but change the PIN",
        "please do not save",
        "confirm the return",
        "I confirm the address only after you call",
    ],
)
def test_classifier_cannot_grant_permission(client, monkeypatch, reply):
    i = start(client)
    send(client, i, DEST)
    monkeypatch.setattr(dialogue, "review_intent", lambda *args: "confirm")
    send(client, i, reply)
    assert not Sandbox.calls


def test_conflict_keeps_unaffected_details(client):
    i = start(client)
    send(client, i, DEST)
    send(client, i, "The flat number is either 81 or 18")
    draft = state(i)["address"]
    assert not state(i).get("proposal")
    assert draft["asking"] == "house" and draft["area"] == "Sycamore Place"
    send(client, i, "Flat 81")
    assert not Sandbox.calls
    send(client, i, "I approve the address")
    assert [x[3] for x in Sandbox.calls] == [
        dict(
            line1="Flat 81, Sycamore Place",
            city="Mumbai",
            landmark="Library",
            pincode="400013",
        )
    ]


def test_unclear_correction_does_not_destroy_form(client):
    url = create(client)
    post(client, url, address=FORM)
    old = body(client, url, choice="confirm")
    text(client, url, "The landmark is incorrect")
    view = data(client, url)["guide"]
    assert view["address"]["house"] == FORM["house"] and not view["address"]["landmark"]
    assert client.post(url + "/messages", json=old).status_code == 409
    text(client, url, "Orchid Market")
    assert not Sandbox.calls
    post(client, url, choice="confirm")
    assert Sandbox.calls[0][3]["landmark"] == "Orchid Market"


@pytest.mark.parametrize(
    "reply",
    ["Can you tell me which PIN you have?", "Let me check first", "Not sure yet"],
)
def test_nondecision_preserves_fields_without_authority(client, reply):
    i = start(client)
    send(client, i, DEST)
    send(client, i, reply)
    current = state(i)
    assert "proposal" not in current and current["address"]["area"] == "Sycamore Place"
    send(client, i, "yes")
    assert not Sandbox.calls


def test_address_edited_after_confirmation_prefix(client):
    i = start(client)
    send(client, i, DEST)
    send(client, i, "Yes, but the flat number should be 46")
    assert not Sandbox.calls
    assert state(i)["proposal"]["payload"]["line1"] == "Flat 46, Sycamore Place"
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["line1"] == "Flat 46, Sycamore Place"


@pytest.mark.parametrize(
    "line,edit,expected",
    [
        (
            "Flat 38, Cove Heights, Shore Road, East Park",
            "Change street to Maple Lane",
            "Flat 38, Cove Heights, Maple Lane, East Park",
        ),
        (
            "Flat 38, Cove Heights, Shore Road",
            "Change building to Alpha Heights",
            "Flat 38, Alpha Heights, Shore Road",
        ),
        (
            "Flat 38 Cove Heights, Shore Road",
            "Change building to Alpha Heights",
            "Flat 38 Alpha Heights, Shore Road",
        ),
        ("Flat 38, Shore Road", "Change city to Pune", "Flat 38, Shore Road"),
    ],
)
def test_specific_edits_preserve_other_spans(client, line, edit, expected):
    i = start(client)
    send(client, i, line + ", near Central Bank, 400013")
    send(client, i, edit)
    assert not Sandbox.calls
    send(client, i, "yes")
    assert [x[3]["line1"] for x in Sandbox.calls] == [expected]


def test_street_conflict_requires_precise_reply(client):
    i = start(client)
    send(client, i, "Flat 12, Plain Road, near Beacon, PIN 400013")
    send(client, i, "The street should be Lake Lane or Nash Road")
    assert not state(i).get("proposal") and state(i)["address"]["asking"] == "area"
    send(client, i, "Nash Road")
    assert not Sandbox.calls
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["line1"] == "Flat 12, Nash Road"


@pytest.mark.parametrize(
    "language,place,suffix",
    [
        ("en", "Mumbai", ""),
        ("hi", "मुंबई", " है"),
        ("hinglish", "Mumbai", " hai"),
        ("ta", "மும்பை", " இருக்கு"),
    ],
)
def test_city_is_not_part_of_street(client, language, place, suffix):
    i = start(client)
    send(client, i, language)
    send(client, i, "Flat 16, Elm Ridge, " + place + " 400013" + suffix)
    send(client, i, "near Rose School")
    send(client, i, "yes")
    assert [c[3]["line1"] for c in Sandbox.calls] == ["Flat 16, Elm Ridge"]


@pytest.mark.parametrize(
    "prefix,correction,new",
    [
        ("घर 18", "घर नंबर 81 है, 18 नहीं", "घर 81"),
        ("கடை 18", "கடை எண் 22 தான், 18 இல்லை", "கடை 22"),
        ("Flat 18", "Flat no. 42, not 18", "Flat 42"),
    ],
)
def test_unit_contrast_uses_existing_number(client, prefix, correction, new):
    i = start(client)
    send(client, i, prefix + ", Short Lane, near Juniper Clinic, 400013")
    send(client, i, correction)
    assert not Sandbox.calls
    send(client, i, "yes")
    assert [x[3]["line1"] for x in Sandbox.calls] == [new + ", Short Lane"]


@pytest.mark.parametrize(
    "request_text,reply,action",
    [
        ("pay online", "I confirm the prepaid switch, thank you", "prepaid"),
        (
            "tomorrow evening",
            "Please proceed and book the slot, thank you",
            "reattempt",
        ),
        ("tomorrow afternoon", "Haan ji booking confirm kar do", "reattempt"),
        ("tomorrow afternoon", "हाँ जी समय पक्का कर दें", "reattempt"),
        ("tomorrow afternoon", "ஆம் அந்த நேரம் உறுதி செய்யுங்கள்", "reattempt"),
        (DEST, "ஆமாம் அந்த முகவரியை பதிவு செய்யுங்கள்", "address_update"),
        ("return my order", "Yes, I approve the return, thanks", "rto"),
    ],
)
def test_consent_composes_only_matching_instructions(
    client, request_text, reply, action
):
    i = start(client)
    send(client, i, request_text)
    send(client, i, reply)
    assert [x[2] for x in Sandbox.calls] == [action]


@pytest.mark.parametrize(
    "reply",
    [
        "thanks",
        "okay, thank you",
        "yes, if the price stays the same, thanks",
        "yes but only to the other address, thanks",
        "please confirm if correct",
        "yes and no, thank you",
    ],
)
def test_courtesy_does_not_grant_permission(client, reply):
    i = start(client)
    send(client, i, DEST)
    send(client, i, reply)
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "answer,expected",
    [
        ("Willow Lane", "Cove Court, Willow Lane, Ash Nagar"),
        ("Cove Court, Lake Road, Ash Nagar", "Cove Court, Lake Road, Ash Nagar"),
    ],
)
def test_conflict_restores_only_known_line_parts(client, answer, expected):
    i = start(client)
    send(
        client,
        i,
        "Flat 52, Cove Court, Shore Road, Ash Nagar, near May College, PIN 400013",
    )
    send(client, i, "Change the street to Willow Lane or Lake Road")
    send(client, i, "yes")
    assert not Sandbox.calls and not state(i).get("proposal")
    send(client, i, answer)
    assert not Sandbox.calls
    send(client, i, "yes")
    assert [c[3]["line1"] for c in Sandbox.calls] == ["Flat 52, " + expected]


@pytest.mark.parametrize(
    "start_text,action", [(DEST, "address_update"), ("tomorrow evening", "reattempt")]
)
def test_review_rebuilds_after_pause_without_authorizing(client, start_text, action):
    i = start(client)
    send(client, i, start_text)
    expected = state(i)["proposal"]
    send(client, i, "Please wait")
    assert not state(i).get("proposal")
    send(client, i, "review again")
    assert not Sandbox.calls and state(i)["proposal"] == expected
    send(client, i, "yes")
    assert [c[2] for c in Sandbox.calls] == [action]


@pytest.mark.parametrize(
    "directions",
    [
        "At North Parade turn right towards the cinema",
        "வங்கி தாண்டி இடது பக்கம் திரும்புங்கள்",
        "பாலத்தை கடந்து நேராக போங்க",
        "अस्पताल के बाद बाएँ मुड़ें",
        "Mandir se aage right mudna",
    ],
)
def test_navigation_is_not_a_landmark_name(client, directions):
    i = start(client)
    send(client, i, "Flat 312, Marsh Street, 400013")
    send(client, i, directions)
    assert not state(i).get("proposal")
    send(client, i, "I confirm this address")
    assert not Sandbox.calls


def test_initial_availability_can_defer_one_field(client):
    i = start(client)
    send(client, i, "दोपहर को आना, तारीख बाद में बताता हूँ")
    assert state(i)["booking"]["slot"] == "afternoon"
    assert not state(i).get("proposal") and not Sandbox.calls
