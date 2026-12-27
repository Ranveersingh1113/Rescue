import pytest

from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
from datetime import datetime
import app
from tests.test_app import Sandbox


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ENABLE_OUTREACH", "false")
    monkeypatch.delenv("IMPACT_TOKEN", raising=False)
    monkeypatch.setenv("RESCUE_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("RESCUE_SECRET", Fernet.generate_key().decode())
    monkeypatch.setenv("ENABLE_EVAL_ROUTES", "true")
    monkeypatch.setenv("OPS_PASSWORD", "test-pass")
    monkeypatch.delenv("TMS_PILOT_KEY", raising=False)
    monkeypatch.setattr(app, "TMS", Sandbox)
    monkeypatch.setattr(app, "now", lambda: datetime(2026, 12, 14, 9, tzinfo=app.IST))
    Sandbox.calls.clear()
    Sandbox.broken = False
    with TestClient(app.app) as c:
        c.auth = ("ops", "test-pass")
        yield c


@pytest.fixture(autouse=True)
def no_live_ai(monkeypatch):
    monkeypatch.delenv("INTERPRETER_URL", raising=False)
