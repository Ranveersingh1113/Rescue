"""Web-only presentation of the conversation. No carrier commands live here."""

from datetime import date
import secrets
from typing import Annotated
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

import address_fields
import dialogue
from language import render, WEEK, LANG
import policy
from storage import tag


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Part = Annotated[str, Field(max_length=180)]


class Address(StrictInput):
    house: Part
    area: Part
    landmark: Part
    city: Part
    pincode: str = Field(max_length=24)


class Interaction(StrictInput):
    revision: int
    token: str = Field(pattern="^[0-9a-f]{64}$")


class Tap(Interaction):
    choice: str = Field(max_length=24)


class Form(Interaction):
    address: Address


def language(c):
    return c["state"].get("lang") or dialogue.preference(c["event"]) or "en"


def review(state, lang):
    action = state["proposal"]["action"]
    p = state["proposal"]["payload"]
    if action == "address_update":
        lines = [
            p["line1"],
            p["city"] + " · PIN " + p["pincode"],
            render(lang, "landmark").capitalize()
            + " — "
            + (state["address"].get("locator") or p["landmark"]),
        ]
    else:
        lines = [dialogue.proposal_text(lang, action, p)]
    return dict(title=render(lang, "review_" + action), lines=lines)


def guide(c, now):
    if c["status"] != "waiting" or c["owner"] != "bot" or c.get("pending"):
        return None
    state, event = c["state"], c["event"]
    lang = language(c)
    allowed = policy.PROFILES.get(event["brand"], {}).get("actions", dialogue.ACTIONS)
    buttons, more = [], []
    result = dict(
        lang=lang,
        buttons=buttons,
        more=more,
        address=None,
        review=None,
        token=tag("guide", c["id"], c["revision"], state),
    )

    def add(key, label=None):
        buttons.append(dict(id=key, label=label or render(lang, "tap_" + key)))

    proposal = state.get("proposal")
    topic = state.get("clarification") or state.get("topic") or event["reason_code"]
    booking = state.get("booking")
    if proposal and dialogue.current(state, now):
        action = proposal["action"]
        if action not in allowed:
            add("agent")
            return result
        if c["messages"][-1]["text"] != render(lang, "reminder"):
            result["review"] = review(state, lang)
        add("confirm", render(lang, "tap_save") if action == "address_update" else None)
        add("change", render(lang, "tap_edit") if action == "address_update" else None)
        add("cancel")
    elif "address_update" in allowed and (
        "address" in state or booking is None and topic == "ADDRESS_ISSUE"
    ):
        result["address"] = address_fields.form_values(
            state.get("address", {"city": event.get("address", {}).get("city", "")})
        )
        add("address")
        add("agent")
    elif booking is None and topic in ("COD_NOT_READY", "redirect"):
        if "prepaid" in allowed and event.get("payment_mode", "").lower() == "cod":
            add("prepaid")
        if "reattempt" in allowed:
            add("reschedule")
        if topic == "redirect" and "address_update" in allowed:
            result["address"] = address_fields.form_values(
                {"city": event.get("address", {}).get("city", "")}
            )
            add("address")
        else:
            add("agent")
    elif booking is None and (topic == "CUSTOMER_REFUSED" or state.get("denied_order")):
        if "rto" in allowed:
            add("family")
            add("return")
        add("agent")
    elif "reattempt" in allowed:
        dates = dialogue.available(now)
        day = (booking or {}).get("date")
        if state.get("editing") and day in dates and booking.get("slot"):
            add("change_day")
            add("change_slot")
            add("cancel")
        elif day in dates and not booking.get("slot"):
            for slot in dates[day]:
                add(slot, render(lang, slot))
        else:
            for iso in dates:
                day_value = date.fromisoformat(iso)
                offset = (day_value - now.date()).days
                if offset < 2:
                    add(iso, render(lang, ("tap_today", "tap_tomorrow")[offset]))
                else:
                    name = WEEK[LANG.index(lang)].split()[day_value.weekday()]
                    more.append(dict(id=iso, label=f"{name} · {day_value:%d/%m}"))
            if more:
                add("more")
    else:
        add("agent")
    return result


def resolve(c, interaction, now):
    """Under the same case lock as typed input, recompute every eligible choice."""
    g = guide(c, now)
    if g and secrets.compare_digest(g["token"], interaction.token):
        if isinstance(interaction, Form) and g["address"] is not None:
            values = interaction.address.model_dump()
            for key, value in values.items():
                if dialogue.is_stop(value):
                    return "STOP", None, None
                if dialogue.prohibited(value):
                    raise HTTPException(422, dict(field=key))
            try:
                draft = address_fields.from_form(values, c["state"].get("address"))
            except ValueError as exc:
                raise HTTPException(422, dict(field=str(exc))) from None
            return render(g["lang"], "tap_submitted"), None, draft
        if isinstance(interaction, Tap) and interaction.choice not in {
            "more",
            "address",
        }:
            for item in g["buttons"] + g["more"]:
                if item["id"] == interaction.choice:
                    return item["label"], item["id"], None
    raise HTTPException(409, "Conversation changed. Refresh before replying.")
