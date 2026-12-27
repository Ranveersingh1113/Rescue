"""Offline TMS contract tests with a fake clock and real SQLite transactions."""

import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx

from tms import TMS, TmsError


def ok(**data):
    return httpx.Response(200, json=data)


class TmsTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.db = Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.db"
        self.enterContext(
            patch.dict(os.environ, RESCUE_DB=str(self.db), TMS_DEADLINE_SECONDS="12")
        )
        self.enterContext(patch("tms.time", lambda: self.now))
        self.sleep = self.enterContext(patch("tms.sleep", side_effect=self.advance))
        self.request = self.enterContext(
            patch("tms.httpx.request", return_value=ok(awb="A"))
        )
        self.api = TMS("test-secret")

    def advance(self, seconds):
        self.now += seconds

    def test_lookup_matches_only_open_awb(self):
        event = dict(awb="A", ndr_id="N", status="open")
        self.request.return_value = ok(
            data=[dict(event, status="closed"), dict(event, awb="B")]
        )
        self.assertIsNone(self.api.lookup("A"))
        self.request.return_value = ok(data=[event])
        self.assertEqual(self.api.lookup("A"), event)
        self.assertEqual(self.request.call_args.kwargs["params"]["awb"], "A")

    def test_scan_budget_and_paging(self):
        self.request.side_effect = [
            ok(data=[{"ndr_id": str(i)}], next_page=i + 1 if i < 40 else None)
            for i in range(1, 41)
        ]
        self.assertEqual(len(list(self.api.pages())), 40)
        self.assertEqual(
            self.request.call_args.kwargs["params"],
            dict(status="open", page=40, per_page=50),
        )
        self.assertGreaterEqual(self.now, 1060)

    def test_looping_cursor(self):
        self.request.return_value = ok(data=[], next_page=1)
        with self.assertRaises(TmsError):
            list(self.api.pages())
        self.assertEqual(self.request.call_count, 1)

    def test_pin(self):
        self.assertFalse(self.api.serviceable("12345"))
        self.request.assert_not_called()
        self.request.side_effect = [
            ok(pincode="400013", valid=True, serviceable=True),
            ok(pincode="999999", valid=True, serviceable=False),
        ]
        self.assertTrue(self.api.serviceable("400013"))
        self.assertFalse(self.api.serviceable("999999"))

    def test_same_identity_after_lost_response(self):
        slot = dict(date="2026-12-24", slot="morning")
        address = dict(
            line1="Test 1", landmark="Test 2", city="Mumbai", pincode="400013"
        )
        for action, path, payload, applied in (
            (
                "reattempt",
                "reattempt",
                slot,
                dict(status="REATTEMPT_SCHEDULED", next_attempt=slot),
            ),
            ("address_update", "address", address, dict(address=address)),
            (
                "prepaid",
                "payment-mode",
                {"mode": "prepaid"},
                dict(payment_mode="PREPAID_PENDING"),
            ),
            ("rto", "rto", {"reason": "declined"}, dict(status="RTO_CONFIRMED")),
            ("opt_out", "opt-out", {}, dict(opted_out=True)),
        ):
            self.request.reset_mock()
            seen = {}

            def upstream(method, url, **kwargs):
                if method == "GET":
                    return ok(awb="A", timeline=[{"event": "DELIVERY_FAILED"}])
                self.assertTrue(url.endswith("/shipments/A/" + path))
                self.assertEqual(
                    kwargs["headers"]["Authorization"], "Bearer test-secret"
                )
                key = kwargs["headers"]["Idempotency-Key"]
                self.assertEqual(key, action + "-id")
                if key not in seen:
                    seen[key] = kwargs["json"]
                    raise httpx.ReadTimeout("lost reply")
                self.assertEqual(kwargs["json"], seen[key])
                return ok(awb="A", **applied)

            self.request.side_effect = upstream
            self.assertEqual(
                self.api.write("A", action, payload, action + "-id")["awb"], "A"
            )
            self.assertEqual(len(seen), 1)
            self.assertEqual(
                sum(call.args[0] == "POST" for call in self.request.call_args_list), 2
            )

    def test_lost_response_reconciled(self):
        self.request.side_effect = [
            httpx.ReadTimeout("timeout"),
            ok(awb="A", opted_out=True, timeline=[{"event": "CUSTOMER_OPTED_OUT"}]),
        ]
        self.assertTrue(self.api.write("A", "opt_out", {}, "id")["opted_out"])
        self.assertEqual(
            [c.args[0] for c in self.request.call_args_list], ["POST", "GET"]
        )

    def test_bad_receipt(self):
        self.request.return_value = ok(awb="A", opted_out=False)
        with self.assertRaises(TmsError) as error:
            self.api.write("A", "opt_out", {}, "id")
        self.assertEqual(error.exception.status, 409)

    def test_ambiguous_history_stops_retry(self):
        self.request.side_effect = [
            httpx.Response(503),
            ok(awb="A", status="RTO_CONFIRMED", timeline=[{"event": "RTO_CONFIRMED"}]),
        ]
        with self.assertRaises(TmsError) as error:
            self.api.write(
                "A", "reattempt", {"date": "2026-12-24", "slot": "morning"}, "id"
            )
        self.assertEqual(error.exception.status, 409)
        self.assertEqual(self.request.call_count, 2)

    def test_short_pause_counts_attempts(self):
        self.request.side_effect = [
            httpx.Response(429, headers={"Retry-After": "2"}),
            *[ok(awb="A") for _ in range(29)],
        ]
        for _ in range(29):
            self.api.shipment("A")
        self.assertGreaterEqual(self.now, 1002)
        with self.assertRaises(TmsError) as error:
            self.api.shipment("A")
        self.assertEqual(error.exception.status, 429)

    def test_backoff(self):
        self.request.side_effect = [
            httpx.Response(503),
            httpx.ReadTimeout("timeout"),
            ok(awb="A"),
        ]
        self.assertEqual(self.api.shipment("A")["awb"], "A")
        self.assertEqual(self.sleep.call_count, 2)
        self.assertTrue(1.5 <= self.now - 1000 <= 3.0)
        self.request.side_effect = httpx.ConnectError("test-secret")
        with self.assertRaises(TmsError) as error:
            self.api.shipment("A")
        self.assertEqual(error.exception.status, 0)
        self.assertNotIn("test-secret", str(error.exception))
        self.assertEqual(self.request.call_count, 7)

    def test_nonretryable(self):
        for code in (400, 401, 403, 404, 409, 422):
            self.request.reset_mock()
            self.request.return_value = httpx.Response(code, text="test-secret")
            with self.assertRaises(TmsError) as error:
                self.api.shipment("A")
            self.assertEqual(error.exception.status, code)
            self.assertNotIn("test-secret", str(error.exception))
            self.request.assert_called_once()

    def test_retry_after_shared_per_key(self):
        self.request.side_effect = [
            httpx.Response(429, headers={"Retry-After": "15"}),
            ok(awb="A"),
            ok(awb="A"),
        ]
        with self.assertRaises(TmsError) as error:
            self.api.shipment("A")
        self.assertEqual(error.exception.status, 429)
        TMS("other").shipment("A")
        self.assertEqual(self.now, 1000)
        self.advance(10)
        TMS("test-secret").shipment("A")
        self.assertGreaterEqual(self.now, 1015)

    def test_atomic_rolling_limit(self):
        def send(_):
            try:
                TMS("test-secret").shipment("A")
                return True
            except TmsError as exc:
                self.assertEqual(exc.status, 429)
                return False

        with ThreadPoolExecutor(max_workers=8) as workers:
            self.assertEqual(sum(workers.map(send, range(100))), 30)
        self.assertEqual(self.request.call_count, 30)
        self.assertNotIn(b"test-secret", self.db.read_bytes())
        self.advance(49)
        self.assertTrue(send(0))
        self.assertGreaterEqual(self.now, 1060)

    def test_reject_path_and_header_injection(self):
        for bad in ("../../sandbox", "A?x=y", "A\nX"):
            with self.assertRaises(TmsError):
                self.api.shipment(bad)
        with self.assertRaises(TmsError):
            TMS("secret\nX").lookup("A")
        self.request.assert_not_called()

    def test_restart_reconciles_before_retry(self):
        self.request.side_effect = [
            ok(awb="A", status="NDR", timeline=[{"event": "DELIVERY_FAILED"}]),
            ok(awb="A", opted_out=True, timeline=[{"event": "CUSTOMER_OPTED_OUT"}]),
            ok(awb="A", status="RTO_CONFIRMED", timeline=[{"event": "RTO_CONFIRMED"}]),
        ]
        self.assertFalse(self.api.reconcile("A", "opt_out", {}))
        self.assertTrue(self.api.reconcile("A", "opt_out", {}))
        with self.assertRaises(TmsError):
            self.api.reconcile("A", "prepaid", {})
        self.assertTrue(
            all(call.args[0] == "GET" for call in self.request.call_args_list)
        )
