"""Address collection through the competition endpoints, independent of holdouts."""

import itertools

import pytest

from tests.test_app import send, Sandbox
from tests.test_flow import play, state


def assert_address(line, landmark, pin="400013"):
    assert [x[2:4] for x in Sandbox.calls] == [
        (
            "address_update",
            dict(line1=line, landmark=landmark, pincode=pin, city="Mumbai"),
        )
    ]


@pytest.mark.parametrize(
    "parts",
    itertools.permutations(
        ["Suite 44 Redwood Arcade", "Harbour Road, PIN 400013", "opposite Moon Clinic"]
    ),
)
def test_independent_parts_in_any_order(client, parts):
    i = play(client, "Please update my address", *parts)
    assert not Sandbox.calls
    send(client, i, "Yes")
    assert_address("Suite 44 Redwood Arcade, Harbour Road", "Moon Clinic")


@pytest.mark.parametrize(
    "unit, district, landmark, name",
    [
        (
            "Room 19 Sky Court",
            "Palm Junction",
            "It's across from Amber Park",
            "Amber Park",
        ),
        ("ऑफिस ३६ नवल सदन", "बाग रोड", "शक्ति बैंक के पीछे", "शक्ति बैंक"),
        ("कमरा 7 मधुर भवन", "राज मार्ग", "सामने डाकघर है", "डाकघर"),
        ("बी 18 राम निवास", "राज मार्ग", "अजय स्कूल के पास है", "अजय स्कूल"),
        ("அறை 6 மலர் இல்லம்", "தெற்கு வீதி", "பச்சை பள்ளி பின்னால்", "பச்சை பள்ளி"),
        ("பிளாட் 35 வசந்தம்", "கோவில் தெரு", "சிவா மருத்துவமனை எதிரில்", "சிவா மருத்துவமனை"),
        ("பி 28 வானம்", "புதிய தெரு", "ராஜ் சினிமா பின்னாடி", "ராஜ் சினிமா"),
        ("ஆபீஸ் 8 ஓவியம்", "கிழக்கு தெரு", "தீபா கடை பக்கத்தில்", "தீபா கடை"),
        (
            "Unit A6 Orbit",
            "Coast Road",
            "Delta School ke bagal mein hai",
            "Delta School",
        ),
    ],
)
def test_components_before_premises(client, unit, district, landmark, name):
    play(client, "address", f"{landmark}, {district}", unit, "PIN 400013", "yes")
    assert_address(unit + ", " + district, name)


@pytest.mark.parametrize(
    "initial, followup",
    [
        ("House 23 Star House, North Street", "House 12, not 23. PIN 400013"),
        ("House 23 Star House, North Street", "12 not 23, pincode 400013"),
        ("House 23 Star House, North Street", "House 12. PIN 400013"),
    ],
)
def test_only_replace_house_number(client, initial, followup):
    play(client, initial, "next to Pioneer Pharmacy", followup, "yes")
    assert_address("House 12 Star House, North Street", "Pioneer Pharmacy")


def test_keep_locality_when_new_unit_includes_building(client):
    play(
        client,
        "address update",
        "near Public Hall, Lake District",
        "B-202 Sun Apartments, 400013",
        "yes",
    )
    assert_address("B-202 Sun Apartments, Lake District", "Public Hall")


def test_avoid_duplicate_locality(client):
    play(
        client,
        "address",
        "South Park Road, near Rainbow School",
        "Flat 27, South Park Road",
        "PIN 400013",
        "yes",
    )
    assert_address("Flat 27, South Park Road", "Rainbow School")


def test_street_followup_with_landmark(client):
    play(
        client,
        "Address correction",
        "Shop 35, Lake Garden Estate",
        "Paper Lane, behind Moon Bakery",
        "400013",
        "yes",
    )
    assert_address("Shop 35, Lake Garden Estate, Paper Lane", "Moon Bakery")


def test_ordinal_in_unit_and_street(client):
    play(
        client,
        "Address: Flat 103 Cedar Court, 5th Lane, Sector 9, near Clock Tower, 400013",
        "yes",
    )
    assert_address("Flat 103 Cedar Court, 5th Lane, Sector 9", "Clock Tower")


def test_explicit_locality_correction(client):
    play(
        client,
        "Flat 10 Linden Heights, West Road, near Station, PIN 400013",
        "change locality to East Road",
        "yes",
    )
    assert_address("Flat 10 Linden Heights, East Road", "Station")


def test_pin_does_not_truncate_tamil_location(client):
    play(
        client,
        "address",
        "வீடு 12 மல்லிகை, புது தெரு",
        "சன் பேக்கரி பின்னால்",
        "பின் கோடு 400013",
        "ஆம்",
    )
    assert_address("வீடு 12 மல்லிகை, புது தெரு", "சன் பேக்கரி")


@pytest.mark.parametrize(
    "text",
    [
        "I can pay cash at the address. Flat 5 Summit, Maple Road, near Tower, 400013",
        "COD is fine. Change address to Flat 5 Summit, Maple Road, near Tower, 400013",
    ],
)
def test_cash_context_cannot_discard_address(client, text):
    play(client, text, "yes")
    assert_address("Flat 5 Summit, Maple Road", "Tower")


@pytest.mark.parametrize(
    "reply",
    [
        "Use that address for delivery please",
        "Yes send the parcel there",
        "haan wahin bhejo",
        "हाँ यहीं भेजें",
        "சரி அங்கே அனுப்புங்க",
    ],
)
def test_deictic_confirmation(client, reply):
    play(client, "House 7, Bay Lane, near Library, 400013", reply)
    assert_address("House 7, Bay Lane", "Library")


@pytest.mark.parametrize(
    "reply",
    [
        "yes, send it there if the driver calls",
        "yes but don't use that address",
        "Please use that address?",
        "yes send it to the other office",
        "no, not the address I just sent",
        "yes, use my old address",
        "yes use that address after 2 pm",
        "हाँ वहीं नहीं भेजना",
        "சரி அங்கே அனுப்ப வேண்டாம்",
        "Yes please save flat 91",
        "Yes, use PIN 400001",
        "please confirm that my old address was deleted",
    ],
)
def test_mixed_confirmation_never_executes(client, reply):
    play(client, "House 7, Bay Lane, near Library, 400013", reply)
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "text",
    [
        "also switch to prepaid",
        "or House 17",
        "and cancel my order",
        "if you deliver for free",
        "or 400001",
        "or near Metro",
        "do not save it",
    ],
)
def test_conflict_does_not_write(client, text):
    play(
        client,
        "Office 7 Cloud Nine, Beach Road, near Library, PIN 400013, " + text,
        "yes",
    )
    assert not Sandbox.calls


def test_pin_correction_keeps_street(client):
    i = play(client, "Flat 19 Cedar House", "Kings Road, next to Plaza, PIN 400099")
    assert "pincode" not in state(i)["address"]
    send(client, i, "Sorry, the PIN is 400013")
    send(client, i, "yes")
    assert_address("Flat 19 Cedar House, Kings Road", "Plaza")


def test_unknown_landmark_question_discards_proposal(client):
    play(
        client,
        "Office 4, Bay Lane, near Library, 400013",
        "Is that the correct landmark?",
        "yes",
    )
    assert not Sandbox.calls


def test_unparsed_address_turns_never_propose(client):
    i = play(client, "new address", "Building 8, Church Street", "landmark not sure")
    assert not Sandbox.calls and "proposal" not in state(i)


def test_a_pin_query_is_not_a_new_pin(client):
    i = play(
        client,
        "Flat 7, River Road, near Rainbow School, 400013",
        "Can I use 400001 instead?",
        "yes",
    )
    assert not Sandbox.calls and not state(i).get("proposal")


def test_after_complete_new_address_never_combines_old_location(client):
    i = play(
        client,
        "Office 4 Sunrise Court, Green Lane, near Hill, 400013",
        "new address: Office 11 Galaxy Plaza, Beach Road",
    )
    assert not state(i).get("proposal") and "landmark" not in state(i)["address"]
    send(client, i, "yes")
    assert not Sandbox.calls


def test_unparsed_change_never_reactivates_old_house(client):
    i = play(
        client,
        "Flat 101, East Lane, near Cafe, 400013",
        "Actually a different flat number",
    )
    assert not state(i).get("proposal")
    send(client, i, "landmark is School")
    send(client, i, "yes")
    assert not Sandbox.calls


def test_generic_message_is_not_a_locality(client):
    play(
        client,
        "address",
        "Let me get the details",
        "Flat 2 Star Plaza",
        "near Hall, PIN 400013",
        "yes",
    )
    assert_address("Flat 2 Star Plaza", "Hall")


def test_pin_revalidated_after_approval(client, monkeypatch):
    i = play(client, "Flat 23, Test Gardens, near Station, 400013")
    assert state(i)["proposal"]["action"] == "address_update"
    monkeypatch.setattr(Sandbox, "serviceable", lambda self, pin: False)
    send(client, i, "Yes, use this address for delivery")
    assert (
        not Sandbox.calls
        and not state(i).get("proposal")
        and "pincode" not in state(i)["address"]
    )


@pytest.mark.parametrize(
    "intro",
    [
        "Hello sir, can you correct my address?",
        "தம்பி, வீட்டின் முகவரியை மாற்ற வேண்டும்",
        "हेलो, पता बदलना है",
        "dost, mera address change karna hai",
    ],
)
def test_intro_never_joins_address(client, intro):
    play(client, intro, "Flat 8, Star Arcade, Lake Lane", "near Library, 400013", "yes")
    assert_address("Flat 8, Star Arcade, Lake Lane", "Library")


@pytest.mark.parametrize(
    "line",
    [
        "யூனிட் 24, அரசு வீதி",
        "फ्लैट बी 16, विकास नगर",
        "ब्लॉक के 22, राज मार्ग",
        "केबिन 23, औद्योगिक नगर",
    ],
)
def test_local_unit_retained(client, line):
    play(client, "address update", line, "near Planet Clinic, 400013", "yes")
    assert_address(line, "Planet Clinic")


@pytest.mark.parametrize(
    "msg",
    [
        "Shop 18, not 14. The PIN is 400013.",
        "Shop 18. 14 இல்லை. PIN 400013",
        "18 hai shop no. 14 nahi, PIN 400013",
    ],
)
def test_number_correction_keeps_locality(client, msg):
    play(client, "Shop 14 Pine Court, Water Lane", "near Station", msg, "yes")
    assert_address("Shop 18 Pine Court, Water Lane", "Station")


def test_dont_fold_instruction_into_address(client):
    i = play(
        client,
        "address update",
        "Please change that bit only",
        "Flat 8 Tower, North Street, 400013",
        "near Plaza",
    )
    assert state(i)["proposal"]["payload"]["line1"] == "Flat 8 Tower, North Street"


@pytest.mark.parametrize("building", ["Ocean Tower", "Central Park"])
def test_ambiguous_unit_plus_property_needs_landmark(client, building):
    i = play(client, "Flat 4, " + building + ", PIN 400013")
    assert "proposal" not in state(i)
    send(client, i, "landmark Station")
    send(client, i, "yes")
    assert_address("Flat 4, " + building, "Station")


@pytest.mark.parametrize(
    "approval",
    [
        "Yes, send it to this address",
        "yes use Office 37",
        "हाँ अब इसी पते पर भेजें",
        "Haan yahi par bhejo",
        "हाँ पता अपडेट कर दें",
        "சரி முகவரியை மாற்றுங்கள்",
        "ஆமாம் இந்த முகவரிக்கு அனுப்புங்க",
    ],
)
def test_approved_destination(client, approval):
    play(client, "Office 37, Valley Road, landmark Plaza, PIN 400013", approval)
    assert_address("Office 37, Valley Road", "Plaza")


@pytest.mark.parametrize(
    "edit",
    [
        "yes use office 3",
        "yes use Office 371",
        "yes use Office 37 but don't update it",
        "yes send to my home instead",
        "no change to Office 2",
        "yes change PIN 400001",
        "Office 37?",
        "yes, I'll check first",
    ],
)
def test_never_confuse_partial_match_and_renewed_consent(client, edit):
    play(client, "Office 37, Valley Road, landmark Plaza, PIN 400013", edit)
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "message",
    [
        "41 nahi 32 hai. Room 32, Main Street",
        "41 नहीं 32 है। Room 32, Main Street",
        "41 இல்லை 32. Room 32, Main Street",
        "not 41, 32. Room 32, Main Street",
    ],
)
def test_replacement_can_repeat_corrected_line(client, message):
    i = play(client, "Room 41, Main Street, near Plaza, 400013", message)
    assert not Sandbox.calls
    assert state(i)["proposal"]["payload"]["line1"] == "Room 32, Main Street"
    send(client, i, "yes")
    assert_address("Room 32, Main Street", "Plaza")


@pytest.mark.parametrize(
    "message",
    [
        "41 nahi 32 hai. Room 36, Main Street",
        "41 नहीं 32 है। Room 32, Ocean Street",
        "41 nahi 32 hai. Room 32, Main Street but don't change it",
        "not 41, 32. Room 32, Main Street if free",
    ],
)
def test_disputed_number_is_never_approved(client, message):
    play(client, "Room 41, Main Street, near Plaza, 400013", message, "yes")
    assert not Sandbox.calls


@pytest.mark.parametrize(
    "clue",
    [
        "Orchid Station ke side mein",
        "Orchid Station ke baju me",
        "Orchid Station के बाजू में",
    ],
)
def test_direction_before_unit_is_not_locality(client, clue):
    play(
        client, "address change", clue + ", pincode 400013", "Room 42, Park Lane", "yes"
    )
    assert_address("Room 42, Park Lane", "Orchid Station")


def test_pin_explanation_does_not_change_the_street(client):
    play(
        client,
        "Flat 18 Alpine, Cedar Road, near Mint Bank, 400099",
        "office ka pin diya tha. ghar ka PIN 400013 hai",
        "yes",
    )
    assert_address("Flat 18 Alpine, Cedar Road", "Mint Bank")


def test_question_about_served_pin_needs_actual_pin(client):
    i = play(
        client,
        "Flat 18 Alpine, Cedar Road, near Mint Bank",
        "Is 400013 an option?",
        "yes",
    )
    assert not Sandbox.calls and "proposal" not in state(i)


@pytest.mark.parametrize("city", ["मुंबई", "மும்பை", "मुंबई शहर", "Mumbai"])
def test_city_only_once(client, city):
    play(client, f"Room 81, Bridge Street, {city} 400013, near Hope Bank", "yes")
    assert_address("Room 81, Bridge Street", "Hope Bank")


def test_repeat_shared_prefix_after_unit_edit_keeps_locality(client):
    play(
        client,
        "Flat 6, Hope Court, Bay Lane, West End, near Fountain, 400013",
        "Correction, Flat 9, Hope Court",
        "yes",
    )
    assert_address("Flat 9, Hope Court, Bay Lane, West End", "Fountain")


@pytest.mark.parametrize(
    "message",
    [
        "Use Rose Clinic as my landmark instead",
        "Please put Rose Clinic as the landmark",
    ],
)
def test_landmark_before_role(client, message):
    play(client, "House 8, Sage Street, near Lake Park, PIN 400013", message, "yes")
    assert_address("House 8, Sage Street", "Rose Clinic")


@pytest.mark.parametrize(
    "message", ["I left off a digit. PIN 400013", "ஒரு எண் விடுபட்டது. பின் 400013"]
)
def test_unrelated_prose_in_pin_repair(client, message):
    play(client, "Room 19, Hope Road, near Metro, PIN 40000", message, "yes")
    assert_address("Room 19, Hope Road", "Metro")


@pytest.mark.parametrize(
    "unit,place,name",
    [
        ("அறை சி-22", "அருகில் மலர் பள்ளி உள்ளது", "மலர் பள்ளி"),
        ("கடை 15ஏ", "எதிரில் ராஜ் பூங்கா", "ராஜ் பூங்கா"),
        ("फ्लैट डी-14", "पहचान: दीप भवन", "दीप भवन"),
        ("Office 45", "close to Lunar Cafe", "Lunar Cafe"),
    ],
)
def test_location_grammar(client, unit, place, name):
    play(client, "address", f"{unit}, River Street, {place}, 400013", "yes")
    assert_address(unit + ", River Street", name)


def test_separate_request_cannot_become_locality(client):
    play(
        client,
        "Parcel iss taraf bhejna pls, Unit 9, Rose Road, near Mall, 400013",
        "yes",
    )
    assert_address("Unit 9, Rose Road", "Mall")


def test_locality_with_copula(client):
    play(client, "मकान 7, नील मार्ग, शिव नगर है, राम मंदिर के पास, 400013", "हाँ")
    assert_address("मकान 7, नील मार्ग, शिव नगर", "राम मंदिर")


def test_explicit_replacement_cannot_inherit_a_shared_prefix(client):
    play(
        client,
        "Unit 4, Tower B, Pine Lane, near Stadium, 400013",
        "new address: Unit 4, Tower B, near Library, PIN 400013",
        "yes",
    )
    assert_address("Unit 4, Tower B", "Library")


def test_redirected_landmark_cannot_confirm_old_payload(client):
    i = play(
        client,
        "Unit 9, Star Road, near Hill, PIN 400013",
        "Yes, use Sunset Park as the landmark",
    )
    assert not Sandbox.calls
    if "proposal" in state(i):
        assert state(i)["proposal"]["payload"]["landmark"] == "Sunset Park"


@pytest.mark.parametrize("street", ["Garden Lane, North End", "அன்னை மார்க், புதிய பகுதி"])
def test_street_with_pin_after_building(client, street):
    play(client, "Room 44, Iris Court", street + ", 400013", "near Library", "yes")
    assert_address("Room 44, Iris Court, " + street, "Library")


@pytest.mark.parametrize(
    "place", ["paas mein Moon School hai", "Moon School ke opposite hai"]
)
def test_hinglish_location_relations(client, place):
    play(client, "Flat 2, Beach Road, " + place + ", 400013", "yes")
    assert_address("Flat 2, Beach Road", "Moon School")


def test_unlabelled_pin_with_copula_does_not_add_a_locality(client):
    play(client, "Room 8 Orchid Court, near Cafe, 400099", "udhar 400013 hai", "yes")
    assert_address("Room 8 Orchid Court", "Cafe")


def test_introduction_with_copula_never_becomes_a_street(client):
    play(client, "नया पता बताना है, मकान 22, प्रेम नगर, स्कूल के पास, 400013", "हाँ")
    assert_address("मकान 22, प्रेम नगर", "स्कूल")


def test_description_of_missing_road_before_address():
    from address_fields import collect

    draft = {"city": "Mumbai"}
    collect(draft, "पते में रोड का नाम छूट गया है")
    assert "area" not in draft
