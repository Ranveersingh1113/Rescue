"""One call to a customer who did not answer the reminder.

The call rings on the customer's web page. It speaks the bot's last message and
passes the answer to the same conversation as a typed one, so every rule and the
read-back still apply. Addresses are never spoken or listened to: speech cannot
have its numbers swapped before it leaves, so the caller is sent to the chat.
"""

from datetime import datetime
from functools import lru_cache
import os
import re

from fastapi import HTTPException
import httpx

import guided

RING = 90
TYPE_IT = dict(
    en="Please type your address in the chat. For your safety we do not take it on a call.",
    hi="कृपया अपना पता चैट में लिखें। आपकी सुरक्षा के लिए हम इसे कॉल पर नहीं लेते।",
    hinglish="Apna address chat mein likhein. Aapki safety ke liye hum ise call par nahi lete.",
    ta="உங்கள் முகவரியை சாட்டில் எழுதுங்கள். பாதுகாப்பிற்காக அழைப்பில் அதைக் கேட்பதில்லை.",
)


def enabled():
    return os.getenv("ENABLE_VOICE", "").lower() in ("1", "true")


def callable_now(c, now: datetime):
    """An automatic call needs a page to ring on and a civil hour."""
    return enabled() and c["mode"] in ("sandbox", "demo") and 9 <= now.hour < 21


def hosted():
    return bool(os.getenv("VOICE_URL") and os.getenv("INTERPRETER_KEY"))


def ring(c, at):
    c.update(call="ringing", due=at + RING)


def view(c, now):
    """What the customer's page needs to ring, speak and listen."""
    state = c.get("call")
    if state not in ("ringing", "live"):
        return None
    over = c["status"] != "waiting" or c["owner"] != "bot"
    if state == "ringing":
        return None if over else dict(state=state)
    lang = guided.language(c)
    proposal = c["state"].get("proposal") or {}
    guide = guided.guide(c, now) or {}
    private = (
        guide.get("address") is not None
        or proposal.get("action") == "address_update"
        or c["status"] == "address_update"
        or "address" in c["state"]
    )
    last = next(m["text"] for m in reversed(c["messages"]) if m["role"] != "customer")
    # The weekday is spoken. The date in brackets is for reading.
    say = TYPE_IT[lang] if private else re.sub(r"\s*\(20\d\d-\d\d-\d\d\)", "", last)
    return dict(
        state=state,
        say=say,
        lang=lang,
        over=over,
        listen=not over and not private and hosted(),
    )


def _call(path, **kwargs):
    if not hosted():
        raise HTTPException(404)
    try:
        response = httpx.post(
            os.environ["VOICE_URL"] + path,
            headers={"Authorization": "Bearer " + os.environ["INTERPRETER_KEY"]},
            timeout=20,
            trust_env=False,
            **kwargs,
        )
        response.raise_for_status()
        return response
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Speech unavailable") from exc


CODES = dict(en="en", hi="hi", hinglish="hi")


@lru_cache(maxsize=64)
def speak(text, lang):
    body = dict(text=text, voice_id="eve", language=CODES.get(lang, "auto"))
    return _call("/tts", json=body).content


def listen(audio, kind, lang):
    # Tamil is recognised without a hint. The service has no code for it.
    hint = {"language": CODES[lang]} if lang in CODES else {}
    # The service tells formats apart by the file name.
    recording = ("reply." + kind.removeprefix("audio/"), audio, kind)
    result = _call("/stt", data=hint, files={"file": recording}).json()
    text = str(result.get("text") or "").strip()[:1000]
    if not text:
        raise HTTPException(422, "Nothing heard")
    return text
