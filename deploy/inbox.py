"""Single-account, local reply receipts. No outbound channel or background retries."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time

# A key is meaningful only inside this service's single fixed account and project.
VALID_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
WINDOW = 24 * 3600


class Inbox:
    def __init__(self, root: Path):
        self.db = root / "inbox.sqlite3"
        if self.db.is_symlink():
            raise ValueError("Use a regular inbox database")
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS requests(
                id TEXT PRIMARY KEY, digest TEXT NOT NULL, created REAL NOT NULL,
                state TEXT NOT NULL, reply TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS by_time ON requests(created) WHERE state != 'expired'")

    def connect(self):
        return sqlite3.connect(self.db, timeout=10)

    @staticmethod
    def check(key):
        if not isinstance(key, str) or not VALID_ID.fullmatch(key):
            raise ValueError("Invalid request ID")

    @staticmethod
    def expire(db):
        # Keep the tombstone so a late retry cannot silently create new work.
        db.execute("""UPDATE requests SET state='expired', reply=NULL
                      WHERE state!='expired' AND created<=?""", (time.time() - WINDOW,))

    @staticmethod
    def view(db, key):
        row = db.execute("SELECT state,reply FROM requests WHERE id=?", (key,)).fetchone()
        if row is None:
            return 404, {"request_id": key, "state": "unknown"}
        state, reply = row
        status = {"pending": 202, "expired": 410, "unconfirmed": 502}.get(state, 200)
        result = {"request_id": key, "state": state}
        if reply is not None:
            result.update(json.loads(reply))
        return status, result

    def lookup(self, key):
        self.check(key)
        with closing(self.connect()) as db, db:
            self.expire(db)
            return self.view(db, key)

    def submit(self, payload, respond):
        if not isinstance(payload, dict) or set(payload) != {"request_id", "question"}:
            raise ValueError("Expected a request ID and question")
        key, text = payload["request_id"], payload["question"]
        self.check(key)
        if not isinstance(text, str) or not text.strip() or len(text) > 4096:
            raise ValueError("Invalid question")
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.expire(db)
            old = db.execute("SELECT digest FROM requests WHERE id=?", (key,)).fetchone()
            if old:
                if digest != old[0]:
                    return 409, {"request_id": key, "state": "conflict"}
                return self.view(db, key)
            db.execute("INSERT INTO requests VALUES(?,?,?,'pending',NULL)", (key, digest, time.time()))

        # Commit the claim before any model call. A crash can leave pending.
        # A lookup never starts another call, even after a process restart.
        try:
            result = respond(text)
            proof = result["x_weflow_harness"]
            state = "withheld" if proof["abstained"] else "ready"
            body = result["choices"][0]["message"]["content"]
            if not isinstance(body, str) or not body.strip():
                raise ValueError("Malformed model result")
            reply = json.dumps({"answer": body, "citations": proof["citations"]}, allow_nan=False)
        except Exception:
            state, reply = "unconfirmed", None
        with closing(self.connect()) as db, db:
            self.expire(db)
            db.execute("UPDATE requests SET state=?,reply=? WHERE id=? AND state='pending'", (state, reply, key))
            return self.view(db, key)
