"""Check ingestion against the pilot pack in a throwaway database with no external calls."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from cryptography.fernet import Fernet
import app
from storage import db, get


def check():
    path = Path(os.environ["PILOT_PACK_DIR"]) / "ndr_events.jsonl"
    records = [
        json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()
    ]
    assert len(records) == len({e["awb"] for e in records}) == 2000
    with TemporaryDirectory() as folder, patch.dict(
        os.environ,
        RESCUE_DB=str(Path(folder) / "check.db"),
        RESCUE_SECRET=Fernet.generate_key().decode(),
    ):
        app.setup()
        start = monotonic()
        for _ in range(2):
            for e in records:
                app.create("offline", e, "pilot")
            print(f"Pass complete at {monotonic()-start:.2f} seconds", flush=True)
        with db() as con:
            rows = con.execute("SELECT id FROM cases").fetchall()
            assert len(rows) == 2000
            assert all(len(get(con, row[0])["messages"]) == 1 for row in rows)
        print("Verified 2,000 incidents and one opening per case after two passes.")


if __name__ == "__main__":
    check()
