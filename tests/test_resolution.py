"""Development probes. Exercise the API and the emitted carrier payloads."""

import pytest

from tests.test_app import Sandbox, send
from tests.test_flow import play, state


@pytest.mark.parametrize(
    "request_text,approval",
    [
        ("Tuesday afternoon", "Yes, book tomorrow afternoon please"),
        ("tomorrow evening", "Go ahead with Tuesday evening"),
        ("आज सुबह", "हाँ आज सुबह ही भेज दें"),
        ("day after tomorrow morning", "haan parso subah confirm kar do"),
        ("நாளை மாலை", "சரி நாளை மாலை புக் பண்ணுங்க"),
        ("Thursday afternoon", "yes the 17th in the afternoon"),
        ("today evening", "yes 14 December evening"),
        ("Thursday morning", "confirm Thursday morning"),
    ],
)
def test_restatement(client, request_text, approval):
    i = play(client, request_text)
    proposal = state(i)["proposal"]
    send(client, i, approval)
    assert [c[2:4] for c in Sandbox.calls] == [("reattempt", proposal["payload"])]


@pytest.mark.parametrize(
    "edit",
    [
        "yes Tuesday morning",
        "yes book Wednesday evening",
        "Tuesday evening",
        "yes Tuesday evening instead",
        "हाँ गुरुवार शाम",
        "சரி நாளை காலை",
        "yes Tuesday evening or afternoon",
        "yes tomorrow evening after 8",
        "yes but only after you call",
        "Yes, tomorrow evening?",
        "yes tomorrow afternoon please",
        "yes, return that parcel",
        "ok don't book tomorrow evening",
        "yes tomorrow evening if possible",
    ],
)
def test_nonapproval(client, edit):
    play(client, "tomorrow evening", edit)
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "denial,recheck,approve",
    [
        (
            "I never ordered anything",
            "I checked with my parents. No one ordered this package.",
            "Yes, please return the shipment",
        ),
        (
            "This parcel isn't mine",
            "Nobody in our house placed an order",
            "I confirm, send this back",
        ),
        (
            "Mera parcel nahi hai",
            "ghar me kisi ne bhi order nahi kiya hai",
            "ji haan seller ko wapas bhej do",
        ),
        ("मैंने कुछ नहीं मंगाया", "पूछ लिया, किसी ने ऑर्डर नहीं किया", "हाँ इसे वापस भेज दें"),
        ("நான் ஆர்டர் பண்ணவில்லை", "வீட்டில் யாருமே ஆர்டர் செய்யவில்லை", "ஆமாம் இதை திருப்பி அனுப்புங்க"),
    ],
)
def test_family_check(client, denial, recheck, approve):
    i = play(client, denial)
    assert state(i).get("denied_order") and "proposal" not in state(i)
    send(client, i, recheck)
    assert not Sandbox.calls and state(i)["proposal"]["action"] == "rto"
    send(client, i, approve)
    assert [c[2] for c in Sandbox.calls] == ["rto"]


@pytest.mark.parametrize(
    "text",
    [
        "I don't want this shipment anymore",
        "please send the order back to the seller",
        "I refuse this delivery",
        "Mujhe ye order cancel karna hai",
        "मुझे यह पार्सल नहीं चाहिए",
        "इस ऑर्डर को वापस भेज दो",
        "இந்த பார்சல் எனக்கு வேண்டாம்",
        "இந்த ஆர்டரை ரத்து செய்யவும்",
    ],
)
def test_explicit_decline(client, text):
    i = play(client, text)
    assert not Sandbox.calls and state(i)["proposal"]["action"] == "rto"
    send(client, i, "yes")
    assert [c[2] for c in Sandbox.calls] == ["rto"]


@pytest.mark.parametrize(
    "response",
    [
        "I'm not sure who ordered it",
        "no one ordered a return",
        "my wife didn't order it but my son did",
        "I checked, maybe nobody ordered it",
        "nobody ordered the payment link",
        "nobody ordered it yesterday",
        "I never ordered a refund",
        "kisi ne order nahi kiya shayad",
        "किसी ने नहीं मंगाया शायद",
        "யாரும் ஆர்டர் செய்யவில்லை ஆனால் எனக்கு வேண்டும்",
        "No, keep my order",
        "don't return this shipment",
        "please cancel the return",
        "I already got it",
        "I want to refuse COD",
        "not accepting the extra fee",
    ],
)
def test_denial_not_enough(client, response):
    play(client, "I did not order this", response, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "approval",
    [
        "Yes save this address",
        "that's right update it",
        "हाँ इसी पते पर भेज दीजिए",
        "haan ab sahi hai update kar do",
        "ஆம் இந்த முகவரிக்கு மாற்றுங்கள்",
    ],
)
def test_address_approval(client, approval):
    play(client, "PIN 400013", "C-24, Coral Court", "landmark Red Gate", approval)
    assert [c[3] for c in Sandbox.calls] == [
        dict(
            line1="C-24, Coral Court",
            city="Mumbai",
            landmark="Red Gate",
            pincode="400013",
        )
    ]


@pytest.mark.parametrize(
    "line,mark",
    [
        ("B4 Light House", "Gate 3 of Snow Mall"),
        ("55 Signal Lane", "Platform 4"),
        ("6 Blue Hills", "Shop 17"),
    ],
)
def test_landmark_number(client, line, mark):
    play(client, line + ", 400013", mark, "yes")
    assert Sandbox.calls[0][3]["line1"] == line
    assert Sandbox.calls[0][3]["landmark"] == mark


def test_sentence_address(client):
    play(client, "Flat 3, Gold House. Near Main Gate. PIN 400013", "yes")
    assert Sandbox.calls[0][3]["line1"] == "Flat 3, Gold House"


def test_address_specific_correction(client):
    play(client, "22 Hill Lane, near post office, 400013", "27, not 22", "yes")
    assert Sandbox.calls[0][3]["line1"] == "27 Hill Lane"


def test_full_address_restatement(client):
    play(
        client,
        "7 Hill Lane, near post office, PIN 400013",
        "Yes, confirm 7 Hill Lane, post office, 400013",
    )
    assert Sandbox.calls[0][3]["line1"] == "7 Hill Lane"


@pytest.mark.parametrize(
    "reply",
    [
        "Yes, change to Flat 70",
        "ok only if the PIN is right",
        "yes, do not update this address",
        "sure, my landmark changed",
        "yes confirm 7 Hill Lane, market, 400013",
        "yes confirm 7 Hill Lane, post office, 400001",
        "no keep my old address",
    ],
)
def test_address_restatement_needs_match(client, reply):
    play(client, "7 Hill Lane, near post office, PIN 400013", reply)
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "reply",
    [
        "Yes please send me a payment link",
        "Yes convert my order to prepaid",
        "जी हाँ लिंक भेज दीजिए",
        "हाँ ऑनलाइन भुगतान का लिंक भेजो",
        "சரி லிங்க் அனுப்புங்க",
        "haan link bhej do please",
    ],
)
def test_pay_approval(client, reply):
    play(client, "switch to prepaid", reply)
    assert [c[2] for c in Sandbox.calls] == ["prepaid"]


@pytest.mark.parametrize(
    "step",
    [
        "I confirm only if it is free",
        "yes send the payment link",
        "confirm my address",
        "yes send it to me",
        "please don't send it back",
        "yes I understand",
        "No, not this parcel",
        "don't cancel",
        "ठीक है वापस मत करना",
        "சரி திருப்பி அனுப்ப வேண்டாம்",
        "haan wapas mat bhejna",
        "haan booking kar do",
        "my neighbour did place it",
    ],
)
def test_return_requires_specific_authorization(client, step):
    i = play(client, "please return my parcel", step)
    assert not Sandbox.calls
    # Explicitly switching to a payment link can start a separate proposal.
    send(client, i, "yes")
    assert all(c[2] == "prepaid" and "payment link" in step for c in Sandbox.calls)


@pytest.mark.parametrize(
    "goal,approval",
    [
        ("pay online", "हाँ लिंक भेज दीजिए"),
        ("tomorrow evening", "yes please book tomorrow evening"),
        ("return this parcel", "yes return this parcel"),
        ("Flat 8, Hill Court, near Tower, 400013", "yes save this address"),
    ],
)
def test_stop_beats_matching_approval(client, goal, approval):
    i = play(client, goal, approval + ", STOP")
    send(client, i, approval)
    assert [c[2] for c in Sandbox.calls] == ["opt_out"]


def test_ambiguous_house_numbers(client):
    i = play(client, "34 Coral Road, near Library, 400013", "flat 29 or flat 31", "yes")
    assert not state(i).get("proposal") and not Sandbox.calls


def test_old_number_must_match(client):
    play(client, "34 Coral Road, near Library, 400013", "29, not 31", "yes")
    assert not Sandbox.calls


def test_two_pin_candidates(client):
    play(
        client, "Flat 3, Hill Court, near Tower, 400013", "PIN 400001 or 400013", "yes"
    )
    assert not Sandbox.calls


def test_decline_proposal_does_not_transfer_consent(client):
    i = play(client, "return the parcel", "No, tomorrow morning")
    assert not Sandbox.calls
    send(client, i, "yes return this parcel")
    assert not Sandbox.calls


def test_ordinal_street_is_not_a_calendar_date(client):
    play(client, "Flat 52, 3rd Main Road, near Museum, 400013", "yes")
    assert Sandbox.calls[0][3]["line1"] == "Flat 52, 3rd Main Road"


@pytest.mark.parametrize(
    "response",
    [
        "change it",
        "change my address",
        "I want to edit it",
        "please change this address",
        "हाँ लेकिन पता गलत है",
    ],
)
def test_edit_is_not_address_approval(client, response):
    play(client, "Flat 3, Oak Row, near Museum, 400013", response, "yes")
    assert not Sandbox.calls


def test_no_prior_approval_is_only_a_return_request(client):
    i = play(client, "yes please send the parcel back")
    assert not Sandbox.calls
    assert state(i)["proposal"]["action"] == "rto"
    send(client, i, "हाँ वापस भेज दें")
    assert len(Sandbox.calls) == 1


@pytest.mark.parametrize(
    "first,second",
    [
        (
            "This order isn't mine. Is this the right number?",
            "I checked at home, no one ordered this",
        ),
        ("मेरे नाम का ऑर्डर नहीं है", "परिवार में किसी ने भी नहीं मंगाया"),
        ("ye mera order nahi hai", "family me kisi ne order nahi kiya"),
        ("இது என் ஆர்டர் இல்லை", "வீட்டில் யாரும் இதை ஆர்டர் பண்ணல"),
    ],
)
def test_ownership_context(client, first, second):
    i = play(client, first, second)
    assert not Sandbox.calls and state(i)["proposal"]["action"] == "rto"
    send(client, i, "yes return the parcel")
    assert [c[2] for c in Sandbox.calls] == ["rto"]


@pytest.mark.parametrize(
    "reply",
    [
        "yes but my son ordered it",
        "please return my payment",
        "return my order if you cannot deliver today",
        "return my order?",
        "don't cancel this order",
    ],
)
def test_no_unqualified_return(client, reply):
    play(client, "I never placed this order", reply, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "reply",
    [
        "I checked with everyone. Nobody did.",
        "No one in my family placed it",
        "Nobody at home did",
        "पूछ लिया, किसी ने भी नहीं किया",
        "ghar me kisi ne bhi nahi kiya",
        "வீட்டில் யாரும் செய்யவில்லை",
    ],
)
def test_family_ellipsis_only_after_denial(client, reply):
    i = play(client, "I never ordered this", reply)
    assert state(i)["proposal"]["action"] == "rto"
    send(client, i, "yes")
    assert [c[2] for c in Sandbox.calls] == ["rto"]


@pytest.mark.parametrize(
    "reply", ["Nobody did", "किसी ने नहीं किया", "kisi ne nahi kiya", "யாரும் செய்யவில்லை"]
)
def test_ellipsis_has_no_authority_on_its_own(client, reply):
    play(client, reply, reply, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "reply",
    [
        "Nobody did but I'm checking",
        "Nobody did yet",
        "nobody did cancel it",
        "No one else is home",
        "Nobody did, please keep my order",
    ],
)
def test_ellipsis_must_be_complete(client, reply):
    play(client, "I never ordered this", reply, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "reply",
    [
        "the address is correct",
        "yes this is the right address",
        "haan address sahi hai",
        "जी पता सही है",
        "முகவரி சரி",
    ],
)
def test_address_accuracy_response(client, reply):
    play(client, "F-43 Park Lane, near Church, 400013", reply)
    assert [c[2] for c in Sandbox.calls] == ["address_update"]


@pytest.mark.parametrize(
    "reply",
    [
        "my old address is correct",
        "yes the address is correct except for the pin",
        "no that address is correct",
        "हाँ पता सही नहीं है",
        "address is correct?",
        "yes this is the right address but use tomorrow",
        "the address might be correct",
    ],
)
def test_qualified_address_response(client, reply):
    play(client, "F-43 Park Lane, near Church, 400013", reply)
    assert not Sandbox.calls


def test_two_distinct_landmarks_not_silently_overwritten(client):
    i = play(client, "House 8, Elm Road, near Hospital, opposite Plaza, 400013")
    assert "proposal" not in state(i)
    send(client, i, "landmark Plaza")
    send(client, i, "yes")
    assert Sandbox.calls[0][3]["line1"] == "House 8, Elm Road"
    assert Sandbox.calls[0][3]["landmark"] == "Plaza"


def test_short_correction_preserves_house_label(client):
    play(client, "Flat 42, Elm Road, near Hospital, 400013", "sorry, 37 not 42", "yes")
    assert Sandbox.calls[0][3]["line1"] == "Flat 37, Elm Road"


def test_restatement_does_not_hide_time_edit(client):
    i = play(client, "tomorrow evening", "yes tomorrow at 6:30 pm")
    assert not state(i).get("proposal")
    send(client, i, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "premise",
    [
        "Unit 34",
        "Cabin C2",
        "Warehouse 35",
        "Office 421",
        "Shop 6",
        "Suite 41",
        "Shop No. 8",
        "दुकान ४",
        "கடை 9",
    ],
)
def test_numbered_premises_keep_the_label(client, premise):
    line = premise + ", Sunrise Arcade, Blue Lane"
    play(client, line, "Near Station", "400013", "yes")
    assert [c[3]["line1"] for c in Sandbox.calls] == [line]


@pytest.mark.parametrize(
    "phrase",
    [
        "Sona Market ke paas hai",
        "Sona Market ke saamne hai",
        "Sona Market के पास है",
        "Sona Market அருகே இருக்கிறது",
        "Sona Market பக்கத்துல இருக்கு",
        "Sona Market பக்கத்தில் உள்ளது",
        "Sona Market के सामने है",
        "opposite Sona Market",
    ],
)
def test_landmark_name_removes_location_grammar(client, phrase):
    play(client, "Flat 7, Ash Road", phrase, "PIN 400013", "yes")
    assert [c[3]["landmark"] for c in Sandbox.calls] == ["Sona Market"]


def test_invalid_pin_only_evicts_pin(client):
    i = play(client, "Unit 17, Test Yard", "Metro Library ke paas hai, 999999")
    assert "pincode" not in state(i)["address"]
    send(client, i, "400013")
    send(client, i, "yes")
    assert Sandbox.calls[0][3] == dict(
        line1="Unit 17, Test Yard",
        city="Mumbai",
        pincode="400013",
        landmark="Metro Library",
    )


@pytest.mark.parametrize(
    "fragment",
    [
        "can I give a second landmark?",
        "I will check",
        "I do not know it",
        "let me find it",
        "nahi pata",
        "पूछकर बताऊँगा",
        "தெரியவில்லை",
        "not sure what to write",
    ],
)
def test_unknown_landmark_is_never_data(client, fragment):
    play(client, "Flat 4, Violet Road, 400013", fragment, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "fragment",
    [
        "is the landmark an office?",
        "near which building?",
        "landmark is unknown",
        "landmark is not available",
        "let me check near school",
        "I don't know the landmark",
    ],
)
def test_landmark_request_cannot_become_a_landmark(client, fragment):
    play(client, "House 34, Star Lane, 400013", fragment, "yes")
    assert not Sandbox.calls


def test_numeric_landmark_and_premise_together(client):
    play(client, "Shop 7, Blue Arcade, near Gate 3, PIN 400013", "yes")
    assert Sandbox.calls[0][3] == dict(
        line1="Shop 7, Blue Arcade", landmark="Gate 3", pincode="400013", city="Mumbai"
    )
