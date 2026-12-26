"""Synchronous Dellivery sandbox client. Commands and their IDs belong to the caller."""

from collections.abc import Iterator
from email.utils import parsedate_to_datetime
from hashlib import sha256
import os
from random import uniform
import re
from time import sleep, time

import httpx

from storage import db

BASE = "https://d2fx6o52qv8n2b.cloudfront.net/v1"
OPERATIONS = {
    "reattempt": ("reattempt", "REATTEMPT_SCHEDULED"),
    "address_update": ("address", "ADDRESS_UPDATED"),
    "prepaid": ("payment-mode", "PAYMENT_LINK_SENT"),
    "rto": ("rto", "RTO_CONFIRMED"),
    "opt_out": ("opt-out", "CUSTOMER_OPTED_OUT"),
}


class TmsError(Exception):
    def __init__(self, status: int):
        self.status = status
        super().__init__(f"TMS request failed ({status})")


def _retry_after(value: str) -> float:
    if re.fullmatch(r"[0-9]{1,10}", value):
        return float(value)
    try:
        return max(0, parsedate_to_datetime(value).timestamp() - time())
    except (ValueError, TypeError, OverflowError, OSError):
        return 60


def _matches(action, payload, receipt):
    if action == "reattempt":
        return receipt.get("status") == "REATTEMPT_SCHEDULED" and receipt.get(
            "next_attempt"
        ) == {"date": payload.get("date"), "slot": payload.get("slot")}
    if action == "address_update":
        address = receipt.get("address")
        return isinstance(address, dict) and all(
            k in address and address[k] == payload.get(k)
            for k in ("line1", "landmark", "city", "pincode")
        )
    if action == "prepaid":
        return receipt.get("payment_mode") == "PREPAID_PENDING"
    if action == "rto":
        return receipt.get("status") == "RTO_CONFIRMED"
    return receipt.get("opted_out") is True


def _shipment_path(awb):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", awb):
        raise TmsError(400)
    return f"/shipments/{awb}"


def _events(result):
    rows = result.get("data")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise TmsError(502)
    return [row for row in rows if row.get("status", "open") == "open"]


class TMS:
    def __init__(self, key: str):
        if not re.fullmatch(r"[!-~]{1,4096}", key):
            raise TmsError(401)
        self._auth = "Bearer " + key
        self._bucket = sha256(key.encode()).digest()
        # Longer than the carrier's one-minute window, so a burst waits its turn.
        self._budget = float(os.getenv("TMS_DEADLINE_SECONDS", "70"))

    def _reserve(self, deadline, scan):
        """Atomically count all attempts, preserving ten slots for interactive traffic."""
        while True:
            with db() as con:
                con.execute("""CREATE TABLE IF NOT EXISTS tms_requests(
                    bucket BLOB, expires REAL, scan INTEGER)""")
                now = time()
                con.execute("DELETE FROM tms_requests WHERE expires<=?", (now,))
                rows = con.execute(
                    """SELECT expires, scan FROM tms_requests
                    WHERE bucket=? ORDER BY expires""",
                    (self._bucket,),
                ).fetchall()
                # A null scan flag represents a server-directed pause.
                calls = [end for end, flag in rows if flag is not None]
                scans = [end for end, flag in rows if flag]
                ready = max((end for end, flag in rows if flag is None), default=now)
                if len(calls) >= 30:
                    ready = max(ready, calls[0])
                if scan and len(scans) >= 20:
                    ready = max(ready, scans[0])
                if ready >= deadline:
                    raise TmsError(429)
                if ready <= now:
                    con.execute(
                        "INSERT INTO tms_requests VALUES(?,?,?)",
                        (self._bucket, now + 60, scan),
                    )
                    return
            sleep(ready - now)

    def _request(
        self,
        path,
        *,
        params=None,
        payload=None,
        idem=None,
        scan=False,
        deadline=None,
        reconcile=None,
    ):
        if deadline is None:
            deadline = time() + (125 if scan else self._budget)
        headers = {"Authorization": self._auth}
        if idem is not None:
            headers["Idempotency-Key"] = idem
        method = "GET" if payload is None else "POST"
        for attempt in range(4):
            self._reserve(deadline, scan)
            try:
                response = httpx.request(
                    method,
                    BASE + path,
                    params=params,
                    json=payload,
                    headers=headers,
                    timeout=max(0.01, min(5, deadline - time())),
                )
            except httpx.RequestError:
                status = 0
            else:
                status = response.status_code
                if response.is_success:
                    try:
                        result = response.json()
                    except ValueError:
                        raise TmsError(502) from None
                    if not isinstance(result, dict):
                        raise TmsError(502)
                    return result
                if status == 429:
                    delay = _retry_after(response.headers.get("Retry-After", ""))
                    with db() as con:
                        con.execute(
                            "INSERT INTO tms_requests VALUES(?,?,NULL)",
                            (self._bucket, time() + delay),
                        )
                elif status < 500:
                    raise TmsError(status)

            backoff = min(8, uniform(0.5, 1) * 2**attempt)
            if (
                attempt == 3
                or time() + backoff >= deadline
                or (status == 429 and time() + delay >= deadline)
            ):
                raise TmsError(status)
            sleep(backoff)
            if reconcile and status != 429:
                state = reconcile(deadline)
                if state is not None:
                    return state

    def lookup(self, awb: str) -> dict | None:
        result = self._request("/ndr", params={"awb": awb, "status": "open"})
        return next((row for row in _events(result) if row.get("awb") == awb), None)

    def pages(self) -> Iterator[list[dict]]:
        page = 1
        while page is not None:
            result = self._request(
                "/ndr",
                scan=True,
                params={"status": "open", "page": page, "per_page": 50},
            )
            following = result.get("next_page")
            if following is not None and (
                type(following) is not int or following <= page
            ):
                raise TmsError(502)
            yield _events(result)
            page = following

    def shipment(self, awb: str) -> dict:
        state = self._request(_shipment_path(awb))
        if state.get("awb") != awb:
            raise TmsError(502)
        return state

    def serviceable(self, pin: str) -> bool:
        if not re.fullmatch(r"[1-9][0-9]{5}", pin):
            return False
        result = self._request(f"/pincodes/{pin}")
        if result.get("pincode") != pin or type(result.get("serviceable")) is not bool:
            raise TmsError(502)
        return result.get("valid") is True and result["serviceable"]

    def reconcile(self, awb, action, payload, deadline=None):
        path = _shipment_path(awb)
        event = OPERATIONS[action][1]
        state = self._request(path, deadline=deadline)
        history = state.get("timeline")
        if (
            state.get("awb") != awb
            or not isinstance(history, list)
            or not history
            or not isinstance(history[-1], dict)
        ):
            raise TmsError(409)
        last = history[-1].get("event")
        if last == event and _matches(action, payload, state):
            return state
        # STOP remains valid even if a different action was just applied.
        if last == "DELIVERY_FAILED" or (action == "opt_out" and last != event):
            return None
        raise TmsError(409)

    def write(self, awb: str, action: str, payload: dict, idem: str) -> dict:
        if action not in OPERATIONS or not re.fullmatch(r"[!-~]{1,256}", idem):
            raise TmsError(400)
        path = _shipment_path(awb)
        endpoint, _ = OPERATIONS[action]

        def reconcile(deadline):
            return self.reconcile(awb, action, payload, deadline)

        receipt = self._request(
            f"{path}/{endpoint}", payload=payload, idem=idem, reconcile=reconcile
        )
        if receipt.get("awb") != awb or not _matches(action, payload, receipt):
            raise TmsError(409)
        return receipt
