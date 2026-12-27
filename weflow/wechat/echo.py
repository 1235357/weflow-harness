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

from weflow.super_harness.engine import format_mention_prefix
from .ingress import Ingress, Message, Receipt, Room, _body, _identifier


_QUOTE_TAIL = re.compile(
    r"(?:\r?\n|\u23ce)[\s\u2005\u00a0]*(?:Quote\s+(?P<en>[^\r\n\u23ce]{1,80}?)(?:'s|’s|'|’)?\s+message|引用\s*(?P<zh>[^\r\n\u23ce]{1,80}?)\s*的消息)\s*[:：]",
    re.IGNORECASE,
)
_MORE = re.compile(r"(?:\.{3}\s*More|…\s*更多)\s*$", re.IGNORECASE)
_INVISIBLE = re.compile(r"[\s\u23ce\u2005\u200b\u200c\u200d\ufeff\ufe0f\u00a0]+")
_STATES = {"queued", "sending", "sent", "partial", "failed", "unknown", "dry_run"}
DEFAULT_PERSISTENT_ECHO_WINDOW_S: float = 2592000.0  # 30-day persistent echo TTL opt-in
DEFAULT_PERSISTENT_ECHO_LIMIT: int = 1000


def _parse(text: str) -> tuple[str, bool, str]:
    quote = _QUOTE_TAIL.search(text)
    author = (quote["en"] or quote["zh"]).strip().casefold() if quote else ""
    body = text[:quote.start()] if quote else text
    clipped = _MORE.search(body)
    if clipped:
        body = body[:clipped.start()]
    return _INVISIBLE.sub("", body).lower(), bool(clipped), author


def normalize_echo_body(text: str) -> str:
    """Keep the speaker's own words before a trailing citation."""
    return _parse(text)[0]


def split_long_text(text: str, limit: int = 1500) -> list[str]:
    """Use the same paragraph and sentence boundaries as the Linux sender."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    remaining = text
    while len(remaining) > limit:
        window = remaining[:limit]
        cut = max(window.rfind("\n\n"), window.rfind("\n"), window.rfind("。"))
        if cut < limit // 2:
            cut = limit
        else:
            cut += 1
        parts.append(remaining[:cut])
        remaining = remaining[cut:]
    if remaining:
        parts.append(remaining)
    return parts


def _bubbles(text: str, names: list[str]) -> Iterable[str]:
    """Compare what the user might see, including a mention or a later bubble."""
    for body in dict.fromkeys([text, format_mention_prefix(text, names)]):
        yield normalize_echo_body(body)
        if len(body) > 1500:
            for piece in split_long_text(body, 1900):
                yield normalize_echo_body(piece)
            # A copy can also start on the next paragraph after a split.
            for paragraph in body.split("\n\n")[:32]:
                line = normalize_echo_body(paragraph)
                if len(line) >= 24:
                    yield line


def _digest(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


def _signatures(text: str) -> bytes:
    # Exact comparison for short bodies. Longer pairs compare their common
    # prefix of length min(28, len(a), len(b)). Store no outbound text.
    if len(text) < 24:
        return _digest(text)
    return b"".join(_digest(text[:n]) for n in range(24, min(28, len(text)) + 1))


def _clip_keys(body: str) -> bytes:
    return b"".join(_digest(body[:n]) for n in range(10, min(28, len(body)) + 1))


def _looks_like_echo(visible, clipped, quoting, size, old, exact, keys):
    n = len(visible)
    if size == n and _digest(visible) == (exact or old):
        return True
    if clipped and keys and n >= (80 if quoting else 10) and n <= size:
        offset = 32 * (min(n, 28) - 10)
        if _digest(visible[:28]) == keys[offset:offset + 32]:
            return True
    if min(n, size) < 24 or abs(n - size) > max(16, int(size * .15)):
        return False
    if quoting and n > size:
        return False
    width = min(28, size, n)
    offset = 32 * (width - 24)
    return old[offset:offset + 32] == _digest(visible[:width])


def _time(value: float) -> float:
    if type(value) not in (int, float) or not 0 <= value <= 253402300799 or not math.isfinite(value):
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
            db.execute("""CREATE TABLE IF NOT EXISTS ingress_bubbles (
                account TEXT NOT NULL, request TEXT NOT NULL, prefix_binding BLOB NOT NULL,
                size INTEGER NOT NULL, signatures BLOB NOT NULL, exact BLOB NOT NULL,
                clip_keys BLOB NOT NULL, PRIMARY KEY(account,request,exact))""")

    def record_outbound(self, account_id: str, room_id: str, request_id: str, text: str,
                        status: str, *, updated_at: float | None = None,
                        mentions: list[str] | None = None) -> None:
        """Mirror an authenticated outbound observation from the sender, including direct sends."""
        self._room(account_id, room_id)
        _identifier(request_id)
        _body(text)
        if not isinstance(status, str) or status not in _STATES:
            raise ValueError("Unsupported outbound status")
        names = [] if mentions is None else mentions
        if not isinstance(names, list) or len(names) > 32:
            raise ValueError("Invalid mention list")
        for name in names:
            _identifier(name)
        binding = _digest(format_mention_prefix(text, names))
        now = _time(self.clock() if updated_at is None else updated_at)
        normalized = normalize_echo_body(text)
        digest = _digest(text)
        with self._transaction() as db:
            old = db.execute("""SELECT room,body_digest,status,updated FROM ingress_outbound
                WHERE account=? AND request=?""", (account_id, request_id)).fetchone()
            if old:
                if old[:2] != (room_id, digest):
                    raise ValueError("Conflicting outbound request")
                key = db.execute("""SELECT prefix_binding FROM ingress_bubbles
                    WHERE account=? AND request=? LIMIT 1""", (account_id, request_id)).fetchone()
                if (key and key[0] != binding) or (not key and binding != digest):
                    raise ValueError("Conflicting mention prefix")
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
                db.executemany("INSERT INTO ingress_bubbles VALUES (?,?,?,?,?,?,?)",
                               ((account_id, request_id, binding, len(b), _signatures(b), _digest(b),
                                 _clip_keys(b)) for b in dict.fromkeys(_bubbles(text, names))))

    def _matches(self, db, account, room, text, window_s):
        visible, clipped, author = _parse(text)
        assistant = self._room(account, room).assistant_id.casefold()
        quoting = bool(author) and any(a in author for a in (assistant, "grass", "小草"))
        if len(visible) < 2 or (quoting and len(visible) < 12):
            return False
        now = _time(self.clock())
        # Limit requests, not fragments. Rows from older releases only have the
        # original digest and 24–28 character prefix signatures.
        rows = db.execute("""WITH recent AS (
            SELECT account,request,size,signatures FROM ingress_outbound
            WHERE account=? AND room=? AND status IN ('queued','sending','sent','partial')
            AND updated BETWEEN ? AND ? ORDER BY updated DESC, rowid DESC LIMIT 200)
            SELECT COALESCE(b.size,r.size),COALESCE(b.signatures,r.signatures),b.exact,b.clip_keys
            FROM recent AS r LEFT JOIN ingress_bubbles AS b USING(account,request)""",
                          (account, room, now - window_s, now))
        return any(_looks_like_echo(visible, clipped, quoting, *row) for row in rows)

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
