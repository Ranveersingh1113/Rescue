"""Run python browser_check.py after pip install playwright and playwright install chromium."""

from datetime import timedelta
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from threading import Thread
import time

from cryptography.fernet import Fernet
from playwright.sync_api import expect, sync_playwright
import uvicorn


def exercise(browser, origin, app):
    ops = browser.new_page(
        http_credentials={"username": "ops", "password": os.environ["OPS_PASSWORD"]},
        viewport={"width": 1366, "height": 768},
    )
    ops.goto(origin)
    chat = browser.new_page(viewport={"width": 360, "height": 720})
    expect.set_options(timeout=9000)

    def new_chat():
        previous = ops.get_attribute("#customer", "href")
        ops.click("#demo")
        ops.click("#confirm")
        if previous:
            expect(ops.locator("#customer")).not_to_have_attribute("href", previous)
        expect(ops.locator("#customer")).to_be_visible()
        chat.goto(origin + ops.get_attribute("#customer", "href"))
        expect(chat.locator("#text")).to_be_visible()

    def send(page, message, *, quick=False):
        if quick:
            page.select_option("#quick", message)
            expect(page.locator("#text")).to_have_value(message)
        else:
            page.fill("#text", message)
        with page.expect_request(lambda req: req.url.endswith("/messages")) as sent:
            page.click("#send")
        assert isinstance(sent.value.post_data_json["revision"], int)
        expect(page.locator("#thread").get_by_text(message, exact=True)).to_be_visible()

    new_chat()
    expect(ops.locator("#outreach")).to_be_hidden()
    # Start typing before takeover. Polling must not silently rebase the draft.
    chat.fill("#text", "Can you check?")
    ops.click("#takeover")
    expect(ops.locator("textarea#text")).to_be_visible()
    expect(ops.locator("#quick")).to_contain_text("Only the seller")
    send(ops, "Checking your shipment now", quick=True)
    expect(ops.locator("#error")).to_be_hidden()
    ops.fill("#text", "Still there?")
    expect(chat.get_by_text("Checking your shipment now")).to_be_visible()
    chat.click("#send")
    expect(chat.locator("#error")).to_contain_text("conversation changed")
    expect(chat.locator("#text")).to_have_value("Can you check?")
    expect(chat.locator("#thread")).not_to_contain_text("Can you check?")
    chat.click("#send")
    expect(chat.get_by_text("Can you check?", exact=True)).to_be_visible()
    expect(ops.get_by_text("Can you check?", exact=True)).to_be_visible()
    ops.click("#send")
    expect(ops.locator("#error")).to_contain_text("conversation changed")
    expect(ops.locator("#text")).to_have_value("Still there?")
    expect(ops.locator("#thread")).not_to_contain_text("Still there?")
    promise = "I can give you a 50% discount."
    ops.fill("#text", promise)
    with ops.expect_response(lambda res: res.url.endswith("/messages")) as blocked:
        ops.click("#send")
    assert blocked.value.status == 422
    expect(ops.locator("#error")).to_contain_text("Message blocked")
    expect(ops.locator("#text")).to_have_value(promise)
    custom = "Which entrance should the driver use?"
    send(ops, custom)
    expect(chat.locator("#thread")).to_contain_text(custom)
    expect(chat.locator("#thread")).not_to_contain_text(promise)
    expect(ops.locator("#error")).to_be_hidden()
    ops.click("#takeover")
    expect(ops.locator("#takeover")).to_have_text("Take over")
    # The operator changed ownership. Fetch the latest revision before replying.
    chat.reload()
    day = app.now().date() + timedelta(days=1)
    if day.weekday() == 6:
        day += timedelta(days=1)
    send(chat, f"Please deliver on {day} afternoon")
    expect(chat.locator("#thread article:last-child")).to_contain_text(str(day))
    send(chat, "yes")
    expect(ops.locator("#status")).to_have_text("Reattempt")
    expect(ops.locator("#resolved")).to_have_text("1")
    expect(chat.locator("#compose")).to_be_hidden()
    stop = chat.get_by_role("button", name="Stop messages")
    stop.click()
    expect(chat.locator("#warning")).to_have_text("Messaging stopped.")
    expect(stop).to_be_hidden()
    expect(ops.locator("#status")).to_have_text("Opted out")
    new_chat()
    expect(stop).to_be_visible()
    send(chat, "STOP")
    expect(stop).to_be_hidden()
    expect(chat.locator("#warning")).to_have_text("Messaging stopped.")
    # Greeting, the withdrawal and one confirmation.
    expect(chat.locator("#thread article")).to_have_count(3)
    expect(ops.locator("#status")).to_have_text("Opted out")
    expect(ops.locator("#takeover")).to_be_hidden()
    for page in (chat, ops):
        assert page.evaluate("document.body.scrollWidth <= innerWidth")

    # Synthetic records only. Never send to the pilot or evaluation cases.
    for channel in ("pilot", "eval"):
        awb = "TEST" + channel
        event = dict(
            awb=awb,
            ndr_id=awb,
            brand="Test",
            reason_code="CUSTOMER_NOT_REACHABLE",
            customer=dict(preferred_language="hi", name="Test"),
            payment_mode="COD",
            cod_amount=500,
            address=dict(city="Mumbai"),
        )
        case = app.create("fixture", event, channel)
        address = "Flat 17, Old Bank Lane, Mumbai 400001"
        with app.db() as con:
            app.chat(case, "customer", address)
            app.save(con, case)
        ops.fill("#search", awb)
        expect(ops.locator("#awb")).to_have_text("AWB " + awb)
        expect(ops.locator("#thread")).to_contain_text(address)
        replies = ops.locator("#quick option").all_text_contents()[1:]
        assert replies and all(
            any("\u0900" <= c <= "\u097f" for c in t) for t in replies
        )
        link = ops.locator("#customer")
        if channel == "pilot":
            expect(ops.locator("#outreach")).to_have_text("Not configured")
            expect(ops.locator("#cases")).to_contain_text("Not configured")
            expect(ops.locator("#impact")).to_contain_text("Delivered rescues 0")
            expect(ops.locator("#impact")).to_contain_text("Cost per rescue —")
            detail = ops.request.get(origin + "/api/ops/" + case["id"]).json()
            assert detail["customer_id"] != case["id"]
            expect(link).to_have_attribute("href", "/chat/" + detail["customer_id"])
            expect(link).to_be_visible()
        else:
            expect(ops.locator("#outreach")).to_be_hidden()
            expect(link).to_be_hidden()
            assert link.get_attribute("href") is None

    # Exercise a complete metrics response and a late delivery on mobile.
    inbox = ops.request.get(origin + "/api/ops").json()
    inbox["metrics"].update(
        delivered_rescues=2,
        delivery_pending=1,
        rescued_pct=None,
        cost_per_rescue=None,
        cohort_rto_pct=19.3,
        ndr_rto_pct=30,
        reattempt_success_pct=75,
    )
    pilot = next(c for c in inbox["cases"] if c["channel"] == "pilot")
    pilot.update(outreach="delivered", outreach_late=True)
    ops.route(origin + "/api/ops", lambda route: route.fulfill(json=inbox))
    ops.set_viewport_size({"width": 360, "height": 720})
    ops.reload()
    expect(ops.locator("#impact")).to_be_visible()
    expect(ops.locator("#impact")).to_contain_text(
        "Delivered rescues 2 · Pending outcomes 1"
    )
    expect(ops.locator("#impact")).to_contain_text("Rescued —")
    expect(ops.locator("#impact")).to_contain_text("Cost per rescue —")
    inbox["metrics"].update(delivery_pending=0, rescued_pct=100, cost_per_rescue=2.75)
    ops.reload()
    expect(ops.locator("#impact")).to_contain_text("Rescued 100%")
    expect(ops.locator("#impact")).to_contain_text("Cost per rescue ₹2.75")
    expect(ops.locator("#impact")).to_contain_text("Cohort RTO 19.3%")
    expect(ops.locator("#impact")).to_contain_text("Reattempt success 75%")
    expect(ops.locator("#cases")).to_contain_text("Outreach · Delivered")
    expect(ops.locator("#cases")).to_contain_text("30 min")
    assert ops.evaluate("document.body.scrollWidth <= innerWidth")


def main(check=exercise):
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        os.environ.update(
            RESCUE_SECRET=Fernet.generate_key().decode(),
            OPS_PASSWORD=secrets.token_urlsafe(),
            RESCUE_DB=str(Path(folder) / "check.db"),
            ENABLE_DEMO="true",
            ENABLE_POLLING="false",
            INTERPRETER_URL="",
            ENABLE_OUTREACH="false",
            IMPACT_TOKEN="",
        )
        import app

        server = uvicorn.Server(uvicorn.Config(app.app, port=0, log_level="error"))
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Local test server did not start")
                time.sleep(0.05)
            port = server.servers[0].sockets[0].getsockname()[1]
            browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
            try:
                check(browser, f"http://127.0.0.1:{port}", app)
                if check is exercise:
                    print(
                        "PASS: policy, stale replies, takeover, resume, reattempt, STOP, "
                        "channel links, outreach and impact"
                    )
            finally:
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    main()
