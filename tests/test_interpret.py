"""The model may misread anything. These checks hold whatever it answers."""

from datetime import datetime
import json
import threading

import httpx
import pytest

import address_fields
import dialogue
import interpret

NOW = datetime(2026, 12, 14, 10)
EVENT = dict(
    reason_code="CUSTOMER_NOT_REACHABLE", payment_mode="COD", address={"city": "Pune"}
)
BLANK = dict(
    intent="unclear",
    day="none",
    slot="none",
    line1="",
    landmark="",
    city="",
    pincode="",
)
BOOK = dict(
    action="reattempt",
    payload=dict(date="2026-12-15", slot="morning", note="Customer confirmed in chat"),
)
RETURN = dict(
    action="rto",
    payload={"reason": "Customer declined delivery and confirmed return"},
)
PLACE = dict(
    line1="Flat 12, Lake View Road",
    landmark="Star Bakery",
    city="Pune",
    pincode="411014",
)


@pytest.fixture(autouse=True)
def trusted(monkeypatch):
    monkeypatch.setenv("INTERPRETER_PRIVATE", "true")


def run(text, state=None, verdict="accepts", event=EVENT, **reading):
    state = {} if state is None else state
    calls = []

    def ask(body):
        calls.append(body)
        return {**BLANK, **reading} if len(calls) == 1 else {"verdict": verdict}

    result = interpret.turn(event, state, text, NOW, lambda pin: True, "", ask)
    return result, state, calls


def waiting(offer):
    state = dict(proposal=offer, lang="en")
    if offer["action"] == "reattempt":
        state["booking"] = dict(offer["payload"])
    if offer["action"] == "address_update":
        state["address"] = dict(offer["payload"])
    if offer["action"] == "rto":
        state["explicit_return"] = True
    return state


def test_approval_needs_two_opinions():
    (_, action, payload), _, calls = run(
        "works for me", waiting(BOOK), intent="approve"
    )
    assert (action, payload) == ("reattempt", BOOK["payload"]) and len(calls) == 2
    for verdict in set(interpret.VERDICTS) - {"accepts"}:
        (_, action, _), state, _ = run(
            "works for me", waiting(BOOK), verdict, intent="approve"
        )
        assert not action and state["proposal"] == BOOK
    # The local rule is the second opinion for a plain yes.
    (_, action, _), _, calls = run("yes", waiting(BOOK), intent="approve")
    assert action == "reattempt" and len(calls) == 1


@pytest.mark.parametrize(
    "text,offer,reading",
    [
        ("yes if you call first", BOOK, {}),
        ("maybe yes", BOOK, {}),
        ("haan lekin baad", BOOK, {}),
        ("yes evening", BOOK, dict(slot="evening")),
        ("yes on thursday", BOOK, dict(day="third_day")),
        ("yes tomorrow", RETURN, dict(day="tomorrow")),
        ("yes 413", dict(action="address_update", payload=PLACE), {}),
        ("the old one, yes", dict(action="address_update", payload=PLACE), {}),
        ("will it be returned?", RETURN, {}),
    ],
)
def test_code_vetoes_a_model_approval(text, offer, reading):
    (_, action, _), _, _ = run(text, waiting(offer), intent="approve", **reading)
    assert not action


def test_no_offer_means_no_write():
    for intent in interpret.INTENTS:
        (_, action, _), _, _ = run("yes do it", {}, intent=intent)
        assert action not in dialogue.ACTIONS


def test_expired_offer_cannot_be_approved():
    state = dict(waiting(BOOK), expires=NOW.timestamp() - 1)
    (_, action, _), state, _ = run("works for me", state, intent="approve")
    assert not action and "proposal" not in state


def test_address_must_come_from_the_customer():
    text = "Flat 12, Lake View Road near Star Bakery Pune 411014"
    good = {**PLACE, "city": ""}
    (_, _, _), state, _ = run(text, intent="address", **good)
    assert state["proposal"] == dict(action="address_update", payload=PLACE)
    for key, value in [
        ("line1", "Flat 21, Lake View Road"),
        ("pincode", "411041"),
        ("landmark", "Grand Hotel"),
        ("landmark", "Pune 411014"),
    ]:
        _, state, _ = run(text, intent="address", **{**good, key: value})
        assert "proposal" not in state


def test_pin_survives_script_suffixes():
    for tail in ("।", "க்கு", "ல", "."):
        text = f"Flat 12, Lake View Road near Star Bakery Pune 411014{tail}"
        _, state, _ = run(text, intent="address", **{**PLACE, "city": ""})
        assert state["proposal"]["payload"]["pincode"] == "411014"


def test_respelling_is_undone():
    text = "14 sadanand residency pune 411014 side mein hanuman tekdi"
    _, state, _ = run(
        text,
        intent="address",
        line1="14 Sadanaand Residency",
        landmark="Hanuman Tekdi",
        pincode="411014",
    )
    assert state["proposal"]["payload"]["line1"] == "14 sadanand Residency"


def test_disagreement_about_time_asks_instead():
    _, state, _ = run(
        "tomorrow evening", intent="schedule", day="tomorrow", slot="afternoon"
    )
    assert "proposal" not in state and state["booking"] == {"date": "2026-12-15"}
    _, state, _ = run(
        "tomorrow evening", intent="schedule", day="third_day", slot="evening"
    )
    assert "proposal" not in state and state["booking"] == {"slot": "evening"}


def test_label_keeps_the_customer_script():
    text = "फ्लैट 24, Mor Apartments, पतंग कैफे के सामने, 411014"
    _, state, _ = run(
        text,
        intent="address",
        line1="Flat 24, Mor Apartments, पतंग कैफे के सामने",
        landmark="पतंग कैफे",
        pincode="411014",
    )
    assert state["proposal"]["payload"]["line1"] == "फ्लैट 24, Mor Apartments"


def test_stop_and_bad_answers():
    (reply, action, _), state, _ = run("leave me alone", intent="stop_contact")
    assert (reply, action, state["stopped"]) == ("", "opt_out", True)
    for bad in (None, [], {}, {**BLANK, "intent": "refund"}, {**BLANK, "line1": 3}):
        state = waiting(BOOK)
        got = interpret.turn(EVENT, state, "ok", NOW, bool, "", lambda _: bad)
        assert got is None and state == waiting(BOOK)


def test_added_withdrawals():
    for text in ("Opt me out", "No further messages", "செய்தி அனுப்புவதை நிறுத்துங்க"):
        assert dialogue.is_stop(text)
    assert not dialogue.is_stop("Please don't opt me out")
    assert not dialogue.is_stop("no further delay please")


@pytest.mark.parametrize(
    "text,hidden,kept",
    [
        ("Flat 12B, Hill Road, Pune 411014", ["12", "411014"], []),
        ("मकान नंबर १२, 400013க்கு", ["12", "१२", "400013"], []),
        ("call 98765 43210 or +919876543210", ["98765", "43210", "9198"], []),
        ("at 12 Hill Road, Pune 411014", ["12", "411014"], []),
        ("by 6 tomorrow", [], ["by 6"]),
        ("16 December, 5 se 7 baje", [], ["16 December", "5 se 7 baje"]),
        ("शाम 5 बजे, मकान 12", ["12"], ["5 बजे"]),
        ("1 2 3 4 5 6 7 8 9 0", [], []),
    ],
)
def test_numbers_are_swapped_and_restored(text, hidden, kept):
    sent = []

    def ask(body):
        data = json.loads(body["messages"][1]["content"])
        sent.append(data)
        return dict(line1=data["message"], intent="address")

    data = dict(message=text, draft=dict(line1=text), days={"today": "Monday 14"})
    back = interpret.disguised(ask)(interpret.form("", data, {}))
    assert back["line1"] == dialogue.clean(text)
    assert sent[0]["days"] == data["days"]
    assert sent[0]["draft"]["line1"] == sent[0]["message"]
    assert not any(h in sent[0]["message"] for h in hidden)
    assert all(k in sent[0]["message"] for k in kept)


def test_third_party_never_sees_an_address(monkeypatch):
    monkeypatch.delenv("INTERPRETER_PRIVATE")

    def refuse(body):
        raise AssertionError("sent")

    issue = {**EVENT, "reason_code": "ADDRESS_ISSUE"}
    for event, state, text, asked in [
        (EVENT, {}, "Flat 12 Lake View Road", ""),
        (EVENT, {}, "near Star Bakery", ""),
        (EVENT, {}, "call me on 98765 43210", ""),
        (EVENT, {}, "मकान नंबर १२", ""),
        (issue, {}, "hello", ""),
        (EVENT, dict(address=PLACE), "ok", ""),
        (EVENT, {}, "ok", "Is 14 Hill Road, 411014 right?"),
    ]:
        got = interpret.turn(event, state, text, NOW, bool, asked, refuse)
        assert got is None
    asked = "Shall I book Tuesday (2026-12-15), morning? Reply yes to confirm."
    assert interpret.shareable(EVENT, {}, "ok", asked)
    # The rest still goes, without the city on file.
    _, _, calls = run("bring it tomorrow", intent="schedule", day="tomorrow")
    assert "Pune" not in calls[0]["messages"][1]["content"]


@pytest.mark.parametrize(
    "line",
    [
        "Flat 12, Lake View Road",
        "House 83 on Chutki Path",
        "Shankh Residency, flat 176",
        "फ्लैट 24, Mor Apartments",
        "47, வெண்பிறை மாடி வீடு",
    ],
)
def test_saved_line_opens_in_the_edit_form(line):
    form = address_fields.form_values({**PLACE, "line1": line})
    assert form["house"] and form["landmark"] == "Star Bakery"
    kept = " ".join(str(v) for v in form.values())
    assert all(word.strip(",") in kept for word in line.split())


NOW = datetime(2026, 12, 14, 9)
CASE = dict(
    customer={},
    reason_code="CUSTOMER_NOT_REACHABLE",
    payment_mode="COD",
    address={"city": "Pune"},
)


@pytest.mark.parametrize(
    "text,action",
    [
        ("tomorrow evening", "reattempt"),
        ("Flat 12, Hill Road, near Star Bakery, Pune 411014", "address_update"),
        ("I want to pay online", "prepaid"),
    ],
)
def test_rules_settle_plain_messages(text, action):
    state = {}
    assert interpret.local(CASE, state, text, NOW, lambda pin: True)
    assert state["proposal"]["action"] == action


@pytest.mark.parametrize(
    "text",
    [
        "kal busy hai isliye uske next day evening slot de do please",
        "blorp the thing maybe",
        "கதவு எண் 21 மயில் தெரு, பக்கத்துல ரோஜா பேக்கரி இருக்கு, சென்னை 600042",
    ],
)
def test_unsure_rules_leave_the_state_for_the_model(text):
    state = {"lang": "en"}
    assert interpret.local(CASE, state, text, NOW, lambda pin: True) is None
    assert state == {"lang": "en"}


def test_plain_messages_are_never_sent(client, monkeypatch):
    from tests.test_app import Sandbox, send, start

    monkeypatch.setenv("INTERPRETER_URL", "https://model.invalid")
    monkeypatch.setenv("INTERPRETER_PRIVATE", "true")
    monkeypatch.setattr(
        interpret.httpx, "post", lambda *a, **kw: pytest.fail("Message was sent")
    )
    i = start(client)
    send(client, i, "tomorrow evening")
    send(client, i, "yes")
    assert [c[2] for c in Sandbox.calls] == ["reattempt"]


@pytest.mark.parametrize(
    "text",
    [
        "evening tmrw only. not before 5, mornings are useless for me",
        "कल सुबह मंदिर जाना है, रामपुर चौक तक कौन सी बस जाती है कोई बता दे",
        "worst company ever, useless people",
        "will you give me a discount",
        "இன்னைக்கு மாலை மழை வருமா?",
    ],
)
def test_tone_money_and_stories_go_to_the_model(text):
    assert interpret.local(CASE, {}, text, NOW, lambda pin: True) is None


@pytest.mark.parametrize("reply", ["bilkul theek, confirm hai", "jo likha hai wahi"])
def test_rules_never_read_a_shown_address_again(reply):
    line = "ghar number 22 sunrise street"
    fields = dict(line1=line, landmark="hawa mahal", city="Jaipur", pincode="302017")
    state = dict(lang="hinglish", address=dict(fields))
    dialogue.propose(state, "address_update", **fields)
    before = json.loads(json.dumps(state))
    result = interpret.local(CASE, state, reply, NOW, lambda pin: True)
    assert result is None and state == before


@pytest.mark.parametrize(
    "line",
    ["रूम 3सी, नदीया हाउस", "ghar number 22, sunrise street", "வாசல் 5/9, கமல் தெரு"],
)
def test_unit_labels_survive_a_split(line):
    assert (
        dialogue.address_fields.line1(dialogue.address_fields.split(dict(line1=line)))
        == line
    )


def test_rules_keep_a_request_that_sounds_rude():
    state = {}
    text = "evening tmrw only, mornings are useless for me"
    dialogue.turn(CASE, state, text, NOW, lambda pin: True)
    assert state["proposal"]["payload"]["date"] == "2026-12-15"
    _, action, _ = dialogue.turn(
        CASE, {}, "call chhoot gayi thi", NOW, lambda pin: True
    )
    assert action != "no_promise"


def test_a_return_request_with_a_full_address_is_not_a_return():
    text = "parcel vapas bhej do unit 3A Mango Court 600042 landmark Fish Market"
    state = {}
    run(text, state, intent="return_parcel")
    assert (state.get("proposal") or {}).get("action") != "rto"
    state = {}
    run("parcel vapas bhej do", state, intent="return_parcel")
    assert state["proposal"]["action"] == "rto"


def test_a_busy_model_is_waited_for(monkeypatch):
    slot = threading.BoundedSemaphore(1)
    monkeypatch.setattr(interpret, "CAPACITY", slot)
    monkeypatch.setenv("INTERPRETER_URL", "http://model.test")
    reply = httpx.Response(
        200,
        json={"choices": [{"message": {"content": '{"ok": 1}'}}]},
        request=httpx.Request("POST", "http://model.test"),
    )
    monkeypatch.setattr(interpret.httpx, "post", lambda *a, **k: reply)
    slot.acquire()
    threading.Timer(0.2, slot.release).start()
    assert interpret.ask({}) == {"ok": 1}
