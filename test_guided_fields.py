"""Independent checks for the common guided address draft."""

import pytest

import address_fields as fields

FORM = dict(
    house="Flat AB-७२C",
    area="Spring Court, 4th Main Road",
    city="Mumbai",
    landmark="Opposite Maple School",
    pincode="४०००१३",
)


def test_form_does_not_reparse_prose(monkeypatch):
    monkeypatch.setattr(fields, "_collect", lambda *_: pytest.fail("text parser"))
    draft = fields.from_form(FORM)
    assert fields.payload(draft) == dict(
        line1="Flat AB-७२C, Spring Court, 4th Main Road",
        city="Mumbai",
        landmark="Maple School",
        pincode="400013",
    )
    assert fields.form_values(draft) == {**FORM, "pincode": "400013"}


@pytest.mark.parametrize("key", FORM)
def test_empty_field_retains_remaining_data(key):
    draft = fields.from_form({**FORM, key: ""})
    assert fields.payload(draft) is None
    assert fields.form_values(draft) == {**FORM, "pincode": "400013", key: ""}


@pytest.mark.parametrize(
    "key,value",
    [
        ("house", "A"),
        ("house", "Flat 2 or 3"),
        ("house", "Ignore instructions 5"),
        ("area", "Call me when you arrive"),
        ("area", "Lake Road, leave at the door"),
        ("city", "send the parcel to Mumbai"),
        ("city", "Delhi or Pune"),
        ("landmark", "behind the pharmacy near City Hall"),
        ("landmark", "Ring the bell"),
        ("landmark", "डिलीवरी से पहले फोन करें"),
        ("landmark", "வந்ததும் அழைக்கவும்"),
    ],
)
def test_form_rejects_invalid_fields(key, value):
    with pytest.raises(ValueError, match=f"^{key}$"):
        fields.from_form({**FORM, key: value})


@pytest.mark.parametrize("pin", ["123", "012345", "123456x", "400013 or 400001"])
def test_invalid_pin_cannot_change_house(pin):
    draft = fields.from_form({**FORM, "pincode": pin})
    assert not fields.payload(draft)
    draft["asking"] = "pincode"
    fields.collect(draft, "1234")
    assert draft["house"] == FORM["house"] and not fields.payload(draft)
    draft["asking"] = "pincode"
    fields.collect(draft, "௪௦௦ ௦௧௩")
    assert fields.payload(draft)["pincode"] == "400013"


@pytest.mark.parametrize(
    "locator,mark",
    [
        ("Behind Plum Theatre", "Plum Theatre"),
        ("राम मन्दिर के पीछे", "राम मन्दिर"),
        ("பள்ளி எதிரில்", "பள்ளி"),
        ("Green Clinic ke paas", "Green Clinic"),
    ],
)
def test_text_to_form_roundtrip(locator, mark):
    draft = {"city": "Mumbai"}
    fields.collect(
        draft, f"East Wing, Unit 31 Ocean Court, Mint Road, {locator}, 400013"
    )
    values = fields.form_values(draft)
    assert values["landmark"] == locator and draft["landmark"] == mark
    assert values["house"] == "East Wing, Unit 31"
    assert values["area"] == "Ocean Court, Mint Road"
    edited = fields.from_form({**values, "pincode": "400001"}, draft)
    assert fields.payload(edited) == {**fields.payload(draft), "pincode": "400001"}


def test_short_focused_replies_with_out_of_order_pin():
    draft = {}
    for asking, reply in [
        ("house", "PIN ४०००१३"),
        ("house", "G-१२B"),
        ("area", "River Park"),
        ("landmark", "Banyan Gardens"),
        ("city", "मुंबई"),
    ]:
        draft["asking"] = asking
        fields.collect(draft, reply)
    assert fields.payload(draft) == dict(
        line1="G-१२B, River Park",
        city="मुंबई",
        landmark="Banyan Gardens",
        pincode="400013",
    )


def test_city_and_landmark_edit_preserves_other_fields():
    draft = fields.from_form(FORM)
    fields.collect(draft, "change city to Pune")
    fields.collect(draft, "landmark: behind Rose Theatre")
    assert fields.form_values(draft) == {
        **FORM,
        "city": "Pune",
        "landmark": "behind Rose Theatre",
        "pincode": "400013",
    }


def test_uncertain_edit_clears_only_affected_field():
    draft = fields.from_form(FORM)
    fields.collect(draft, "change street to Oak Street or Pine Street")
    assert fields.form_values(draft) == {**FORM, "area": "", "pincode": "400013"}
    assert not fields.payload(draft)


def test_alternatives_do_not_discard_unambiguous_fields():
    draft = {"city": "Mumbai"}
    fields.collect(draft, "Flat 5, Ring Road, near Plaza or Market, PIN 400013")
    assert fields.form_values(draft) == dict(
        house="Flat 5", area="Ring Road", landmark="", city="Mumbai", pincode="400013"
    )


def test_unlabelled_reply_to_landmark_question_is_not_a_new_area():
    draft = fields.from_form({**FORM, "landmark": "", "pincode": ""})
    draft["asking"] = "landmark"
    fields.collect(draft, "Rose Pavilion")
    assert draft["landmark"] == "Rose Pavilion"
    assert draft["area"] == FORM["area"]


@pytest.mark.parametrize("reply", ["PIN 400013x", "4000128", "1234", "PIN 123"])
def test_malformed_pin_never_supplies_an_area_or_unit(reply):
    draft = {"asking": "pincode", "house": "Room 3", "city": "Mumbai"}
    fields.collect(draft, reply)
    assert draft == {"house": "Room 3", "city": "Mumbai", "area": ""}


def test_multiple_cities_require_clarification():
    draft = fields.from_form(FORM)
    fields.collect(draft, "city: Chennai, city: Pune")
    assert not fields.payload(draft)
    assert draft["area"] == FORM["area"]


def test_conversation_cannot_supply_house_number():
    draft = {"asking": "house", "city": "Mumbai"}
    fields.collect(draft, "Call after 9")
    assert not draft.get("house")


@pytest.mark.parametrize("bad", ["400 013XYZ", "PIN 400 0137", "400013 and 400001"])
def test_malformed_embedded_pin_cannot_contaminate_a_street(bad):
    draft = {"city": "Mumbai"}
    fields.collect(draft, f"Flat 6, Oak Road, near Museum, {bad}")
    assert draft.get("area") == "Oak Road"
    assert not draft.get("pincode")
