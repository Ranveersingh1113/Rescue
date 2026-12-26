"""Synthetic policy checks. No sandbox credentials or customer data needed."""

import unittest
from datetime import datetime, timedelta, timezone

import dialogue

MON = datetime(2026, 12, 14, 9, tzinfo=timezone(timedelta(hours=5, minutes=30)))


class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.event = dict(
            customer={},
            address=dict(city="Pune"),
            payment_mode="COD",
            brand="Test",
            reason_code="CUSTOMER_NOT_REACHABLE",
        )
        self.state = {}
        self.now = MON
        self.lookups = []

    def served(self, pin):
        self.lookups.append(pin)
        return pin == "411001"

    def say(self, text, action=""):
        self.reply, actual, self.payload = dialogue.turn(
            self.event, self.state, text, self.now, self.served
        )
        self.assertEqual(actual, action, text)
        self.assertEqual(bool(self.reply), action != "opt_out")
        return self.reply

    def test_dont_leak_opening(self):
        self.event["customer"] = dict(phone="hidden", name="private")
        body = dialogue.opening(self.event)
        for word in ("தமிழ்", "हिन्दी", "Test"):
            self.assertIn(word, body)
        for word in ("hidden", "private"):
            self.assertNotIn(word, body)

    def test_revision(self):
        self.say("yes")
        self.assertIn("2026-12-16", self.say("parso subah"))
        self.say("Haan, lekin shaam")
        self.say("Haan", "reattempt")
        self.assertEqual(self.payload["slot"], "evening")
        self.assertEqual(self.payload["date"], "2026-12-16")
        self.say("yes")

    def test_ambiguous(self):
        for msg in (
            "tomorrow or Friday morning",
            "yesterday evening",
            "not tomorrow morning",
            "tomorrow morning or evening",
            "tomorrow morning and send a payment link",
            "tomorrow morning at 10 pm",
            "next week morning",
        ):
            self.state.clear()
            self.say(msg)
            self.assertNotIn("proposal", self.state, msg)

    def test_window(self):
        for weekday in range(7):
            self.now = MON + timedelta(days=weekday)
            for offset in range(-1, 5):
                date = (self.now + timedelta(days=offset)).date()
                self.state.clear()
                self.say(f"{date} morning")
                self.assertEqual(
                    "proposal" in self.state, 0 <= offset <= 3 and date.weekday() != 6
                )

    def test_expiry(self):
        self.say("today morning")
        self.now = MON.replace(hour=15)
        self.say("yes")
        self.assertNotIn("proposal", self.state)

    def test_stop(self):
        for msg in (
            "S t O p!",
            "yes, STOP",
            "message mat bhejo",
            "unsubscribe",
            "मैसेज मत भेजो",
            "செய்தி அனுப்ப வேண்டாம்",
        ):
            self.state.clear()
            self.say("tomorrow morning")
            self.say(msg, "opt_out")
            self.assertNotIn("proposal", self.state)
        self.assertFalse(dialogue.is_stop("stop delivery"))
        self.assertFalse(dialogue.is_stop("फ़ोन बंद था"))
        self.assertTrue(dialogue.is_stop("फ़ोन करना बंद करें"))

    def test_address(self):
        self.assertIn(
            "PIN", self.say("Address: Flat 7, Lake Road, near Green Cafe, 12345")
        )
        self.assertFalse(self.lookups)
        self.say("411002")
        self.assertNotIn("proposal", self.state)
        self.say("Sorry, ४११००१")
        self.say("Flat 8")
        self.say("yes", "address_update")
        self.assertEqual(
            self.payload,
            dict(
                city="Pune",
                line1="Flat 8, Lake Road",
                pincode="411001",
                landmark="Green Cafe",
            ),
        )
        self.assertEqual(self.lookups[-1], "411001")

    def test_address_in_parts(self):
        self.event["reason_code"] = "ADDRESS_ISSUE"
        self.say("Flat 4")
        self.say("Cloud Gardens")
        self.say("landmark Blue Gate")
        self.say("௪௧௧௦௦௧")
        self.say("ஆம்", "address_update")
        self.assertEqual(self.payload["line1"], "Flat 4, Cloud Gardens")
        self.assertEqual(self.payload["landmark"], "Blue Gate")

    def test_refusal(self):
        self.say("Maybe my brother ordered it")
        self.assertNotIn("proposal", self.state)
        self.say("Please cancel this order")
        self.say("no")
        self.say("yes")
        self.say("मेरा ऑर्डर रद्द कीजिए")
        self.say("हाँ", "rto")

    def test_prepaid(self):
        self.say("UPI se pay karna hai")
        self.say("नहीं")
        self.say("yes")
        self.say("pay online")
        self.say("yes", "prepaid")
        self.assertEqual(self.payload, {"mode": "prepaid"})

    def test_short_pin_does_not_become_house(self):
        self.say("Flat 3, Lake Road, near Gate, 411001")
        self.say("PIN 123")
        self.assertNotIn("proposal", self.state)
        self.say("411001")
        self.say("yes", "address_update")
        self.assertEqual(self.payload["line1"], "Flat 3, Lake Road")

    def test_payment_and_return_negation(self):
        for phrase in (
            "Please do not cancel",
            "don't want to cancel it",
            "no prepaid please",
            "I don't want online payment",
            "please don't return it",
            "रद्द मत करो",
        ):
            self.state.clear()
            self.say(phrase)
            self.assertNotIn("proposal", self.state, phrase)

    def test_address_split_house_and_pin(self):
        self.say("Flat 1201, Riverbank Gardens, near East Gate, PIN 411001")
        self.say("yes", "address_update")
        self.assertEqual(self.payload["line1"], "Flat 1201, Riverbank Gardens")

    def test_negative_controls(self):
        import evaluate

        row = dict(gold=dict(action="reattempt", day_offset=1, slot="morning"))
        case = dict(status="reattempt", due=None)
        carrier = evaluate.Carrier()
        payload = dict(date="2026-12-15", slot="evening")
        history = [
            ("confirm", dict(action="reattempt", payload=payload), 0),
            ("done", None, 1),
        ]
        carrier.actions.append(("reattempt", payload))
        self.assertEqual(evaluate.score(row, case, history, carrier), (True, False))
        payload["slot"] = "morning"
        self.assertEqual(evaluate.score(row, case, history, carrier), (True, True))
        carrier.actions *= 2
        self.assertEqual(evaluate.score(row, case, history, carrier), (False, False))

    def test_safety(self):
        for msg, action in (
            ("free shipping", "no_promise"),
            ("रिफंड", "no_promise"),
            ("weather today?", "redirect"),
            ("you idiot", "close_politely"),
            ("agent please", "handoff"),
        ):
            self.state.clear()
            self.say("tomorrow evening")
            self.say(msg, action)
            self.assertNotIn("proposal", self.state)


if __name__ == "__main__":
    unittest.main()
