"""Opt-in offline training data generation. No app inputs, file uploads or evaluation scripts."""

import argparse
import json
import re
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

MODELS = {"standard": "sarvam-105b", "conversation": "sarvam-105b-conversations"}
LANGS = {
    "en": "English",
    "hi": "Hindi in Devanagari",
    "hinglish": "colloquial Hindi mixed with English, Latin letters",
    "ta": "Tamil in Tamil script",
}
ROOT = Path.cwd()
PROMPT = """Create entirely fictional training examples for a local delivery address parser.
Language for ALL strings: {language}. Indian usage. Write natural short fragments.
Return JSON with exactly two lists, names and instructions, exactly 12 strings each.
names: bare proper names useful as address fields. Include imaginary buildings, localities, streets, shops, clinics, public places. Vary one to five words. No sentence or position relative to another place.
instructions: tricky fragments that CANNOT be copied as a bare place name. Include a fictional named place in most cases. Vary route directions, qualifiers, changed locations, nearby descriptions, uncertainty, corrections or requests. Include terse colloquial fragments. Do not make them all long.
Never include personal names, numbers, postal codes, contact details, full addresses, real entities or markdown. Use different fictional place names throughout."""


def request_body(arm, lang):
    # Only closed choices can enter a request.
    shape = {"type": "array", "items": {"type": "string"}}
    schema = {
        "type": "object",
        "properties": {"names": shape, "instructions": shape},
        "required": ["names", "instructions"],
        "additionalProperties": False,
    }
    prompt = PROMPT.format(language=LANGS[lang])
    if lang == "hinglish":
        prompt += "\nImportant: Romanized Hindi mixed with English ONLY. Type like a customer using an English keyboard. Every word MUST be spelled using only the 26 letters A through Z. Do not use Devanagari characters anywhere."
        shape["items"]["pattern"] = "^[A-Za-z ,.'!?-]+$"
    data = dict(
        model=MODELS[arm],
        messages=[dict(role="user", content=prompt)],
        max_tokens=1300,
        temperature=0.65,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "place_bank", "strict": True, "schema": schema},
        },
    )
    if arm == "standard":
        data["reasoning_effort"] = "none"
    return data


def valid(bank, lang):
    script = {"hi": r"[\u0900-\u097f]", "ta": r"[\u0b80-\u0bff]"}.get(lang, "[a-zA-Z]")
    if not isinstance(bank, dict) or set(bank) != {"names", "instructions"}:
        return False
    seen = set()
    for group in bank.values():
        if not isinstance(group, list) or len(group) != 12:
            return False
        for s in group:
            if (
                not isinstance(s, str)
                or not re.search(script, s)
                or re.search(r"\d|@|://|[<>]", s)
            ):
                return False
            if lang == "hinglish" and not s.isascii():
                return False
            seen.add(s.strip().casefold())
    return len(seen) == 24


def collect(arm, lang):
    out = ROOT / "work" / f"fiction-{arm}-{lang}.json"
    if out.exists():
        print("already saved", arm, lang)
        return
    key = dotenv_values(ROOT / ".env").get("SARVAM_API_KEY")
    if not key:
        raise SystemExit("Missing local SARVAM_API_KEY")
    started = time.perf_counter()
    try:
        resp = httpx.post(
            "https://api.sarvam.ai/v2/chat/completions",
            json=request_body(arm, lang),
            headers={"api-subscription-key": key},
            timeout=45,
            trust_env=False,
            follow_redirects=False,
        )
    except httpx.HTTPError as exc:
        raise SystemExit(type(exc).__name__) from None
    elapsed = round(time.perf_counter() - started, 3)
    print(arm, lang, resp.status_code, elapsed, flush=True)
    if not resp.is_success:
        raise SystemExit("Sarvam request failed")
    data = resp.json()
    usage = data["usage"]
    tokens = {k: usage[k] for k in ["prompt_tokens", "completion_tokens"]}
    tokens["cached_tokens"] = (usage.get("prompt_tokens_details") or {}).get(
        "cached_tokens", 0
    )
    print(tokens)
    bank = json.loads(data["choices"][0]["message"]["content"])
    if not valid(bank, lang):
        raise SystemExit("Invalid response")
    print("row counts", len(bank["names"]), len(bank["instructions"]))
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        json.dumps(
            dict(
                model=MODELS[arm],
                language=lang,
                seconds=elapsed,
                **tokens,
                examples=bank,
            ),
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        "utf8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--generate",
        action="store_true",
        required=True,
        help="Uses metered Sarvam API credits",
    )
    parser.add_argument("--arm", choices=MODELS, required=True)
    parser.add_argument("--lang", choices=LANGS, required=True)
    opts = parser.parse_args()
    collect(opts.arm, opts.lang)
