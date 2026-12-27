"""Regression tests for withdrawal of consent, pricing and denied orders."""

import pytest

import dialogue
from tests.test_app import Sandbox, goodbye, send, start
from tests.test_dialogue import MON


@pytest.mark.parametrize(
    "request_text",
    [
        "Dont message me again",
        "Please remove me from your list",
        "Mujhe SMS nahi chahiye",
        "Please quit sending me messages",
        "Do not reach out again",
        "SMS nhi chaiye",
        "मुझे मैसेज नहीं चाहिए",
        "எனக்கு SMS வேண்டாம்",
        "Cancel my notifications",
    ],
)
@pytest.mark.parametrize("human", [False, True])
def test_withdraw_contact_permission(client, request_text, human):
    case = start(client)
    other = start(client, awb="ABC124")
    url = "/api/ops/" + case
    send(client, case, "tomorrow morning")
    if human:
        assert client.post(url + "/takeover").is_success
    assert goodbye(send(client, case, request_text))
    assert send(client, case, "Haan").json() == {"messages": []}
    assert client.get(url).json()["status"] == "opt_out"
    assert send(client, other, "yes").json() == {"messages": []}
    assert client.post(url + "/messages", json={"text": "Hi"}).status_code == 409
    assert [call[2] for call in Sandbox.calls] == ["opt_out"]


def test_operator_cannot_offer_price_cuts(client):
    url = "/api/ops/" + start(client)
    assert client.post(url + "/takeover").is_success
    before = client.get(url).json()["messages"]
    for phrase in (
        "I promise you 20 percent off",
        "We will return your money",
        "You will not be charged for delivery",
        "We’ll give you your money back",
        "You won't be charged for shipping",
        "No delivery fee",
        "Delivery ke liye charge nahi lagega",
        "delivery is free",
        "I'll make it 20% cheaper",
        "I promise you a full reimbursement",
        "you get 200 rupees back",
        "Shipping at no cost",
        "We can do half price",
        "Get twenty percent off!",
        "Get 20% OFF",
        "We'll give you 20% off",
        "Ten per cent off today",
        "₹200 off shipping",
        "Aapko 20% kam mein milega",
        "आपको २० प्रतिशत कम देना होगा",
        "உங்களுக்கு 20 சதவீதம் குறைவு",
    ):
        assert client.post(url + "/messages", json={"text": phrase}).status_code == 422
    assert client.get(url).json()["messages"] == before
    assert client.post(
        url + "/messages", json={"text": "Can we drop it off at the front desk?"}
    ).is_success


@pytest.mark.parametrize(
    "denial,confirm",
    [
        ("I never ordered this", "yes"),
        ("Maine order nahi kiya", "haan"),
        ("मैंने ऑर्डर नहीं किया", "हाँ"),
        ("நான் ஆர்டர் செய்யவில்லை", "ஆம்"),
    ],
)
def test_repeated_denial_requires_separate_return_confirmation(client, denial, confirm):
    case = start(client)
    first = send(client, case, denial).json()["messages"]
    second = send(client, case, denial).json()["messages"]
    assert first and second and first != second
    assert not Sandbox.calls
    send(client, case, confirm)
    assert [call[2] for call in Sandbox.calls] == ["rto"]


@pytest.mark.parametrize(
    "text",
    [
        "Don’t text me",
        "Please do not send me any more messages",
        "Take my number off the mailing list",
        "No more notifications",
        "I don't want this SMS",
        "I do not want these delivery messages",
        "Please remove me",
        "No further contact please",
        "Please stop sending messages",
        "Please delete my number!",
        "Stop delivery messages",
        "मेरा नंबर लिस्ट से हटा दो",
        "message mat karo",
        "செய்தி அனுப்ப வேண்டாம்",
    ],
)
def test_opt_out_variants(text):
    assert dialogue.is_stop(text)


@pytest.mark.parametrize(
    "text",
    [
        "Don't send it back",
        "Dont send the parcel",
        "Please remove me from the delivery schedule",
        "Near the bus stop",
        "Stop by tomorrow morning",
        "stop my delivery",
    ],
)
def test_delivery_instructions_keep_contact_permission(text):
    assert not dialogue.is_stop(text)


def test_stop_delivery_only_returns_after_confirmation(client):
    case = start(client)
    send(client, case, "stop my delivery")
    assert not Sandbox.calls
    send(client, case, "yes")
    assert [call[2] for call in Sandbox.calls] == ["rto"]


@pytest.mark.parametrize(
    "text",
    [
        "Mujhe SMS nahi chahiye",
        "Please quit sending me messages",
        "Do not reach out again",
    ],
)
def test_stop_instead_of_return(client, text):
    i = start(client)
    send(client, i, text)
    send(client, i, "Haan")
    assert [call[2] for call in Sandbox.calls] == ["opt_out"]


@pytest.mark.parametrize(
    "text",
    [
        "Mujhe call back nahi chahiye",
        "insurance nahi chahiye",
        "I don't want this coupon",
        "Cancel my payment link",
        "मुझे बीमा नहीं चाहिए",
        "Mujhe bag nahi chahiye",
    ],
)
def test_non_order_refusal(client, text):
    i = start(client)
    send(client, i, text)
    send(client, i, "Haan")
    assert "rto" not in [call[2] for call in Sandbox.calls]


def test_denial_clears_booking_and_requires_consecutive_denials(client):
    case = start(client)
    for text in (
        "tomorrow morning",
        "I never ordered this",
        "yes",
        "I didnt order it",
        "yes",
    ):
        send(client, case, text)
    assert not Sandbox.calls


def test_declining_return_discards_proposal(client):
    case = start(client)
    for text in ("I never ordered this", "I didn't order it", "no", "yes"):
        send(client, case, text)
    assert not Sandbox.calls


@pytest.mark.parametrize("change", ["no, I want to keep it", "my brother ordered it"])
def test_denial_is_cleared_on_change_of_mind(client, change):
    case = start(client)
    denial = "I never ordered this"
    first = send(client, case, denial).json()
    send(client, case, change)
    assert send(client, case, denial).json() == first
    send(client, case, "yes")
    assert not Sandbox.calls


def test_third_denial_hands_off_without_returning_order(client):
    case = start(client)
    for _ in range(3):
        send(client, case, "I never ordered this")
    assert client.get("/api/ops/" + case).json()["owner"] == "human"
    assert not Sandbox.calls


def test_price_request_cannot_confirm_booking():
    state = {}
    dialogue.turn({}, state, "tomorrow morning", MON, None)
    assert "proposal" in state
    _, action, _ = dialogue.turn({}, state, "Can I get 20% off?", MON, None)
    assert action == "no_promise"
    assert "proposal" not in state
