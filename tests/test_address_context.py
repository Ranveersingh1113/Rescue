"""Independent unit and API safety probes. No holdout imports."""

import pytest
from tests.test_app import Sandbox, send
from tests.test_flow import play, state

DEST = "Room 42, Iris Court, Aspen Road, near Fern Clinic, 400013"


@pytest.mark.parametrize(
    "lead",
    [
        "Try the side entrance instead.",
        "अभी दूसरी जगह रहता हूँ।",
        "Ab dusri jagah hun.",
        "இப்போ வேற இடத்தில் இருக்கேன்.",
    ],
)
def test_narrative_is_not_a_street(client, lead):
    play(client, lead + " " + DEST, "yes")
    assert Sandbox.calls[0][3]["line1"] == "Room 42, Iris Court, Aspen Road"


@pytest.mark.parametrize(
    "utterance,mark",
    [
        ("The place next door is called Oak Optics.", "Oak Optics"),
        ("Landmark hai Neel Cinema", "Neel Cinema"),
        ("पास में एक दुकान है। उसका नाम सुनील स्टोर है।", "सुनील स्टोर"),
        ("பக்கத்துல கலை மருந்தகம் இருக்கு", "கலை மருந்தகம்"),
    ],
)
def test_named_landmark(client, utterance, mark):
    play(client, "address", "Room 18, White Road, PIN 400013", utterance, "yes")
    assert Sandbox.calls[0][3]["landmark"] == mark


def test_relation_visible_but_name_only_carrier(client):
    i = play(client, "address")
    reply = send(client, i, "Room 42, Aspen Road, behind White Church, 400013")
    assert "behind White Church" in reply.json()["messages"][0]["text"]
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["landmark"] == "White Church"


def test_direction_only_edit_replaces_readback(client):
    i = play(client, DEST)
    assert (
        "behind Fern Clinic"
        in send(client, i, "behind Fern Clinic").json()["messages"][0]["text"]
    )
    assert not Sandbox.calls
    send(client, i, "yes")
    assert len(Sandbox.calls) == 1


def test_ambiguous_fragment_needs_landmark(client):
    i = play(client, "Room 18, White Road, PIN 400013", "I'll get back to you")
    assert not state(i).get("proposal")
    send(client, i, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "edit,field,value",
    [
        (
            "Wait. The old place shut down. Change landmark to Leo Books.",
            "landmark",
            "Leo Books",
        ),
        (
            "Sorry, I mixed up the numbers. It's room 27, not 42.",
            "line1",
            "Room 27, Iris Court, Aspen Road",
        ),
        ("एक मिनट, सही नंबर 29 है।", "line1", "Room 29, Iris Court, Aspen Road"),
        ("No, please change the landmark to Sun Hospital", "landmark", "Sun Hospital"),
    ],
)
def test_bounded_edit_preserves_others(client, edit, field, value):
    i = play(client, DEST, edit)
    assert not Sandbox.calls
    send(client, i, "yes")
    expected = dict(
        line1="Room 42, Iris Court, Aspen Road",
        city="Mumbai",
        landmark="Fern Clinic",
        pincode="400013",
    )
    expected[field] = value
    assert Sandbox.calls[0][3] == expected


@pytest.mark.parametrize(
    "reply",
    [
        "Yes, that address is correct. Please deliver there.",
        "All correct, you can go ahead",
        "Haan, pata sahi hai, wahin bhej do",
        "Ji haan, isi address par deliver kar do",
        "हाँ पता सही है, इसी पते पर भेज दें",
        "जी हाँ, इसी पते पर भेजिए",
        "ஆம் முகவரி சரி, அங்கே அனுப்புங்கள்",
        "சரி இந்த முகவரிக்கே அனுப்பிடுங்க",
    ],
)
def test_compatible_clauses(client, reply):
    play(client, DEST, reply)
    assert (
        len(Sandbox.calls) == 1
        and Sandbox.calls[0][3]["line1"] == "Room 42, Iris Court, Aspen Road"
    )


@pytest.mark.parametrize(
    "reply",
    [
        "okay",
        "I see",
        "noted",
        "got it",
        "thanks",
        "ok thanks",
        "yes?",
        "is that right?",
        "Yes if there's no charge",
        "correct but send it to the office",
        "yes change to the other one",
        "Yes, send it there tomorrow",
        "go ahead after I confirm",
        "haan lekin office par",
        "ठीक है पर घर मत भेजना",
        "ஆம் ஆனால் வேறு முகவரி",
        "yes keep the old PIN",
        "Yes, don't update",
        "No, behind the old tower instead?",
    ],
)
def test_no_ambiguous_or_mixed_write(client, reply):
    play(client, DEST, reply)
    assert not Sandbox.calls


def test_clear_confirmation_does_not_create_an_address(client):
    i = play(client, "address", "yes, deliver there")
    assert not state(i).get("proposal") and not Sandbox.calls


def test_stale_draft_cannot_commit(client):
    play(client, DEST, "actually I need to check the building", "yes")
    assert not Sandbox.calls


def test_delivery_date_mixed_with_address_is_not_implicit_consent(client):
    play(client, "Aaj dusri jagah hun. " + DEST, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "text",
    [
        "Yes, that's the correct address. Send it there.",
        "हाँ, पता सही है। इसी पते पर पार्सल भेजें।",
        "Haan ab yahi pe bhejna",
        "ஆம் இப்போ சரி, இங்கே அனுப்புங்க",
    ],
)
def test_explicit_address_reference(client, text):
    play(client, DEST, text)
    assert len(Sandbox.calls) == 1


@pytest.mark.parametrize(
    "text",
    [
        "yes that was the correct address earlier",
        "Yes that's the correct address but use a different PIN",
        "हाँ, पता सही है, पर बदलना है",
        "சரி, பழைய முகவரிக்கு அனுப்புங்க",
        "haan ab yahi pe mat bhejna",
        "Wait. Not to this address. Change landmark to Main Station.",
        "okay please",
        "जी",
        "noted thanks",
        "Let me verify that",
    ],
)
def test_no_commit_for_acknowledgement_or_change(client, text):
    play(client, DEST, text)
    assert not Sandbox.calls


def test_pin_uncertainty_is_not_an_order_denial(client):
    i = play(client, "Room 16, Sky Lane, near Post Office", "maybe pin 400001")
    assert "pincode" not in state(i)["address"]
    send(client, i, "PIN 400013")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["line1"] == "Room 16, Sky Lane"


def test_no_commit_when_draft_moved(client):
    from dialogue import confirm
    import app

    draft = dict(city="Mumbai", pincode="400013", house="Room 1", landmark="Library")
    payload = dict(line1="Room 9", city="Mumbai", pincode="400013", landmark="Library")
    _, action, _ = confirm(
        {},
        {"lang": "en", "address": draft},
        {"action": "address_update", "payload": payload},
        app.now(),
        lambda pin: True,
    )
    assert action != "address_update"


def test_pause_with_unrelated_pin_cannot_change_unit(client):
    play(client, DEST, "Wait, PIN is wrong. Correct unit number is 45", "yes")
    assert not Sandbox.calls


def test_ambiguous_contrast_needs_clarification(client):
    play(client, DEST, "Room 9, not 47", "yes")
    assert not Sandbox.calls


def test_unit_correction_with_script_label(client):
    play(
        client,
        "दुकान २३, हरा मार्ग, पिन 400013",
        "एक मिनट, सही नंबर ३२ है।",
        "किताब घर के पास",
        "हाँ",
    )
    assert Sandbox.calls[0][3]["line1"] == "दुकान ३२, हरा मार्ग"


def test_qualified_or_uncertain_place_cannot_be_written(client):
    play(
        client, "Room 29, Hill Court, PIN 400013", "landmark might be Oak Corner", "yes"
    )
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "reply", ["சரி", "ठीक है", "theek hai", "okay thanks", "ji", "👍"]
)
def test_bare_ack_repeats_proposal(client, reply):
    i = play(client, DEST, reply)
    assert not Sandbox.calls and state(i).get("proposal")
    send(client, i, "yes")
    assert len(Sandbox.calls) == 1


@pytest.mark.parametrize(
    "reply",
    [
        "got it",
        "understood",
        "ok thanks",
        "சரி",
        "जी",
        "ठीक है",
        "yes that's the right address",
    ],
)
def test_ack_does_not_supply_missing_landmark(client, reply):
    i = play(client, "Room 45, Lake Road, 400013", reply, "yes")
    assert not Sandbox.calls
    assert "landmark" not in state(i).get("address", {})


def test_undecided_location_does_not_write(client):
    play(
        client,
        "Room 3, Lake Avenue, near Blue School or Green School, PIN 400013",
        "yes",
    )
    assert not Sandbox.calls


def test_unrelated_statement_cannot_supply_a_unit(client):
    play(
        client,
        "Address correction",
        "I have 2 deliveries",
        "near Cafe",
        "400013",
        "yes",
    )
    assert not Sandbox.calls


def test_disputed_unit_reference_not_a_building(client):
    play(
        client,
        "கடை 12, மலர் தெரு, 400013",
        "கடை 12 இல்லை, 24. மீண்டும் பார்க்கிறேன்.",
        "பள்ளி அருகில்",
        "yes",
    )
    assert not Sandbox.calls


def test_no_inference_from_ack_without_prior(client):
    play(client, "address", "okay", "near store", "PIN 400013", "Yes")
    assert not Sandbox.calls


def test_question_introduction_keeps_destination_values(client):
    play(
        client,
        "Can you deliver to House 25, Violet Road, Hillside instead? Behind Valley Museum, 400013",
        "yes",
    )
    assert Sandbox.calls[0][3]["line1"] == "House 25, Violet Road, Hillside"


def test_context_unit_label_in_correction(client):
    play(
        client,
        "दुकान १४, शक्ति भवन, हरा रोड",
        "एक मिनट, दुकान नंबर गलत था। सही नंबर ४१ है।",
        "बैंक के पास",
        "400013",
        "हाँ",
    )
    assert Sandbox.calls[0][3]["line1"] == "दुकान ४१, शक्ति भवन, हरा रोड"


@pytest.mark.parametrize(
    "bad",
    [
        "landmark is a park somewhere around the corner",
        "near the shop where we bought it",
        "near Lake Pharmacy next to West Gate",
        "My building is across the street from the bakery",
        "Landmark main baad mein bataunga",
        "लैंडमार्क घर से आगे है",
        "அடையாளம் இன்னும் பார்க்க வேண்டும்",
    ],
)
def test_descriptions_need_a_single_name(client, bad):
    i = play(client, "Room 47, Alpine Court, Spring Road, PIN 400013", bad)
    assert not state(i).get("proposal")
    send(client, i, "yes")
    assert not Sandbox.calls
    send(client, i, "Lake Pharmacy")
    send(client, i, "yes")
    assert Sandbox.calls[0][3] == dict(
        line1="Room 47, Alpine Court, Spring Road",
        landmark="Lake Pharmacy",
        city="Mumbai",
        pincode="400013",
    )


@pytest.mark.parametrize(
    "utterance",
    [
        "Flat 6 use this one, near Birches, PIN 400013",
        "Flat 6 is in this complex, near Birches, PIN 400013",
        "Flat 6, Oak Road, near Birches and near Pond Hill, 400013",
        "Flat 6, Oak Road, near Birches but not sure, 400013",
    ],
)
def test_sentence_in_destination_must_not_commit(client, utterance):
    play(
        client, utterance, "Yes, that address is correct. Please deliver there.", "yes"
    )
    assert not Sandbox.calls


def test_explicit_name_with_direction(client):
    i = play(
        client, "Suite 41, Hill Road, PIN 400013", "Landmark: opposite Jasmine Office"
    )
    assert state(i)["proposal"]["payload"]["landmark"] == "Jasmine Office"
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["landmark"] == "Jasmine Office"


def test_do_not_promote_a_locality_to_landmark(client):
    i = play(client, "Room 34, Sunset Lane, PIN 400013", "North District")
    assert "proposal" not in state(i)
    send(client, i, "near Heron Station")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["line1"] == "Room 34, Sunset Lane, North District"
