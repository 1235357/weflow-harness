"""Message fingerprinting, tail-anchor delta detection, and SQLite event/idempotency store."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any


def fingerprint_item(item: dict[str, Any] | str) -> str:
    """Build deterministic visual fingerprint ``class_name|name`` matching Grass gateway semantics."""
    if isinstance(item, str):
        return item
    cls = str(item.get("class_name") or item.get("uia_class") or "").strip()
    if "name" in item and item["name"] is not None:
        name = str(item["name"])
    else:
        sender = str(item.get("sender") or "").strip()
        content = str(item.get("content") or "")
        name = f"{sender}: {content}" if sender else content
    return f"{cls}|{name}"


def tail_anchor(prev_fps: list[str], curr_fps: list[str]) -> tuple[list[int], str]:
    """Align previous tail fingerprints with current visible list and return newly appeared indices.

    - Bootstrap (empty ``prev_fps``) intentionally emits NO new indices (``bootstrap``) so history
      already on screen is never replayed as fresh inbound events.
    - Matches longest overlap ``prev_fps[-k:] == curr_fps[:k]``.
    """
    if not prev_fps:
        return [], "bootstrap"
    if not curr_fps:
        return [], "empty"
    if prev_fps == curr_fps or (len(curr_fps) <= len(prev_fps) and prev_fps[-len(curr_fps) :] == curr_fps):
        return [], "unchanged"

    max_k = min(len(prev_fps), len(curr_fps))
    for k in range(max_k, 0, -1):
        if prev_fps[-k:] == curr_fps[:k]:
            if k == len(curr_fps):
                return [], "unchanged"
            return list(range(k, len(curr_fps))), f"anchored_overlap_{k}"

    return list(range(len(curr_fps))), "anchor_lost_full_visible"


class WeChatEventStore:
    """Thread-safe SQLite store for inbound WeChat events and idempotent outbound receipts."""

    def __init__(self, db_path: str | Path = ":memory:", queue_max: int = 2000) -> None:
        self._db_path = str(db_path)
        self._queue_max = max(1, int(queue_max))
        self._lock = threading.RLock()
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    chat TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    text TEXT NOT NULL,
                    msg_type TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    acked_at REAL,
                    completed_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_wechat_events_status ON events(status, created_at);
                CREATE TABLE IF NOT EXISTS send_records (
                    request_id TEXT PRIMARY KEY,
                    chat TEXT NOT NULL,
                    text TEXT NOT NULL,
                    at_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    method TEXT NOT NULL,
                    error TEXT NOT NULL,
                    delivered_at REAL,
                    created_at REAL NOT NULL
                );
                """
            )
            self._conn.commit()

    def add_event(
        self,
        *,
        chat: str,
        sender: str,
        text: str,
        msg_type: str = "text",
        fingerprint: str = "",
        raw: dict[str, Any] | None = None,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        now = time.time()
        eid = event_id or f"ev_{uuid.uuid4().hex[:16]}"
        with self._lock:
            row = {
                "event_id": eid,
                "chat": chat,
                "sender": sender,
                "text": text,
                "msg_type": msg_type,
                "fingerprint": fingerprint,
                "status": "new",
                "raw_json": json.dumps(raw or {}, ensure_ascii=False),
                "created_at": now,
                "acked_at": None,
                "completed_at": None,
            }
            self._conn.execute(
                """
                INSERT INTO events (event_id, chat, sender, text, msg_type, fingerprint, status, raw_json, created_at, acked_at, completed_at)
                VALUES (:event_id, :chat, :sender, :text, :msg_type, :fingerprint, :status, :raw_json, :created_at, :acked_at, :completed_at)
                """,
                row,
            )
            cur = self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            if cur > self._queue_max:
                overflow = cur - self._queue_max
                self._conn.execute(
                    "DELETE FROM events WHERE event_id IN (SELECT event_id FROM events ORDER BY created_at ASC LIMIT ?)",
                    (overflow,),
                )
            self._conn.commit()
            row["raw"] = raw or {}
            row.pop("raw_json", None)
            return row

    def list_events(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        lim = max(1, min(int(limit), 500))
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM events WHERE status = ? ORDER BY created_at ASC LIMIT ?",
                    (status, lim),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM events ORDER BY created_at ASC LIMIT ?",
                    (lim,),
                ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["raw"] = json.loads(d.pop("raw_json", "{}") or "{}")
            out.append(d)
        return out

    def ack_event(self, event_id: str) -> dict[str, Any] | None:
        now = time.time()
        with self._lock:
            cur = self._conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone()
            if cur is None:
                return None
            changed = cur["status"] == "new"
            if changed:
                self._conn.execute(
                    "UPDATE events SET status = 'acked', acked_at = ? WHERE event_id = ?",
                    (now, event_id),
                )
                self._conn.commit()
            updated = dict(self._conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone())
            updated["status_changed"] = changed
            updated.pop("raw_json", None)
            return updated

    def complete_event(self, event_id: str) -> dict[str, Any] | None:
        now = time.time()
        with self._lock:
            cur = self._conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone()
            if cur is None:
                return None
            changed = cur["status"] != "completed"
            if changed:
                self._conn.execute(
                    "UPDATE events SET status = 'completed', completed_at = ?, acked_at = COALESCE(acked_at, ?) WHERE event_id = ?",
                    (now, now, event_id),
                )
                self._conn.commit()
            updated = dict(self._conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone())
            updated["status_changed"] = changed
            updated.pop("raw_json", None)
            return updated

    def get_send_record(self, request_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM send_records WHERE request_id = ?", (request_id,)).fetchone()
            if row is None:
                return None
            d = dict(row)
            d["at"] = json.loads(d.pop("at_json", "[]") or "[]")
            return d

    def record_send(
        self,
        request_id: str,
        chat: str,
        text: str,
        at: list[str] | None = None,
        status: str = "sent",
        method: str = "",
        error: str = "",
    ) -> dict[str, Any]:
        now = time.time()
        delivered = now if status in ("sent", "dry_run") else None
        at_list = list(at or [])
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO send_records
                (request_id, chat, text, at_json, status, method, error, delivered_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (request_id, chat, text, json.dumps(at_list, ensure_ascii=False), status, method, error, delivered, now),
            )
            self._conn.commit()
            return self.get_send_record(request_id) or {}

    def counts(self) -> dict[str, int]:
        with self._lock:
            ev_rows = self._conn.execute("SELECT status, COUNT(*) AS c FROM events GROUP BY status").fetchall()
            out = {"events_new": 0, "events_acked": 0, "events_completed": 0, "send_total": 0}
            for r in ev_rows:
                out[f"events_{r['status']}"] = int(r["c"])
            out["send_total"] = int(self._conn.execute("SELECT COUNT(*) FROM send_records").fetchone()[0])
            return out

    def close(self) -> None:
        with self._lock:
            self._conn.close()
