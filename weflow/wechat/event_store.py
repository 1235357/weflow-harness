"""事件与出站消息的持久化存储。

设计要点（对应 P2 要求）：
- 事件唯一 ID（uuid4）+ 内容哈希去重（同一消息不重复入库/派发）。
- 事件生命周期状态机：new -> acked -> completed。
- 出站消息幂等：client_request_id 唯一约束，重复请求返回首次结果。
- 有界队列：只淘汰已完成记录，满载时回滚新写入并通知接收器重试。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from .outbound import current_dispatcher, dispatcher_gone

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id     TEXT PRIMARY KEY,
    ts           REAL NOT NULL,
    direction    TEXT NOT NULL DEFAULT 'inbound',
    chat_type    TEXT,
    chat_id      TEXT,
    chat_name    TEXT,
    sender_id    TEXT,
    sender_name  TEXT,
    msg_type     TEXT,
    text         TEXT,
    status       TEXT NOT NULL DEFAULT 'new',
    content_hash TEXT,
    created_at   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_status ON events(status);
CREATE INDEX IF NOT EXISTS idx_events_hash_time ON events(content_hash, created_at);
CREATE TABLE IF NOT EXISTS channel_receipts (
    source_digest TEXT PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    payload_digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbound (
    request_id        TEXT PRIMARY KEY,
    chat_name         TEXT NOT NULL,
    text              TEXT NOT NULL,
    at                TEXT,
    status            TEXT NOT NULL,          -- queued | sending | sent | failed | unknown | blocked | dry_run
    event_id          TEXT,                   -- 对应入站 event 时为回执来源
    error             TEXT,
    delivered_at      REAL,
    created_at        REAL NOT NULL
);
"""


def content_hash(chat_id: str, sender_id: str, msg_type: str, text: str, ts_bucket: float = 0.0) -> str:
    """入站事件内容哈希：以 (会话, 发送者, 类型, 文本) 为准，不含时间。

    同一条消息在轮询窗口内被重复读取时哈希一致（去重）。哈希含 chat_id，
    不同群的相同文本互不去重。是否重复由 add_inbound 的时间窗判定：
    同一会话同一发送者先后发送两条相同文本（超过去重窗）是两个真实事件。
    """
    raw = f"{chat_id}|{sender_id}|{msg_type}|{text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class EventStore:
    def __init__(self, db_path: str, queue_max: int = 1000):
        self._lock = threading.RLock()  # 可重入：_transition 持锁时会调用 get_event
        self._queue_max = max(50, int(queue_max))
        p = Path(db_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(p), check_same_thread=False)
        self._migrate_events_hash_unique()
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        self._init_outbound_metadata()
        self._dispatcher = current_dispatcher()

    def _init_outbound_metadata(self) -> None:
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            columns = {row[1] for row in self._conn.execute("PRAGMA table_info(outbound)")}
            if "scope_hash" not in columns:
                self._conn.execute("ALTER TABLE outbound ADD COLUMN scope_hash TEXT")
            if "dispatcher" not in columns:
                self._conn.execute("ALTER TABLE outbound ADD COLUMN dispatcher TEXT")

    def recover_interrupted_sends(self) -> int:
        """On startup, never replay a durable request owned by a departed dispatcher."""
        with self._lock:
            owners = self._conn.execute(
                "SELECT DISTINCT dispatcher FROM outbound "
                "WHERE dispatcher IS NOT NULL AND status IN ('queued', 'sending')"
            ).fetchall()
        dead = [(identity,) for (identity,) in owners if dispatcher_gone(identity)]
        if not dead:
            return 0
        with self._lock, self._conn:
            cur = self._conn.executemany(
                "UPDATE outbound SET status='unknown', error='dispatcher_gone' "
                "WHERE dispatcher=? AND status IN ('queued', 'sending')", dead,
            )
            return cur.rowcount

    def _migrate_events_hash_unique(self) -> None:
        """旧库 events.content_hash 带 UNIQUE（永久压制同文本新事件）→ 重建为普通列。

        保留全部历史行（验收证据）；迁移在 __init__ 单线程阶段执行。
        """
        row = self._conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='events'").fetchone()
        if row is None or "content_hash TEXT UNIQUE" not in (row[0] or ""):
            return  # 新库（本版 schema）或表不存在：无需迁移
        self._conn.executescript("""
BEGIN;
CREATE TABLE events_migrated (
    event_id     TEXT PRIMARY KEY,
    ts           REAL NOT NULL,
    direction    TEXT NOT NULL DEFAULT 'inbound',
    chat_type    TEXT,
    chat_id      TEXT,
    chat_name    TEXT,
    sender_id    TEXT,
    sender_name  TEXT,
    msg_type     TEXT,
    text         TEXT,
    status       TEXT NOT NULL DEFAULT 'new',
    content_hash TEXT,
    created_at   REAL NOT NULL
);
INSERT INTO events_migrated SELECT * FROM events;
DROP TABLE events;
ALTER TABLE events_migrated RENAME TO events;
COMMIT;
""")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---------- 入站事件 ----------
    def add_inbound(self, chat_type: str, chat_id: str, chat_name: str,
                    sender_id: str, sender_name: str, msg_type: str, text: str,
                    ts: float | None = None, dedup_window_s: float = 10.0,
                    now: float | None = None,
                    force_new: bool = False, *, channel_account: str | None = None,
                    channel_message_id: str | None = None) -> dict:
        """返回 {"event_id":..., "duplicate": bool}。

        默认去重作用域：(content_hash, 时间窗)。同一消息在轮询窗口内被重复
        读取（created_at 距上次入库 < dedup_window_s）判定为重复，不新增行；
        超过时间窗的相同文本（同一群连发两条相同消息）是两个真实事件，
        各自生成独立 event_id。dedup_window_s=极大值可恢复旧的永久去重语义
        （供无指纹增量的旧全量入库路径使用）。now 参数仅供测试注入时钟。

        V1.1 P0-03：force_new=True（可信指纹锚增量路径）绕过时间窗去重——
        锚之后的条目按构造即为从未入库的新消息，同一群 10 秒内连发的相同
        文本必须各自成事件。仅重锚定不可信路径与全量旧路径不启用。
        """
        now = now if now is not None else time.time()
        ts = ts if ts is not None else now
        chash = content_hash(chat_id, sender_id, msg_type, text, ts)
        event_id = str(uuid.uuid4())
        # Only a trusted adapter may supply both provider identifiers. Never
        # derive these from visible text, nicknames, or a UIA position.
        channel_bound = channel_account is not None or channel_message_id is not None
        if channel_bound:
            if (not is_channel_sender_id(sender_id) or chat_type != "group" or msg_type != "text"
                    or not all(isinstance(x, str) and x.strip() == x and 0 < len(x) <= 512
                               and x.isprintable() for x in (channel_account, channel_message_id, chat_id))):
                raise ValueError("invalid channel event identity")
            def digest(parts):
                return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()
            source = digest(["wechat", channel_account, chat_id, channel_message_id])
            payload = digest([sender_id, msg_type, text])
        with self._lock, self._conn:
            if channel_bound:
                self._conn.execute("BEGIN IMMEDIATE")
                old = self._conn.execute(
                    "SELECT event_id, payload_digest FROM channel_receipts WHERE source_digest=?",
                    (source,)).fetchone()
                if old:
                    if old[1] != payload:
                        raise ValueError("channel message identity conflict")
                    return {"event_id": old[0], "duplicate": True}
                self._conn.execute("INSERT INTO channel_receipts VALUES (?,?,?)",
                                   (source, event_id, payload))
            elif not force_new:
                cur = self._conn.execute(
                    "SELECT event_id FROM events WHERE content_hash = ? AND created_at > ?"
                    " ORDER BY created_at DESC LIMIT 1",
                    (chash, now - dedup_window_s))
                row = cur.fetchone()
                if row:
                    return {"event_id": row[0], "duplicate": True}
            self._conn.execute(
                "INSERT INTO events (event_id, ts, direction, chat_type, chat_id, chat_name,"
                " sender_id, sender_name, msg_type, text, status, content_hash, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (event_id, ts, "inbound", chat_type, chat_id, chat_name,
                 sender_id, sender_name, msg_type, text, "new", chash, now))
            self._prune_locked()
        return {"event_id": event_id, "duplicate": False}

    def list_events(self, status: str | None = None, limit: int = 100, *,
                    oldest_first: bool = False) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        with self._lock:
            if status == "new" and oldest_first:
                # Arrival order survives equal timestamps and source clock skew.
                cur = self._conn.execute(
                    "SELECT * FROM events WHERE direction='inbound' AND status='new' "
                    "ORDER BY rowid ASC LIMIT ?", (limit,))
            elif status:
                cur = self._conn.execute(
                    "SELECT * FROM events WHERE direction='inbound' AND status=? ORDER BY ts DESC LIMIT ?",
                    (status, limit))
            else:
                cur = self._conn.execute(
                    "SELECT * FROM events WHERE direction='inbound' ORDER BY ts DESC LIMIT ?", (limit,))
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def get_event(self, event_id: str) -> dict | None:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM events WHERE event_id=?", (event_id,))
            cols = [d[0] for d in cur.description]
            row = cur.fetchone()
            return dict(zip(cols, row)) if row else None

    def ack_event(self, event_id: str) -> dict | None:
        """new -> acked；幂等：已 acked/completed 直接返回。"""
        return self._transition(event_id, "acked")

    def complete_event(self, event_id: str) -> dict | None:
        """acked|new -> completed；幂等。"""
        return self._transition(event_id, "completed")

    def _transition(self, event_id: str, target: str) -> dict | None:
        with self._lock:
            # Enforce monotonic transitions even across separate gateway connections.
            with self._conn:
                cur = self._conn.execute(
                    "UPDATE events SET status=? WHERE event_id=? AND status<>? AND status<>'completed'",
                    (target, event_id, target))
            ev = self.get_event(event_id)
            if ev:
                ev["status_changed"] = cur.rowcount == 1
            return ev

    def counts(self) -> dict:
        with self._lock:
            cur = self._conn.execute(
                "SELECT status, COUNT(*) FROM events WHERE direction='inbound' GROUP BY status")
            by_status = {s: n for s, n in cur.fetchall()}
            cur = self._conn.execute("SELECT COUNT(*) FROM outbound")
            outbound = cur.fetchone()[0]
            return {"inbound": by_status, "outbound_total": outbound}

    def _prune_locked(self) -> None:
        cur = self._conn.execute("SELECT COUNT(*) FROM events")
        n = cur.fetchone()[0]
        if n <= self._queue_max:
            return
        self._conn.execute(
            "DELETE FROM events WHERE direction='inbound' AND status='completed' AND event_id IN"
            " (SELECT event_id FROM events WHERE direction='inbound' AND status='completed'"
            "  ORDER BY created_at ASC LIMIT ?)", (n - self._queue_max,))
        # Roll back the whole insert, including any channel receipt, on backpressure.
        if self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] > self._queue_max:
            raise BufferError("channel inbox full; retry after processing")

    # ---------- 出站消息（幂等） ----------
    def record_send(self, request_id: str, chat_name: str, text: str, at: list[str] | None,
                    status: str, error: str | None = None) -> dict:
        with self._lock:
            # UPSERT：queue 模式合法迁移 queued -> sent/failed（幂等请求仍只产生
            # 一行；重复 HTTP 请求在 service 层被 get_send_record 拦截）
            self._conn.execute(
                "INSERT INTO outbound (request_id, chat_name, text, at, status, error,"
                " delivered_at, created_at) VALUES (?,?,?,?,?,?,?,?)"
                " ON CONFLICT(request_id) DO UPDATE SET status=excluded.status,"
                " error=excluded.error,"
                " delivered_at=COALESCE(excluded.delivered_at, outbound.delivered_at)"
                " WHERE outbound.scope_hash IS NULL",
                (request_id, chat_name, text, json.dumps(at or []), status, error,
                 time.time() if status == "sent" else None, time.time()))
            self._conn.commit()
            cur = self._conn.execute("SELECT * FROM outbound WHERE request_id=?", (request_id,))
            cols = [d[0] for d in cur.description]
            return dict(zip(cols, cur.fetchone()))

    def record_send_if_absent(self, request_id: str, chat_name: str, text: str,
                              at: list[str] | None, *, status: str = "queued",
                              scope_hash: str | None = None) -> dict | None:
        """Commit a request reservation before any UI or queue side effect."""
        if status not in ("queued", "sending", "dry_run"):
            raise ValueError("invalid initial outbound status")
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO outbound (request_id, chat_name, text, at, status,"
                " error, delivered_at, created_at, scope_hash, dispatcher)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(request_id) DO UPDATE SET status=excluded.status,"
                " error=NULL, dispatcher=excluded.dispatcher"
                " WHERE outbound.status='blocked' AND excluded.status='sending'"
                " AND outbound.scope_hash=excluded.scope_hash",
                (request_id, chat_name, text, json.dumps(at or []), status,
                 None, None, time.time(), scope_hash, self._dispatcher if scope_hash else None))
            inserted = cur.rowcount > 0
            self._conn.commit()
            if not inserted:
                return None
            cur = self._conn.execute(
                "SELECT * FROM outbound WHERE request_id=?", (request_id,))
            cols = [d[0] for d in cur.description]
            return dict(zip(cols, cur.fetchone()))

    def finish_reserved_send(self, request_id: str, scope_hash: str, status: str,
                             error: str | None = None) -> dict:
        if status not in ("sent", "failed", "unknown", "blocked"):
            raise ValueError("invalid final outbound status")
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE outbound SET status=?, error=?, delivered_at=? "
                "WHERE request_id=? AND scope_hash=? AND dispatcher=? AND status IN ('queued', 'sending')",
                (status, error, time.time() if status == "sent" else None,
                 request_id, scope_hash, self._dispatcher),
            )
            if cur.rowcount != 1:
                raise RuntimeError("outbound reservation changed")
            return self.get_send_record(request_id)

    def get_send_record(self, request_id: str) -> dict | None:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM outbound WHERE request_id=?", (request_id,))
            cols = [d[0] for d in cur.description]
            row = cur.fetchone()
            return dict(zip(cols, row)) if row else None


def is_channel_sender_id(value: object) -> bool:
    """Reject missing identities and locally synthesized DM routing labels.

    This only checks shape, not the channel's authenticity or project grants.
    """
    return (isinstance(value, str) and 0 < len(value) <= 256 and value == value.strip()
            and value.isprintable() and value.casefold() != "unknown"
            and value.casefold() != "group"
            and value.casefold() != "linux-atspi-unknown"
            and not value.casefold().startswith(("wx_dm:", "member:", "unattributed:")))
