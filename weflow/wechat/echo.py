"""Recent outbound matching and bounded history recovery for structured group events."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import hashlib
from itertools import islice
import math
from pathlib import Path
import re
import sqlite3
import time
from typing import Callable, Iterable

from .ingress import Ingress, Message, Receipt, Room, _body, _identifier


_QUOTE_TAIL = re.compile(
    r"\n[^\S\n]*(?:Quote\s+[^\n]{1,80}?(?:'s|’s|'|’)?\s+message|引用\s*[^\n]{1,80}?\s*的消息)\s*[:：]",
    re.IGNORECASE,
)
_STATES = {"queued", "sending", "sent", "failed", "unknown", "dry_run"}


def normalize_echo_body(text: str) -> str:
    """Keep the speaker's own words before a trailing citation."""
    body = _QUOTE_TAIL.split(text, maxsplit=1)[0].strip()
    body = re.sub(r"(?:\.{3}More|…更多)\s*$", "", body)
    return "".join(body.split()).lower()


def _digest(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


def _signatures(text: str) -> bytes:
    # Exact comparison for short bodies. Longer pairs compare their common
    # prefix of length min(28, len(a), len(b)). Store no outbound text.
    if len(text) < 24:
        return _digest(text)
    return b"".join(_digest(text[:n]) for n in range(24, min(28, len(text)) + 1))


def _time(value: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("Expected a nonnegative timestamp in seconds")
    return float(value)


@dataclass(frozen=True)
class Recovery:
    state: str
    pages_read: int
    anchor_id: str | None = None
    omitted: int = 0
    receipts: tuple[Receipt, ...] = ()


class EchoIngress(Ingress):
    """Opt into content-based suppression for one trusted local gateway database."""

    def __init__(self, path: str | Path, rooms: Iterable[Room], *, clock: Callable[[], float] = time.time):
        super().__init__(path, rooms)
        self.clock = clock
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ingress_outbound (
                account TEXT NOT NULL, room TEXT NOT NULL, request TEXT NOT NULL,
                body_digest BLOB NOT NULL, size INTEGER NOT NULL, signatures BLOB NOT NULL,
                status TEXT NOT NULL, updated REAL NOT NULL, PRIMARY KEY(account,request))""")
            db.execute("""CREATE INDEX IF NOT EXISTS ingress_recent
                ON ingress_outbound(account,room,updated DESC)""")

    def record_outbound(self, account_id: str, room_id: str, request_id: str, text: str,
                        status: str, *, updated_at: float | None = None) -> None:
        """Mirror an authenticated outbound observation from the sender, including direct sends."""
        self._room(account_id, room_id)
        _identifier(request_id)
        _body(text)
        if status not in _STATES:
            raise ValueError("Unsupported outbound status")
        now = _time(self.clock() if updated_at is None else updated_at)
        normalized = normalize_echo_body(text)
        digest = _digest(text)
        with self._transaction() as db:
            old = db.execute("""SELECT room,body_digest,status,updated FROM ingress_outbound
                WHERE account=? AND request=?""", (account_id, request_id)).fetchone()
            if old:
                if old[:2] != (room_id, digest):
                    raise ValueError("Conflicting outbound request")
                if now < old[3] or old[2] == status:
                    return
                if old[2] in {"sent", "dry_run", "failed"}:
                    raise ValueError("Conflicting terminal status")
                db.execute("""UPDATE ingress_outbound SET status=?,updated=?
                    WHERE account=? AND request=?""", (status, now, account_id, request_id))
            else:
                db.execute("INSERT INTO ingress_outbound VALUES (?,?,?,?,?,?,?,?)",
                           (account_id, room_id, request_id, digest, len(normalized),
                            _signatures(normalized), status, now))

    def _matches(self, db, account, room, text, window_s):
        visible = normalize_echo_body(text)
        if len(visible) < 2:
            return False
        now = _time(self.clock())
        signatures = _signatures(visible)
        rows = db.execute("""SELECT size,signatures FROM ingress_outbound
            WHERE account=? AND room=? AND status IN ('sending','sent') AND updated BETWEEN ? AND ?
            ORDER BY updated DESC, rowid DESC LIMIT 200""", (account, room, now - window_s, now))
        for size, known in rows:
            if min(size, len(visible)) < 24:
                if size == len(visible) and signatures == known:
                    return True
            else:
                offset = 32 * (min(28, size, len(visible)) - 24)
                if known[offset:offset + 32] == signatures[offset:offset + 32]:
                    return True
        return False

    def is_recent_outbound_echo(self, account_id: str, room_id: str, text: str, *,
                                window_s: float = 7200.0) -> bool:
        """A text match is a heuristic. It cannot prove who sent or received a message."""
        self._room(account_id, room_id)
        _body(text)
        with closing(sqlite3.connect(self.path)) as db:
            return self._matches(db, account_id, room_id, text, max(1.0, _time(window_s)))

    def _store(self, db, msg, decision):
        # Reuse the ingress transaction. Preserve room policy and known-identity exclusions.
        if decision in {"assistant", "worker", "unaddressed"} and self._matches(
                db, msg.account_id, msg.room_id, msg.text, 7200.0):
            decision = "outbound_echo_candidate"
        return super()._store(db, msg, decision)

    def catch_up(self, account_id: str, room_id: str, pages: Iterable[Iterable[Message]], *,
                 max_scrolls: int = 6, max_messages: int = 30,
                 manual_active: Callable[[], bool] = lambda: False) -> Recovery:
        """Newest page first, oldest message first within each page. No desktop actions."""
        if (type(max_scrolls) is not int or not 0 <= max_scrolls <= 6
                or type(max_messages) is not int or not 1 <= max_messages <= 30):
            raise ValueError("Invalid catch-up bounds")
        room = self._room(account_id, room_id)
        stream = iter(pages)
        read = 0
        first = ()
        known = {}
        signatures = set()
        ordered = []
        with closing(sqlite3.connect(self.path)) as db:
            while read <= max_scrolls:
                if manual_active() is not False:
                    return Recovery("paused", read)
                page = next(stream, None)
                if page is None:
                    break
                rows = tuple(islice(page, 501))
                read += 1
                if len(rows) > 500:
                    raise ValueError("Oversized history page")
                if not rows:
                    break
                if read == 1:
                    first = rows
                for msg in rows:
                    room.route(msg)
                    if known.setdefault(msg.message_id, msg) != msg:
                        raise ValueError("Conflicting history overlap")
                ids = tuple(msg.message_id for msg in rows)
                if len(set(ids)) != len(ids):
                    raise ValueError("Ambiguous history page")
                if ids in signatures:
                    break
                signatures.add(ids)
                overlap = set(ids).intersection(m.message_id for m in ordered)
                if overlap and list(rows[-len(overlap):]) != ordered[:len(overlap)]:
                    raise ValueError("Inconsistent history order")
                ordered[:0] = rows[:len(rows) - len(overlap)]
                if any(self._prior(db, msg) for msg in rows):
                    break

        if manual_active() is not False:
            return Recovery("paused", read)
        # Recheck after reading the supplied pages. No SQLite write lock is held during adapter I/O.
        with self._transaction() as db:
            prior = [self._prior(db, msg) for msg in ordered]
            last = max((i for i, receipt in enumerate(prior) if receipt), default=-1)
            if last < 0:
                for msg in first:
                    self._store(db, msg, "baseline")
                return Recovery("baseline" if first else "empty", read)
            tail = ordered[last + 1:]
            receipts = tuple(self._store(db, msg, room.route(msg)) for msg in tail[-max_messages:])
            return Recovery("anchored", read, ordered[last].message_id,
                            max(0, len(tail) - max_messages), receipts)
