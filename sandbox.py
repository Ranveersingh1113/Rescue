"""Made-up failed deliveries for demos, in the carrier's own sandbox.

Each demo gets a fresh carrier account, so one visitor's STOP or rate limit never
touches another's. The pickup only learns which account to watch. It still has to
find the failure in the carrier's list, as it would for a real one.
"""

import logging
import threading
import time

import httpx

from tms import BASE, TMS, TmsError

PAGE = 50
WATCHED = {}  # Account key: (first page after the backlog, when to give up).
LOCK = threading.Lock()


def _post(path, body, key=None):
    headers = {"Authorization": "Bearer " + key} if key else {}
    for wait in (0.5, 1, 2, None):
        try:
            response = httpx.post(BASE + path, json=body, headers=headers, timeout=8)
            if response.is_success:
                return response.json()
            status = response.status_code
        except (httpx.RequestError, ValueError):
            status = 0
        if wait is None or 400 <= status < 500:
            raise TmsError(status)
        time.sleep(wait)


def fail_delivery(reason, language):
    """Ask the carrier to record one failed delivery, then watch that account."""
    with LOCK:
        if len(WATCHED) >= 20:
            raise TmsError(429)
    account = _post("/sandbox/tenants", {"name": "Rescue demo"})
    key = account["api_key"]
    # New accounts start with a large backlog. New failures are added at the end.
    start = int(account["ndr_events"]) // PAGE + 1
    body = dict(reason_code=reason, language=language, customer_name="Asha")
    awb = _post("/sandbox/ndr", body, key)["awb"]
    with LOCK:
        WATCHED[key] = start, time.time() + 120
    return awb


def poll(create, stop):
    while not stop.wait(2):
        for key, (start, expires) in list(WATCHED.items()):
            found = False
            try:
                for page in TMS(key).pages(start):
                    for event in page:
                        # The backlog can share this page. Its numbers have no S.
                        if event["awb"].startswith("DLVS"):
                            create(key, event, "sandbox")
                            found = True
            except Exception as exc:
                logging.warning("Sandbox pickup failed (%s)", type(exc).__name__)
            if found or time.time() > expires:
                with LOCK:
                    WATCHED.pop(key, None)
