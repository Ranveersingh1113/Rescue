"""No external API calls. Only a generated bank is available for the experiment."""

import json
from pathlib import Path

import pytest

from experiments import sarvam_generator as generation
from experiments.sarvam_student import guard


def test_generation_cannot_interpolate_inputs(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(generation, "ROOT", tmp_path)
    monkeypatch.setattr(
        generation, "dotenv_values", lambda p: {"SARVAM_API_KEY": "dummy-only"}
    )

    class Response:
        is_success = True
        status_code = 200

        def json(self):
            data = {
                "names": [c + " Orchid Park" for c in "ABCDEFGHIJKL"],
                "instructions": ["Go uphill near " + c for c in "ABCDEFGHIJKL"],
            }
            return {
                "choices": [{"message": {"content": json.dumps(data)}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 10},
            }

    def capture(url, **opts):
        assert url == "https://api.sarvam.ai/v2/chat/completions"
        assert not opts["follow_redirects"]
        calls.append(opts["json"])
        return Response()

    monkeypatch.setattr(generation.httpx, "post", capture)
    with pytest.raises(KeyError):
        generation.request_body("standard", "untrusted user text")
    generation.collect("standard", "en")
    generation.collect("standard", "en")
    assert calls == [generation.request_body("standard", "en")]
    assert "dummy-only" not in json.dumps(calls)
    assert "dummy-only" not in (tmp_path / "work/fiction-standard-en.json").read_text()


@pytest.mark.parametrize("veto", [False, True])
def test_student_cannot_supply_or_execute_a_value(veto):
    check = guard(lambda draft: None, lambda mark: veto)
    draft = {
        "area": "Central Estate",
        "landmark": "Ivory Gate",
        "locator": "near Ivory Gate",
    }
    check(draft)
    if veto:
        assert draft == {"area": "Central Estate"}
    else:
        assert draft["landmark"] == "Ivory Gate"
    empty = {}
    check(empty)
    assert not empty


def test_existing_rejection_has_priority():
    def reject(draft):
        draft.pop("landmark")

    check = guard(
        reject, lambda mark: pytest.fail("A rejected field cannot reach the classifier")
    )
    draft = {"landmark": "ambiguous"}
    check(draft)
    assert not draft


def test_separate_banks_have_language_coverage():
    bank = json.loads(Path("experiments/sarvam_bank.json").read_text("utf8"))
    assert set(bank) == set(generation.MODELS)
    for arm, rows in bank.items():
        assert {r["language"] for r in rows} == set(generation.LANGS)
        for row in rows:
            assert row["model"] == generation.MODELS[arm]
            assert generation.valid(row["examples"], row["language"])
            for group in ("names", "instructions"):
                samples = row["examples"][group]
                assert len(set(samples)) == 12
                if row["language"] == "hinglish":
                    assert all(s.isascii() for s in samples)


def test_bad_script_and_short_batches_cannot_enter_bank():
    group = ["खाली"] * 12
    assert not generation.valid({"names": group, "instructions": group}, "hinglish")
    assert not generation.valid(
        {"names": ["Hill"], "instructions": ["past Hill"]}, "en"
    )
