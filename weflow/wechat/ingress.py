"""Durable intake of authenticated, structured group text. No desktop or network I/O."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Iterable
from uuid import uuid4


_NOTICE = re.compile(
    r"请注意隐私安全|与群里其他人都不是朋友关系|非好友关系|邀请.{1,48}加入了?群聊"
    r"|通过扫描.{1,48}二维码加入群聊|撤回了一条消息|修改群名为|拍了拍|移出了群聊"
    r"|开启了朋友验证|你已成为新群主|群聊已解散|invited .{1,512} to the group chat"
    r"|joined the group chat|recalled a message|changed the group name to|is not a friend",
    re.IGNORECASE,
)


def is_system_notice(text: str) -> bool:
    """Conservative fallback for bridges that label client banners as text."""
    return bool(_NOTICE.search(text))


def _identifier(value: object) -> None:
    if (not isinstance(value, str) or not 0 < len(value) <= 512
            or value.strip() != value or not value.isprintable()
            or value.casefold() in {"unknown", "group", "linux-atspi-unknown"}
            or value.casefold().startswith(("member:", "unattributed:", "wx_dm:", "a11y-content-"))):
        raise ValueError("A stable channel identifier is required")


def _body(text: str) -> None:
    if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > 65536:
        raise ValueError("Expected nonempty group text of at most 64 KiB")


@dataclass(frozen=True)
class Message:
    """Adapter-verified IDs. An absent addressee leaves the assistant silent."""
    account_id: str
    room_id: str
    message_id: str
    sender_id: str | None
    text: str
    addressee_id: str | None = None
    kind: str = "text"

    def __post_init__(self):
        if self.kind not in ("text", "notice"):
            raise ValueError("Only group text and system notices are supported")
        for field in (self.account_id, self.room_id, self.message_id):
            _identifier(field)
        if self.kind == "text" or self.sender_id is not None:
            _identifier(self.sender_id)
        if self.addressee_id is not None:
            _identifier(self.addressee_id)
        _body(self.text)

    def digest(self) -> bytes:
        # A change in routing metadata on replay is also a conflict.
        payload = json.dumps([self.sender_id, self.kind, self.text, self.addressee_id], ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).digest()


@dataclass(frozen=True)
class Room:
    """Trusted local configuration. Never populate this from message contents."""
    account_id: str
    room_id: str
    assistant_id: str
    internal: bool = False
    worker_id: str | None = None

    def __post_init__(self):
        for field in (self.account_id, self.room_id, self.assistant_id):
            _identifier(field)
        if type(self.internal) is not bool:
            raise ValueError("internal must be a boolean")
        if self.worker_id is not None:
            _identifier(self.worker_id)
            if self.worker_id == self.assistant_id:
                raise ValueError("Worker and assistant must have distinct identities")

    def route(self, msg: Message) -> str:
        if not isinstance(msg, Message):
            raise TypeError("Expected a validated Message")
        if (msg.account_id, msg.room_id) != (self.account_id, self.room_id):
            raise PermissionError("Message is outside the configured room")
        if msg.kind == "notice" or is_system_notice(msg.text):
            return "system_notice"
        if msg.sender_id in (self.account_id, self.assistant_id, self.worker_id):
            return "echo"
        if msg.addressee_id == self.assistant_id:
            return "assistant"
        if msg.addressee_id is None:
            return "unaddressed"
        if msg.addressee_id == self.worker_id:
            return "worker" if self.internal else "worker_denied"
        return "other_recipient"


@dataclass(frozen=True)
class Receipt:
    message_id: str
    event_id: str | None
    decision: str
    duplicate: bool = False


@dataclass(frozen=True)
class Window:
    """All observations in screen order, including silent and previously seen rows."""
    anchor_id: str | None
    receipts: tuple[Receipt, ...]


@dataclass(frozen=True)
class Event:
    event_id: str
    route: str
    message: Message


class Ingress:
    """One local SQLite inbox. Each operation has its own connection and transaction."""

    def __init__(self, path: str | Path, rooms: Iterable[Room]):
        self.path = Path(path).absolute()
        if self.path.name == ":memory:" or self.path.is_symlink():
            raise ValueError("Use a persistent database in a trusted directory")
        self._rooms = {}
        for room in rooms:
            key = (room.account_id, room.room_id)
            if key in self._rooms:
                raise ValueError("Duplicate room configuration")
            self._rooms[key] = room
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ingress_events (
                seq INTEGER PRIMARY KEY, account TEXT NOT NULL, room TEXT NOT NULL,
                message TEXT NOT NULL, digest BLOB NOT NULL, decision TEXT NOT NULL,
                event TEXT UNIQUE, sender TEXT, recipient TEXT, body TEXT,
                UNIQUE(account, room, message))""")
            db.execute("""CREATE INDEX IF NOT EXISTS ingress_pending
                ON ingress_events(account,room,seq) WHERE body IS NOT NULL""")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _room(self, account: str, room: str) -> Room:
        policy = self._rooms.get((account, room))
        if policy is None:
            raise PermissionError("Unregistered account or room")
        return policy

    @staticmethod
    def _prior(db, msg):
        old = db.execute("""SELECT digest,decision,event FROM ingress_events
                           WHERE account=? AND room=? AND message=?""",
                         (msg.account_id, msg.room_id, msg.message_id)).fetchone()
        if old is None:
            return None
        if old[0] != msg.digest():
            raise ValueError("Conflicting message replay")
        return Receipt(msg.message_id, old[2], old[1], duplicate=True)

    @staticmethod
    def _store(db, msg, decision):
        event = uuid4().hex if decision in ("assistant", "worker") else None
        # Silent observations contribute to recovery without retaining their text.
        content = (msg.sender_id, msg.addressee_id, msg.text) if event else (None, None, None)
        db.execute("""INSERT INTO ingress_events
            (account,room,message,digest,decision,event,sender,recipient,body)
            VALUES(?,?,?,?,?,?,?,?,?)""",
                   (msg.account_id, msg.room_id, msg.message_id, msg.digest(), decision, event, *content))
        return Receipt(msg.message_id, event, decision)

    def ingest(self, message: Message) -> Receipt:
        """Accept one incoming callback. A duplicate returns the original decision."""
        if not isinstance(message, Message):
            raise TypeError("Expected a validated Message")
        policy = self._room(message.account_id, message.room_id)
        with self._transaction() as db:
            return self._prior(db, message) or self._store(db, message, policy.route(message))

    def observe(self, account_id: str, room_id: str, visible: Iterable[Message]) -> Window:
        """Inspect an oldest-first snapshot. Without an anchor only establish a baseline."""
        policy = self._room(account_id, room_id)
        rows = tuple(visible)
        decisions = [policy.route(msg) for msg in rows]
        if len({row.message_id for row in rows}) != len(rows):
            raise ValueError("Ambiguous message ID in snapshot")
        with self._transaction() as db:
            previous = [self._prior(db, msg) for msg in rows]
            last = max((i for i, old in enumerate(previous) if old), default=-1)
            receipts = tuple(
                previous[i] or self._store(db, msg, decisions[i] if last >= 0 and i > last else "baseline")
                for i, msg in enumerate(rows)
            )
            return Window(rows[last].message_id if last >= 0 else None, receipts)

    def pending(self, account_id: str, room_id: str, *, limit: int = 100) -> list[Event]:
        """Read pending events under current policy. This does not claim a worker lease."""
        policy = self._room(account_id, room_id)
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("Invalid limit")
        result = []
        with closing(sqlite3.connect(self.path)) as db:
            for mid, sender, text, target, event, decision in db.execute(
                """SELECT message,sender,body,recipient,event,decision FROM ingress_events
                   WHERE account=? AND room=? AND body IS NOT NULL ORDER BY seq""",
                (account_id, room_id),
            ):
                msg = Message(account_id, room_id, mid, sender, text, target)
                if policy.route(msg) == decision:
                    result.append(Event(event, decision, msg))
                    if len(result) == limit:
                        break
        return result

    def ack(self, account_id: str, room_id: str, event_id: str) -> bool:
        """Forget the pending payload after durable handoff. Keep its replay receipt."""
        policy = self._room(account_id, room_id)
        _identifier(event_id)
        with self._transaction() as db:
            row = db.execute("""SELECT message,sender,body,recipient,decision FROM ingress_events
                WHERE account=? AND room=? AND event=? AND body IS NOT NULL""",
                             (account_id, room_id, event_id)).fetchone()
            if row is None or policy.route(Message(account_id, room_id, *row[:4])) != row[4]:
                return False
            return bool(db.execute("""UPDATE ingress_events SET sender=NULL,recipient=NULL,body=NULL
                WHERE account=? AND room=? AND event=? AND body IS NOT NULL""",
                                   (account_id, room_id, event_id)).rowcount)

    def quote_target(self, account_id: str, room_id: str, visible: Iterable[Message], *,
                     message_id: str | None = None, text: str | None = None) -> Message:
        """Resolve an exact, unique target in a trusted snapshot. Never send a reply."""
        policy = self._room(account_id, room_id)
        if message_id is None and text is None:
            raise ValueError("Missing quote target")
        if message_id is not None:
            _identifier(message_id)
        if text is not None:
            _body(text)
        rows = tuple(visible)
        for msg in rows:
            policy.route(msg)  # Check every row, even if a previous one matched.
        if message_id is not None:
            matches = [msg for msg in rows if msg.message_id == message_id]
        else:
            matches = [msg for msg in rows if msg.text == text]
        if len(matches) > 1:
            raise ValueError("Ambiguous quote target")
        if not matches or (text is not None and matches[0].text != text):
            raise ValueError("Quote target unavailable")
        target = matches[0]
        if sum(m.message_id == target.message_id for m in rows) != 1:
            raise ValueError("Ambiguous quote target")
        if policy.route(target) == "system_notice":
            raise ValueError("Cannot quote a system notice")
        with closing(sqlite3.connect(self.path)) as db:
            self._prior(db, target)  # A familiar ID cannot silently change its text.
        return target
