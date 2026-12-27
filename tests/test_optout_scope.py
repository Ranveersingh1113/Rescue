import pytest

import dialogue
from tests.test_dialogue import MON


@pytest.mark.parametrize(
    "text",
    [
        "Please do not cancel my notifications",
        "Don’t stop sending me updates",
        "I don't want to unsubscribe",
        "Never discontinue my delivery alerts",
        "Please don't remove me from your messaging list",
        "Please do not quit messaging me",
        "Please do not quit reaching out",
    ],
)
def test_negated_withdrawal_keeps_contact_permission(text):
    assert not dialogue.is_stop(text)


@pytest.mark.parametrize(
    "text",
    [
        "Cancel my order but keep sending me updates",
        "Please return my parcel and continue sending notifications",
        "Keep sending me updates but cancel my order",
    ],
)
def test_mixed_request_proposes_only_the_return(text):
    state = {}
    assert dialogue.turn({}, state, text, MON, None)[1] == ""
    assert state["proposal"]["action"] == "rto"
    assert dialogue.turn({}, state, "yes", MON, None)[1] == "rto"


@pytest.mark.parametrize(
    "text",
    [
        "Don't cancel my order but stop sending me updates",
        "Cancel my order and cancel all future messages",
        "Don't unsubscribe me from email but don't text me",
        "Cancel my order, STOP",
        "Do not cancel my order but cancel my updates",
        "Quit reaching out",
    ],
)
def test_actual_withdrawal_takes_priority(text):
    state = {}
    assert dialogue.turn({}, state, text, MON, None) == ("", "opt_out", {})
    assert state == {"stopped": True}


@pytest.mark.parametrize(
    "text",
    [
        "Cancel my order if late but keep sending me updates",
        "Cancel my return request but keep sending me updates",
        "I never ordered this but I want to keep it",
    ],
)
def test_repetition_does_not_make_an_ambiguous_request_a_return(text):
    state = {}
    for _ in range(2):
        assert dialogue.turn({}, state, text, MON, None)[1] not in {"opt_out", "rto"}
        assert "proposal" not in state
