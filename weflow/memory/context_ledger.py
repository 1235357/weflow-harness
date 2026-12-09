"""MiniMax-Code inspired Lossless Context Ledger & Scoped RSI Cold-Read for WeFlow-Harness v6.3.0.

Composes `weflow.context_compiler.segment_compactor.compact_history_segments` with a durable
SQLite WAL ledger + append-only daily JSONL archive and fail-closed private/family isolation.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Optional
import uuid

from weflow.context_compiler.segment_compactor import compact_history_segments

VALID_CHANNELS = frozenset({"super_agent", "forge_chat", "mission_rsi", "grass_enterprise"})

PRIVATE_EXACT_TOKENS = frozenset({
    "家",
    "group:家",
    "conv:家",
    "dm:家",
    "daily_life",
    "family",
    "family_group",
})

PRIVATE_PREFIXES = (
    "private:",
    "family:",
    "personal:",
    "dm:家/",
    "group:家/",
    "conv:家/",
)

_FRICTION_PATTERNS: tuple[tuple[str, str], ...] = (
    ("报错", "runtime_error"),
    ("error", "runtime_error"),
    ("失败", "execution_failure"),
    ("fail", "execution_failure"),
    ("404", "missing_route_or_resource"),
    ("超时", "timeout_latency"),
    ("timeout", "timeout_latency"),
    ("阻塞", "workflow_blocker"),
    ("无法", "capability_gap"),
    ("复杂", "ux_complexity"),
)


def is_private_scope(
    scope_id: str = "",
    metadata: Optional[dict[str, Any]] = None,
    *,
    enterprise_access: Optional[bool] = None,
    isolated: Optional[bool] = None,
) -> bool:
    """Exact-token and prefix fail-closed privacy classifier (never bare CJK substring match)."""
    if enterprise_access is False or isolated is True:
        return True
    if isinstance(metadata, dict):
        if metadata.get("enterprise_access") is False or metadata.get("isolated") is True:
            return True
        ms = str(metadata.get("scope_id") or metadata.get("display_name") or "").strip().lower()
        if ms and (ms in PRIVATE_EXACT_TOKENS or any(ms.startswith(p) for p in PRIVATE_PREFIXES)):
            return True
    norm = str(scope_id or "").strip().lower()
    if not norm:
        return False
    return norm in PRIVATE_EXACT_TOKENS or any(norm.startswith(p) for p in PRIVATE_PREFIXES)


class LosslessContextLedger:
    """Lossless SQLite WAL + append-only daily JSONL context ledger with segment compaction."""

    def __init__(self, db_path: str | Path = ".weflow/context_ledger.sqlite3", archive_dir: str | Path | None = None) -> None:
        p = Path(db_path)
        self.db_path = str(p)
        self.archive_dir = Path(archive_dir) if archive_dir is not None else p.parent / "context_archive"
        p.parent.mkdir(parents=True, exist_ok=True)
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=15000")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS context_turns (
                    turn_id TEXT PRIMARY KEY,
                    ts REAL NOT NULL,
                    iso_ts TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    scope_id TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL,
                    sender TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL,
                    tool_trace_json TEXT NOT NULL DEFAULT '[]',
                    actions_json TEXT NOT NULL DEFAULT '[]',
                    model TEXT NOT NULL DEFAULT '',
                    rsi_eligible INTEGER NOT NULL DEFAULT 1,
                    sha256 TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_wf_ctx_ch_sess_ts
                    ON context_turns(channel, session_id, ts);
                CREATE INDEX IF NOT EXISTS idx_wf_ctx_rsi_ts
                    ON context_turns(rsi_eligible, ts);
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _archive_file_for(self, channel: str, ts: float) -> Path:
        if channel not in VALID_CHANNELS:
            raise ValueError(f"invalid channel: {channel!r}")
        day = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
        root = self.archive_dir.resolve()
        target = (root / channel / f"{day}.jsonl").resolve()
        if not target.is_relative_to(root):
            raise ValueError("archive path escapes archive_dir")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def record_turn(
        self,
        channel: str,
        session_id: str,
        role: str,
        content: str,
        *,
        scope_id: str = "",
        sender: str = "",
        tool_trace: Optional[list[Any]] = None,
        actions: Optional[list[Any]] = None,
        model: str = "",
        enterprise_access: Optional[bool] = None,
        isolated: Optional[bool] = None,
        metadata: Optional[dict[str, Any]] = None,
        ts: Optional[float] = None,
    ) -> dict[str, Any]:
        if channel not in VALID_CHANNELS:
            raise ValueError(f"invalid channel {channel!r}")
        private = is_private_scope(scope_id, metadata, enterprise_access=enterprise_access, isolated=isolated)
        if private and channel == "grass_enterprise":
            raise PermissionError("Private/family scope rejected from grass_enterprise ledger")

        rsi_eligible = 0 if private else 1
        now_ts = float(ts if ts is not None else time.time())
        iso_ts = datetime.fromtimestamp(now_ts, tz=timezone.utc).isoformat()
        turn_id = f"trn_{uuid.uuid4().hex[:16]}"
        clean_session = str(session_id or "default")[:128]
        clean_scope = str(scope_id or "")[:128]
        clean_role = str(role or "user")[:32]
        clean_sender = str(sender or clean_role)[:128]
        raw_content = str(content or "")
        trace_json = json.dumps(tool_trace or [], ensure_ascii=False)
        act_json = json.dumps(actions or [], ensure_ascii=False)
        digest = hashlib.sha256(
            f"{channel}|{clean_session}|{clean_scope}|{clean_role}|{raw_content}|{iso_ts}".encode("utf-8")
        ).hexdigest()

        with self._lock:
            self._conn.execute(
                """
                INSERT INTO context_turns (
                    turn_id, ts, iso_ts, channel, session_id, scope_id, role, sender,
                    content, tool_trace_json, actions_json, model, rsi_eligible, sha256
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (turn_id, now_ts, iso_ts, channel, clean_session, clean_scope, clean_role, clean_sender,
                 raw_content, trace_json, act_json, str(model or "")[:128], rsi_eligible, digest),
            )
            self._conn.commit()
            rec = {
                "turn_id": turn_id, "ts": now_ts, "iso_ts": iso_ts, "channel": channel,
                "session_id": clean_session, "scope_id": clean_scope, "role": clean_role,
                "sender": clean_sender, "content": raw_content, "tool_trace": tool_trace or [],
                "actions": actions or [], "model": str(model or ""), "rsi_eligible": rsi_eligible, "sha256": digest,
            }
            with open(self._archive_file_for(channel, now_ts), "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "turn_id": row["turn_id"], "ts": row["ts"], "iso_ts": row["iso_ts"],
            "channel": row["channel"], "session_id": row["session_id"], "scope_id": row["scope_id"],
            "role": row["role"], "sender": row["sender"], "content": row["content"],
            "tool_trace": json.loads(row["tool_trace_json"] or "[]"),
            "actions": json.loads(row["actions_json"] or "[]"),
            "model": row["model"], "rsi_eligible": int(row["rsi_eligible"]), "sha256": row["sha256"],
        }

    def query_turns(
        self,
        *,
        channel: Optional[str] = None,
        session_id: Optional[str] = None,
        limit: int = 50,
        since_ts: float = 0.0,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM context_turns WHERE rsi_eligible = 1 AND ts >= ?"
        params: list[Any] = [float(since_ts)]
        if channel:
            if channel not in VALID_CHANNELS:
                raise ValueError(f"invalid channel {channel!r}")
            sql += " AND channel = ?"
            params.append(channel)
        if session_id:
            sql += " AND session_id = ?"
            params.append(str(session_id))
        sql += " ORDER BY ts DESC LIMIT ?"
        params.append(max(1, min(500, int(limit))))
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        out = [self._row_to_dict(r) for r in rows]
        out.reverse()
        return out

    def search_turns(
        self,
        query: str = "",
        *,
        channel: Optional[str] = None,
        session_id: Optional[str] = None,
        days: int = 30,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        cutoff = time.time() - max(1, int(days)) * 86400.0
        sql = "SELECT * FROM context_turns WHERE rsi_eligible = 1 AND ts >= ?"
        params: list[Any] = [cutoff]
        if channel:
            if channel not in VALID_CHANNELS:
                raise ValueError(f"invalid channel {channel!r}")
            sql += " AND channel = ?"
            params.append(channel)
        if session_id:
            sql += " AND session_id = ?"
            params.append(str(session_id))
        q = (query or "").strip()
        if q:
            sql += " AND (LOWER(content) LIKE ? OR LOWER(tool_trace_json) LIKE ? OR LOWER(scope_id) LIKE ?)"
            pat = f"%{q.lower()}%"
            params.extend([pat, pat, pat])
        sql += " ORDER BY ts DESC LIMIT ?"
        params.append(max(1, min(500, int(limit))))
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def compact_window(
        self,
        *,
        channel: Optional[str] = None,
        session_id: Optional[str] = None,
        max_turns: int = 50,
        tail_keep: int = 12,
        max_chars: int = 9000,
    ) -> list[dict[str, str]]:
        turns = self.query_turns(channel=channel, session_id=session_id, limit=max_turns)
        adapted = [
            {"role": t["role"], "sender_name": t["sender"], "content": t["content"]}
            for t in turns
        ]
        return compact_history_segments(adapted, max_turns=max_turns, tail_keep=tail_keep, max_chars=max_chars)

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) FROM context_turns WHERE rsi_eligible = 1").fetchone()[0]
            rows = self._conn.execute(
                "SELECT channel, COUNT(*) AS cnt, MAX(iso_ts) AS latest "
                "FROM context_turns WHERE rsi_eligible = 1 GROUP BY channel"
            ).fetchall()
        return {
            "total_turns": int(total),
            "by_channel": {r["channel"]: {"count": r["cnt"], "latest": r["latest"]} for r in rows},
            "db_path": self.db_path,
            "archive_dir": str(self.archive_dir),
        }

    def synthesize_rsi_cold_read(self, *, days: int = 7, limit: int = 200) -> dict[str, Any]:
        cutoff = time.time() - max(1, int(days)) * 86400.0
        turns = self.query_turns(limit=limit, since_ts=cutoff)
        themes: dict[str, int] = {}
        channel_counts: dict[str, int] = {}
        topics: list[dict[str, str]] = []
        friction_count = 0
        for t in turns:
            ch = str(t["channel"])
            channel_counts[ch] = channel_counts.get(ch, 0) + 1
            hay = (t["content"] + "\n" + json.dumps(t["tool_trace"], ensure_ascii=False)).lower()
            matched: list[str] = []
            for kw, theme in _FRICTION_PATTERNS:
                if kw in hay:
                    themes[theme] = themes.get(theme, 0) + 1
                    if theme not in matched:
                        matched.append(theme)
            if matched:
                friction_count += 1
                if len(topics) < 8:
                    topics.append({
                        "turn_id": t["turn_id"],
                        "channel": ch,
                        "themes": ",".join(matched),
                        "snippet": " ".join(t["content"].split())[:140],
                    })
        sorted_themes = sorted(themes.items(), key=lambda kv: (-kv[1], kv[0]))
        return {
            "window_days": int(days),
            "turns_analyzed": len(turns),
            "friction_count": friction_count,
            "top_friction_themes": [{"theme": k, "count": v} for k, v in sorted_themes[:6]],
            "brainstorm_topics": topics,
            "channel_counts": channel_counts,
        }
