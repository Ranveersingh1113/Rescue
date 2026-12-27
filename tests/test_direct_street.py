"""No paid requests or private customer data in these tests."""

import json

import pytest
from experiments import direct_street as direct


def test_fixture_and_blind_inputs():
    rows = direct.fixture()
    assert len(rows) == 48
    turns, allowed = direct.scripts(
        "en|address|place|hidden_truth|first|second|?area=hint|+approve"
    )
    assert turns == ("first", "second")
    request = direct.body("standard", turns, allowed)
    assert json.loads(request["messages"][1]["content"]) == ["first", "second"]
    assert all(
        k not in json.dumps(request) for k in ("hidden_truth", "hint", "approve")
    )
    with pytest.raises(ValueError):
        direct.body("standard", ["unknown"], allowed)


@pytest.mark.parametrize(
    "raw", ["stop", "a@example.com", "12345 67890", "https://example.test"]
)
def test_sensitive_or_stop_blocked_even_if_listed(raw):
    with pytest.raises(ValueError):
        direct.body("conversation", [raw], {raw})


@pytest.mark.parametrize(
    "line",
    [
        "",
        "House 4, River Road",
        "House 3, Palace Street",
        "House 3, Old Road",
        "House 3, Blue Gate",
        "House 3, Mumbai",
        "House 3, River Road, 400013",
        "House 3, River Road 8",
        "3, River Road",
    ],
)
def test_refinement_rejections_do_not_mutate_draft(line):
    draft = dict(
        house="House 3",
        area="River Road",
        city="Mumbai",
        landmark="Blue Gate",
        pincode="400013",
    )
    before = draft.copy()
    assert not direct.accept_line(
        draft, line, ["Old Road", "House 3, River Road 8, Blue Gate, Mumbai 400013"]
    )
    assert draft == before


def test_refinement_can_repair_boundary_only():
    draft = dict(
        house="House 3",
        area="River Road Blue Gate",
        city="Mumbai",
        landmark="Blue Gate",
        pincode="400013",
    )
    assert direct.accept_line(
        draft, "HOUSE 3, River Road", ["House 3, River Road Blue Gate"]
    )
    assert draft == dict(
        house="House 3",
        area="River Road",
        city="Mumbai",
        landmark="Blue Gate",
        pincode="400013",
    )


def test_replay_cannot_send_to_provider():
    model = direct.Predictions("standard")
    model.records.clear()
    with pytest.raises(RuntimeError, match="Replay cache incomplete"):
        model.get(0, ("yes",))


def test_disallow_model_actions():
    with pytest.raises(ValueError):
        direct.decode(
            {
                "choices": [
                    {
                        "message": {"content": '{"line1":"Flat 7","action":"confirm"}'},
                        "finish_reason": "stop",
                    }
                ]
            }
        )
