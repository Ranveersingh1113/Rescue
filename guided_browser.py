"""Local Chromium checks for guided web chat. Pass --screens to save synthetic evidence."""

from datetime import datetime
import os
from pathlib import Path
import sys
from unittest.mock import patch

from playwright.sync_api import expect

import browser_check


def capture(page, name):
    for device, width, height in (("desktop", 1366, 840), ("mobile", 390, 844)):
        page.set_viewport_size(dict(width=width, height=height))
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if name == "ops" and device == "mobile":
            page.click("#cases button")
            expect(page.locator("#thread")).to_be_visible()
        elif name != "ops":
            page.locator("#thread").evaluate("box => box.scrollTop = box.scrollHeight")
            expect(page.locator("#text")).to_be_in_viewport()
            expect(page.locator("#stop")).to_be_in_viewport()
        if "--screens" in sys.argv:
            path = Path("docs/screens") / f"{name}-{device}.png"
            page.screenshot(path=path)


def exercise(browser, origin, app):
    expect.set_options(timeout=9000)
    ops = browser.new_page(
        http_credentials={"username": "ops", "password": os.environ["OPS_PASSWORD"]}
    )
    tabs = browser.new_context(viewport={"width": 360, "height": 720})
    chat, other = tabs.new_page(), tabs.new_page()
    # Pause polling to reliably exercise stale clicks before a second tab refreshes.
    other.clock.install(time=datetime(2026, 12, 21, 9, 14))
    other.clock.pause_at(datetime(2026, 12, 21, 9, 15))
    errors = []
    for page in (ops, chat, other):
        page.on("pageerror", errors.append)

    def new_chat(reason):
        case = app.demo(app.Demo(reason=reason))["id"]
        href = ops.request.get(origin + "/api/ops/" + case).json()["customer_id"]
        chat.goto(origin + "/chat/" + href)
        expect(chat.locator("#text")).to_be_visible()
        return case

    def send(page, text):
        page.fill("#text", text)
        page.click("#send")
        expect(page.locator(".mine").last).to_contain_text(text)

    def open_form(page):
        page.click("[data-choice=address]")
        expect(page.locator("#address")).to_be_visible()
        expect(page.locator("#text")).to_be_editable()

    # The same address is open in two tabs. A stale submission cannot replace the review.
    case = new_chat("ADDRESS_ISSUE")
    other.goto(chat.url)
    for page in (chat, other):
        open_form(page)
        expect(page.locator("[name=city]")).to_have_value("Mumbai")
        page.fill("[name=house]", "204B" if page is chat else "902")
        page.fill("[name=area]", "Iris Heights, Elm Road")
        page.fill("[name=landmark]", "Opposite Sunrise School")
        page.fill("[name=pincode]", "400013")
    with other.expect_response(lambda r: "/api/chat/" in r.url):
        other.clock.run_for(3100)
    expect(other.locator("[name=house]")).to_have_value("902")
    chat.click(".panel h2 button")
    open_form(chat)
    expect(chat.locator("[name=house]")).to_have_value("204B")
    capture(chat, "form")
    with chat.expect_request(lambda r: r.url.endswith("/messages")) as req:
        chat.click("#address button[type=submit]")
    data = req.value.post_data_json
    assert set(data) == {"revision", "token", "address"}
    assert data["address"]["house"] == "204B"
    expect(chat.locator(".review")).to_contain_text("204B")
    expect(chat.locator(".review")).to_contain_text("Opposite Sunrise School")
    with other.expect_response(lambda r: r.url.endswith("/messages")) as stale:
        other.click("#address button[type=submit]")
    assert stale.value.status == 409
    expect(other.locator(".review")).to_contain_text("204B")
    expect(other.locator("#thread")).not_to_contain_text("902")
    chat.reload()
    expect(chat.locator(".review")).to_contain_text("400013")
    expect(chat.locator(".replies button")).to_have_count(3)
    capture(chat, "review")
    ops.goto(origin)
    expect(ops.locator("#status")).to_have_text("Waiting")
    capture(ops, "ops")
    chat.click("[data-choice=change]")
    open_form(chat)
    expect(chat.locator("[name=area]")).to_have_value("Iris Heights, Elm Road")
    chat.fill("[name=house]", "205B")
    chat.fill("[name=area]", "Please call me on arrival")
    with chat.expect_response(lambda r: r.url.endswith("/messages")) as declined:
        chat.click("#address button[type=submit]")
    assert declined.value.status == 422
    expect(chat.locator("[name=area]")).to_have_attribute("aria-invalid", "true")
    expect(chat.locator("[name=house]")).to_have_value("205B")
    chat.fill("[name=area]", "Iris Heights, Elm Road")
    chat.click("#address button[type=submit]")
    expect(chat.locator(".review")).to_contain_text("205B")
    with other.expect_response(lambda r: r.url.endswith("/messages")) as stale:
        other.click("[data-choice=confirm]")
    assert stale.value.status == 409
    expect(other.locator(".review")).to_contain_text("205B")
    with chat.expect_request(lambda r: r.url.endswith("/messages")) as req:
        chat.locator("[data-choice=confirm]").evaluate("b => { b.click(); b.click() }")
    assert req.value.post_data_json["choice"] == "confirm"
    expect(chat.locator("#compose")).to_be_hidden()
    detail = ops.request.get(origin + "/api/ops/" + case).json()
    assert detail["status"] == "address_update"
    assert sum("Simulation confirmed" in x["text"] for x in detail["timeline"]) == 1

    new_chat("FUTURE_DELIVERY_REQUESTED")
    chat.click("[data-choice=more]")
    expect(chat.locator(".replies button")).to_have_count(3)
    expect(chat.locator("[data-choice=more]")).to_have_attribute(
        "aria-expanded", "true"
    )
    expect(chat.locator(".choices button").first).to_be_visible()
    capture(chat, "dates")
    chat.locator(".choices button").first.click()
    expect(chat.locator("[data-choice=evening]")).to_be_visible()
    send(chat, "Afternoon please")
    expect(chat.locator(".review")).to_contain_text("afternoon", ignore_case=True)
    send(chat, "yes")
    expect(chat.locator("#compose")).to_be_hidden()

    for lang, label in (("हिंदी", "मकान"), ("Hinglish", "Flat"), ("தமிழ்", "வீடு")):
        new_chat("ADDRESS_ISSUE")
        open_form(chat)
        send(chat, lang)
        open_form(chat)
        expect(chat.locator("#address")).to_contain_text(label)
        assert chat.evaluate("document.body.scrollWidth <= innerWidth")
        chat.fill("[name=house]", "C-14")
        chat.fill("[name=pincode]", "111")
        chat.click("#address button[type=submit]")
        expect(chat.locator("[name=pincode]")).to_have_attribute("aria-invalid", "true")
        expect(chat.locator("[name=house]")).to_have_value("C-14")
        chat.click("#stop")
        expect(chat.locator("#stop")).to_be_hidden()
        expect(chat.locator("#address")).to_have_count(0)
        expect(chat.locator("#compose")).to_be_hidden()
    assert not errors, errors
    print(
        "PASS: guided forms, review, concurrent tabs, refresh, dates, languages, STOP"
    )


def run(browser, origin, app):
    # Monday morning, so the date list always has four available calendar days.
    with patch.object(
        app, "now", return_value=datetime(2026, 12, 21, 9, 15, tzinfo=app.IST)
    ):
        exercise(browser, origin, app)


if __name__ == "__main__":
    browser_check.main(run)
