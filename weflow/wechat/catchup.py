"""Restart catch-up overlap suppression, freshness gating, SQLite seen ledger, and single-reply batching.

Pure Python 3.10+ standard library module. No GUI or network I/O.
"""
from __future__ import annotations

from collections.abc import Iterable
from contextlib import closing
from dataclasses import asdict, dataclass
import hashlib
import math
from pathlib import Path
import re
import sqlite3
import time
from typing import Any

from .quote_context import split_quote_envelope

DEFAULT_FRESHNESS_WINDOW_S: float = 1800.0
MAX_CATCHUP_REPLIES_PER_BATCH: int = 1

_SYSTEM_NOTICE_RE = re.compile(
    r"(?:"
    r"加入了群聊|邀请.*加入了群聊|撤回了一条消息|修改群名为|拍了拍|开启了朋友验证|已成为好友|群公告|系统通知|"
    r"\binvited\b.+\bto the group\b|\bjoined the group\b|\brecalled a message\b|"
    r"\bchanged the group name\b|\bsystem notice\b"
    r")",
    re.IGNORECASE,
)

_PLACEHOLDER_ONLY_RE = re.compile(
    r"^(?:\[(?:图片|表情|动画表情|语音|视频|文件|链接|sticker|image|video|voice|file)\]|\s|[.。!！?？,~～…])+$",
    re.IGNORECASE,
)

_CHITCHAT_ACK_SET: frozenset[str] = frozenset(
    {
        "ok",
        "okay",
        "kk",
        "k",
        "yes",
        "yep",
        "yup",
        "no",
        "nope",
        "thx",
        "thanks",
        "thankyou",
        "ty",
        "gotit",
        "roger",
        "noted",
        "lol",
        "haha",
        "hahaha",
        "nice",
        "cool",
        "great",
        "good",
        "gm",
        "gn",
        "好的",
        "好",
        "好哒",
        "好滴",
        "收到",
        "收到谢谢",
        "谢谢",
        "多谢",
        "感谢",
        "辛苦了",
        "嗯",
        "嗯嗯",
        "哦",
        "哦哦",
        "行",
        "可以",
        "没问题",
        "明白",
        "了解",
        "知道了",
        "哈哈",
        "哈哈哈",
        "哈哈哈哈",
        "早",
        "早安",
        "晚安",
        "666",
        "1",
        "+1",
    }
)


def has_meaningful_digest_overlap(candidate_text: str, covered_text: str, min_chars: int = 10) -> bool:
    if min_chars < 4:
        return False
    cand = re.sub(r"[\W_]+", "", str(candidate_text or "").casefold())
    cov = re.sub(r"[\W_]+", "", str(covered_text or "").casefold())
    if len(cand) < min_chars or len(cov) < min_chars:
        return False
    limit = len(cand) - min_chars + 1
    for idx in range(limit):
        if cand[idx : idx + min_chars] in cov:
            return True
    return False


@dataclass(frozen=True)
class CatchupCandidate:
    """One backlog message candidate observed during reconnect or scrollback catch-up."""

    event_id: str
    room_id: str
    sender_id: str
    text: str
    observed_at: float
    is_echo: bool = False
    is_system_notice: bool = False
    addressed_to_assistant: bool = False
    addressed_to_other: bool = False
    already_replied: bool = False
    anchor_reply_id: str = ""
    sender_name: str = ""


@dataclass(frozen=True)
class CatchupDecision:
    """Per-candidate evaluation verdict for auditability."""

    event_id: str
    action: str  # "include" | "suppress"
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CatchupBatchPlan:
    """Single-reply catch-up plan produced for one room batch (max 1 aggregated reply)."""

    room_id: str
    should_reply: bool
    max_replies: int
    selected: tuple[CatchupCandidate, ...]
    suppressed: tuple[CatchupDecision, ...]
    decisions: tuple[CatchupDecision, ...]
    aggregated_prompt: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "should_reply": self.should_reply,
            "max_replies": self.max_replies,
            "selected_event_ids": [item.event_id for item in self.selected],
            "suppressed": [item.to_dict() for item in self.suppressed],
            "decisions": [item.to_dict() for item in self.decisions],
            "aggregated_prompt": self.aggregated_prompt,
        }


class CatchupSeenStore:
    """SQLite ledger (`catchup_seen_events`) preventing duplicate catch-up evaluation across restarts."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS catchup_seen_events (
                    room_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    text_sha256 TEXT NOT NULL,
                    disposition TEXT NOT NULL,
                    seen_at REAL NOT NULL,
                    PRIMARY KEY (room_id, event_id)
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_catchup_seen_room_time
                ON catchup_seen_events(room_id, seen_at DESC)
                """
            )
            conn.commit()

    def _connect(self) -> closing[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return closing(conn)

    @staticmethod
    def _validate_ts(value: float | None) -> float:
        ts = time.time() if value is None else value
        if type(ts) not in (int, float) or not math.isfinite(ts) or ts < 0:
            raise ValueError("seen_at must be a finite nonnegative timestamp")
        return float(ts)

    def is_seen(self, room_id: str, event_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM catchup_seen_events WHERE room_id = ? AND event_id = ?",
                (room_id, event_id),
            ).fetchone()
            return row is not None

    def mark_seen(
        self,
        room_id: str,
        event_id: str,
        *,
        text: str = "",
        disposition: str = "processed",
        seen_at: float | None = None,
    ) -> bool:
        if not room_id or not event_id:
            raise ValueError("room_id and event_id are required")
        digest = hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()
        ts = self._validate_ts(seen_at)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO catchup_seen_events (room_id, event_id, text_sha256, disposition, seen_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (room_id, event_id, digest, str(disposition or "processed"), ts),
            )
            conn.commit()
            return cur.rowcount == 1

    def mark_many(
        self,
        items: Iterable[tuple[str, str, str, str]],
        *,
        seen_at: float | None = None,
    ) -> int:
        ts = self._validate_ts(seen_at)
        inserted = 0
        with self._connect() as conn:
            for room_id, event_id, text, disposition in items:
                if not room_id or not event_id:
                    raise ValueError("room_id and event_id are required")
                digest = hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO catchup_seen_events (room_id, event_id, text_sha256, disposition, seen_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (room_id, event_id, digest, str(disposition or "processed"), ts),
                )
                inserted += int(cur.rowcount == 1)
            conn.commit()
        return inserted

    def list_seen(self, room_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT room_id, event_id, text_sha256, disposition, seen_at
                FROM catchup_seen_events
                WHERE room_id = ?
                ORDER BY seen_at DESC, event_id ASC
                LIMIT ?
                """,
                (room_id, max(1, int(limit))),
            ).fetchall()
        return [dict(row) for row in rows]

    def count(self, room_id: str | None = None) -> int:
        with self._connect() as conn:
            if room_id is None:
                row = conn.execute("SELECT COUNT(*) FROM catchup_seen_events").fetchone()
            else:
                row = conn.execute(
                    "SELECT COUNT(*) FROM catchup_seen_events WHERE room_id = ?",
                    (room_id,),
                ).fetchone()
            return int(row[0])


def _is_system_notice_text(text: str) -> bool:
    raw = str(text or "").strip()
    return bool(raw and _SYSTEM_NOTICE_RE.search(raw))


def _is_chitchat_or_noise(text: str) -> bool:
    body, _sender, _quoted = split_quote_envelope(text)
    cleaned = body.strip()
    if not cleaned:
        return True
    if _PLACEHOLDER_ONLY_RE.fullmatch(cleaned):
        return True
    compact = re.sub(r"[\W_]+", "", cleaned.casefold())
    if not compact:
        return True
    if compact in _CHITCHAT_ACK_SET:
        return True
    if len(compact) == 1:
        return True
    return False


def _matches_any_overlap(
    candidate_text: str,
    body_text: str,
    reference_texts: tuple[str, ...],
    min_chars: int,
) -> bool:
    for ref in reference_texts:
        if has_meaningful_digest_overlap(candidate_text, ref, min_chars=min_chars):
            return True
        if body_text and body_text != candidate_text:
            if has_meaningful_digest_overlap(body_text, ref, min_chars=min_chars):
                return True
    return False


def _build_aggregated_prompt(room_id: str, selected: tuple[CatchupCandidate, ...]) -> str:
    if not selected:
        return ""
    lines = [
        f"[catchup room={room_id} count={len(selected)} max_replies={MAX_CATCHUP_REPLIES_PER_BATCH}]",
        "Produce at most ONE concise aggregated reply addressing the pending items below:",
    ]
    for item in selected:
        actor = item.sender_name or item.sender_id or "member"
        lines.append(f"- ({item.event_id}) {actor}: {item.text.strip()}")
    return "\n".join(lines)


def evaluate_catchup_batch(
    candidates: Iterable[CatchupCandidate],
    *,
    room_id: str,
    now: float | None = None,
    freshness_window_s: float = DEFAULT_FRESHNESS_WINDOW_S,
    seen_store: CatchupSeenStore | None = None,
    answered_event_ids: Iterable[str] = (),
    anchored_reply_texts: Iterable[str] = (),
    daily_digest_texts: Iterable[str] = (),
    assistant_names: Iterable[str] = (),
    overlap_min_chars: int = 10,
    mark_seen: bool = False,
) -> CatchupBatchPlan:
    """Filter a room's catch-up backlog and coalesce eligible items into at most 1 aggregated reply.

    Enforces:
    - Same-room isolation (mixed `room_id` fails closed with `ValueError`)
    - `1800s` default freshness gate
    - SQLite `CatchupSeenStore` and within-batch duplicate suppression
    - Echo, system-notice, other-addressee, and chitchat/noise silence
    - Anchored reply and daily-digest overlap suppression via `has_meaningful_digest_overlap`
    - Hard cap of `max_replies <= 1` aggregated catch-up reply per batch
    """
    if not isinstance(room_id, str) or not room_id.strip():
        raise ValueError("room_id is required")
    if type(freshness_window_s) not in (int, float) or not math.isfinite(freshness_window_s) or freshness_window_s <= 0:
        raise ValueError("freshness_window_s must be a positive finite number")
    current_ts = time.time() if now is None else now
    if type(current_ts) not in (int, float) or not math.isfinite(current_ts) or current_ts < 0:
        raise ValueError("now must be a finite nonnegative timestamp")
    current_ts = float(current_ts)

    answered_ids = {str(eid).strip() for eid in answered_event_ids if str(eid).strip()}
    anchored_refs = tuple(str(t) for t in anchored_reply_texts if str(t or "").strip())
    digest_refs = tuple(str(t) for t in daily_digest_texts if str(t or "").strip())
    bot_names = {str(n).strip().lstrip("@").casefold() for n in assistant_names if str(n or "").strip()}

    seen_in_batch: set[str] = set()
    selected: list[CatchupCandidate] = []
    suppressed: list[CatchupDecision] = []
    decisions: list[CatchupDecision] = []
    to_record: list[tuple[str, str, str, str]] = []

    for cand in candidates:
        if cand.room_id != room_id:
            raise ValueError(f"Mixed room_id in catchup batch: expected {room_id!r}, got {cand.room_id!r}")
        eid = str(cand.event_id or "").strip()
        if not eid:
            raise ValueError("CatchupCandidate.event_id is required")

        reason: str | None = None
        if eid in seen_in_batch or (seen_store is not None and seen_store.is_seen(room_id, eid)):
            reason = "already_seen"
        elif (
            type(cand.observed_at) not in (int, float)
            or not math.isfinite(cand.observed_at)
            or cand.observed_at <= 0
            or (current_ts - float(cand.observed_at)) > float(freshness_window_s)
        ):
            reason = "stale_outside_freshness_window"
        elif cand.is_echo or (
            bot_names
            and (
                cand.sender_id.strip().lstrip("@").casefold() in bot_names
                or cand.sender_name.strip().lstrip("@").casefold() in bot_names
            )
        ):
            reason = "echo"
        elif cand.is_system_notice or _is_system_notice_text(cand.text):
            reason = "system_notice"
        elif cand.addressed_to_other and not cand.addressed_to_assistant:
            reason = "addressed_to_other"
        elif _is_chitchat_or_noise(cand.text):
            reason = "chitchat_or_noise"
        else:
            body, _q_sender, _q_text = split_quote_envelope(cand.text)
            if (
                cand.already_replied
                or bool(str(cand.anchor_reply_id or "").strip())
                or eid in answered_ids
                or _matches_any_overlap(cand.text, body, anchored_refs, overlap_min_chars)
            ):
                reason = "anchored_reply_exists"
            elif _matches_any_overlap(cand.text, body, digest_refs, overlap_min_chars):
                reason = "covered_by_daily_digest"

        seen_in_batch.add(eid)
        if reason is not None:
            decision = CatchupDecision(event_id=eid, action="suppress", reason=reason)
            suppressed.append(decision)
            decisions.append(decision)
            to_record.append((room_id, eid, cand.text, reason))
        else:
            decision = CatchupDecision(event_id=eid, action="include", reason="eligible")
            selected.append(cand)
            decisions.append(decision)
            to_record.append((room_id, eid, cand.text, "eligible"))

    if mark_seen and seen_store is not None and to_record:
        seen_store.mark_many(to_record, seen_at=current_ts)

    selected_tuple = tuple(selected)
    should_reply = bool(selected_tuple)
    return CatchupBatchPlan(
        room_id=room_id,
        should_reply=should_reply,
        max_replies=MAX_CATCHUP_REPLIES_PER_BATCH if should_reply else 0,
        selected=selected_tuple,
        suppressed=tuple(suppressed),
        decisions=tuple(decisions),
        aggregated_prompt=_build_aggregated_prompt(room_id, selected_tuple),
    )


__all__ = [
    "CatchupBatchPlan",
    "CatchupCandidate",
    "CatchupDecision",
    "CatchupSeenStore",
    "DEFAULT_FRESHNESS_WINDOW_S",
    "MAX_CATCHUP_REPLIES_PER_BATCH",
    "evaluate_catchup_batch",
    "has_meaningful_digest_overlap",
]
