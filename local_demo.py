"""Ephemeral localhost-only demo. Only the Guided demo button contacts the carrier sandbox."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import uvicorn
from cryptography.fernet import Fernet
from starlette.middleware.trustedhost import TrustedHostMiddleware
import app


def seed():
    day = "day after tomorrow" if app.now().weekday() == 5 else "tomorrow"
    for reason, lines in [
        ("COD_NOT_READY", ["Can I pay online?", "Yes"]),
        ("FUTURE_DELIVERY_REQUESTED", [day + " morning", "Yes"]),
        ("CUSTOMER_REFUSED", ["I need a human"]),
        ("ADDRESS_ISSUE", ["I moved to a different flat."]),
        (
            "CUSTOMER_NOT_REACHABLE",
            [
                "Kal shaam ko aana"
                if app.now().weekday() != 5
                else "Parso shaam ko aana"
            ],
        ),
    ]:
        cid = app.demo(app.Demo(reason=reason))["id"]
        for line in lines:
            app.turn(cid, line, "demo")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        os.environ.update(
            RESCUE_DB=str(Path(folder) / "demo.db"),
            RESCUE_SECRET=Fernet.generate_key().decode(),
            ENABLE_EVAL_ROUTES="false",
            ENABLE_POLLING="false",
            INTERPRETER_URL="",
            ENABLE_OUTREACH="false",
            ENABLE_DEMO="true",
        )
        os.environ.pop("IMPACT_TOKEN", None)
        app.setup()
        seed()
        app.app.add_middleware(
            TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"]
        )
        app.app.dependency_overrides[app.ops] = lambda: None
        uvicorn.run(
            app.app,
            host="127.0.0.1",
            port=int(os.getenv("DEMO_PORT", "8765")),
            access_log=False,
            proxy_headers=False,
        )
