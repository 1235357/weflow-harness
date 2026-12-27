"""Durable report queue and read-only draft checks. No transport or account is configured.

The caller owns the dispatch callback and must check its result. A queued
reply is not confirmation of a send. See docs/OUTBOX.md for the contract.
"""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Callable
from uuid import uuid4

from weflow.orchestration.receipts import Attempt, Receipt, assess
from weflow.super_harness.engine import format_mention_prefix


def receipt_result(item: dict, receipt: Receipt) -> dict:
    """Translate one trusted, single-message observation into a dispatch result.

    This helper is for an unmodified body and the primary chat only. It checks
    the current transport attempt, never the queue key or a previous attempt.
    Authentication and room authorization belong to the caller.
    """
    expected = Attempt(item["attempt_request_id"], item["chat"], item["body"])
    decision = assess(expected, receipt)
    if decision == "send_recorded" and receipt.dry_run is False:
        return {"delivered": True, "chat": expected.room, "delivery": {"status": "sent"},
                "chunks_sent": 1, "chunks_total": 1}
    return {"delivered": False, "delivery": {"status": "unknown", "reason": decision}}


DRAFT_AND_GUARD_PAUSE_TOKENS: tuple[str, ...] = (
    "owner_manual_control_active",
    "message_input_not_empty",
    "pre_send_windows_guard_blocked",
)


def normalize_draft_text(text: str | None) -> str:
    """Normalize WeChat clipboard/input whitespace (including U+2005 mention spaces)."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def should_pause_outbox_without_burning_attempt(error_text: str | None) -> bool:
    """Return True when error indicates a guard/draft pause rather than transport burn."""
    low = str(error_text or "").lower()
    return any(tok in low for tok in DRAFT_AND_GUARD_PAUSE_TOKENS)


def _first_chunk(text: str, limit: int) -> str:
    """Follow the gateway's newline and sentence split for the first paste only."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    if len(text) <= limit:
        return text
    window = text[:limit]
    cut = max(window.rfind("\n"), window.rfind("\u3002"))
    return window if cut < limit // 2 else window[:cut+1]


_POST_PASTE_BLOCKED_ERRORS = frozenset({
    "pre_send_windows_guard_blocked",
    "send_button_lost_after_paste_draft_preserved",
    "editor_changed_after_paste_draft_preserved",
    "paste_readback_mismatch_preserved_for_inspection",
})
_NON_MUTATING_HOLD_EXACT = frozenset({
    "message_input_not_empty_existing_draft_preserved",
    "pre_send_windows_guard_blocked_before_paste",
    "input_not_found_no_send",
    "send_button_not_found_no_send",
})
_NON_MUTATING_HOLD_SUBSTRINGS: tuple[str, ...] = (
    "chat_input_not_found",
    "chat_title_lost_before_read",
    "wechat_main_window_not_found",
    "exact_group_result_not_found",
    "chat_title_verification_failed",
    "not_calibrated_after_login",
)


def _is_non_mutating_hold(status: str | None, error: str | None) -> bool:
    if status not in ("blocked", "unknown"):
        return False
    err = str(error or "")
    return err in _NON_MUTATING_HOLD_EXACT or any(tok in err for tok in _NON_MUTATING_HOLD_SUBSTRINGS)


def _wechat_space_lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\u2005", " ").replace("\u00a0", " ")


def matches_blocked_paste(
    db_path: str | Path,
    chat: str,
    draft: str,
    *,
    limit: int = 2000,
    max_age_s: float = 7 * 86400.0,
) -> bool:
    """Compare only the last same-room paste blocked before sending. Never edit a draft."""
    if not chat or not isinstance(draft, str) or len(draft.strip()) < 16:
        return False
    try:
        uri = Path(db_path).absolute().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.5)) as db:
            # The request currently entering the editor already has a 'sending' row.
            # Skip purely non-mutating hold rows so retries during a pause or window
            # pop-out do not obscure the original post-paste blocked row.
            rows = db.execute(
                "SELECT status, error, updated_at, text, at_json FROM outbound "
                "WHERE chat=? AND status NOT IN ('sending','dry_run') "
                "ORDER BY rowid DESC LIMIT 10000",
                (chat,),
            ).fetchall()
        row = None
        for cand in rows:
            if _is_non_mutating_hold(cand[0], cand[1]):
                continue
            row = cand
            break
        if not row or row[0] != "blocked" or row[1] not in _POST_PASTE_BLOCKED_ERRORS:
            return False
        if not 0 <= time.time() - float(row[2]) <= max_age_s or not isinstance(row[3], str):
            return False
        at = json.loads(row[4])
        if not isinstance(at, list) or not all(isinstance(name, str) for name in at):
            return False
        # The gateway records later part failures as 'partial', never 'blocked'.
        limits = tuple(dict.fromkeys((limit, 1900, 2000))) if limit >= 1000 else (limit,)
        formatted = format_mention_prefix(row[3], at)
        candidates: list[str] = []
        for lim in limits:
            first = _first_chunk(formatted, lim)
            if first not in candidates:
                candidates.append(first)
            if row[1] == "paste_readback_mismatch_preserved_for_inspection":
                raw_first = _first_chunk(row[3], lim)
                if raw_first not in candidates:
                    candidates.append(raw_first)
        draft_lf = draft.replace("\r\n", "\n")
        draft_ws = _wechat_space_lf(draft)
        norm_draft = normalize_draft_text(draft)
        for cand in candidates:
            if draft_lf == cand.replace("\r\n", "\n"):
                return True
            if draft_ws == _wechat_space_lf(cand):
                return True
            if row[1] == "paste_readback_mismatch_preserved_for_inspection":
                if len(norm_draft) >= 16 and norm_draft == normalize_draft_text(cand):
                    return True
        return False
    except (OSError, sqlite3.Error, ValueError, TypeError, IndexError, RecursionError):
        return False


_SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA busy_timeout=5000;
CREATE TABLE IF NOT EXISTS proactive_outbox (
    outbox_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE,
    chat TEXT NOT NULL,
    fallback_chats_json TEXT NOT NULL,
    at_json TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    source TEXT NOT NULL,
    project_id TEXT NOT NULL DEFAULT '',
    reporter TEXT NOT NULL DEFAULT '',
    direction TEXT NOT NULL DEFAULT '',
    owner_actions_json TEXT NOT NULL DEFAULT '[]',
    allow_long_report INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 8,
    next_attempt_at REAL NOT NULL,
    last_error TEXT NOT NULL DEFAULT '',
    delivered_chat TEXT NOT NULL DEFAULT '',
    chunks_sent INTEGER NOT NULL DEFAULT 0,
    chunks_total INTEGER NOT NULL DEFAULT 0,
    request_id TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    delivered_at REAL
);
CREATE INDEX IF NOT EXISTS idx_outbox_due
    ON proactive_outbox(status, next_attempt_at, created_at);
"""

_BACKOFF_S = (30, 60, 180, 300, 600, 1200, 1800, 3600)
_HARD_PAUSE_TOKENS = (
    "owner_manual_control_active",
    "message_input_not_empty",
    "pre_send_windows_guard_blocked",
    "wechat_not_logged_in",
    "wechat_stopped",
    "gateway_unreachable",
    "gateway_send_disabled",
    "window_unavailable",
)
# A failed callback can still mean the gateway sent the message. Keep its
# receipt and request ID intact until a human has reconciled that attempt.
_MANUAL_CHECK_PREFIXES = (
    "dispatch_uncertain_manual_check",
    "process_restarted_while_sending_manual_check",
)
_NON_RETRYABLE_TOKENS = (
    "agent_synthesis_failed",
    "report_target_retired",
    "invalid_payload",
    "request_id_conflict",
    "chat_not_whitelisted",
    "chat_not_owned_by_linux_gateway",
    "send_disabled",
    "shadow_mode_read_only",
)


def dispatch_requires_review(detail: dict) -> bool:
    """For unconfirmed sends, any sign of progress overrides a retryable error."""
    result = detail.get("result")
    evidence = (detail, result) if isinstance(result, dict) else (detail,)
    return any(
        str(row.get("status", "")).lower() in {"unknown", "partial", "queued", "sending", "sent"}
        or any(row.get(key, 0) not in (0, "0") for key in ("parts_sent", "chunks_sent"))
        or row.get("uncertain") or row.get("sent")
        for row in evidence
    )


def backoff_seconds_for_attempt(attempt_num: int) -> int:
    idx = min(max(0, int(attempt_num) - 1), len(_BACKOFF_S) - 1)
    return _BACKOFF_S[idx]


def _json_list(raw: str | None) -> list[str]:
    try:
        parsed = json.loads(raw or "[]")
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except Exception:
        return []


def _row_to_dict(row: tuple) -> dict:
    return {
        "outbox_id": row[0],
        "idempotency_key": row[1],
        "chat": row[2],
        "fallback_chats": _json_list(row[3]),
        "at": _json_list(row[4]),
        "title": row[5],
        "body": row[6],
        "body_preview": (row[6] or "")[:160],
        "source": row[7],
        "project_id": row[8],
        "reporter": row[9],
        "direction": row[10],
        "owner_actions": _json_list(row[11]),
        "allow_long_report": bool(row[12]),
        "status": row[13],
        "attempts": int(row[14]),
        "max_attempts": int(row[15]),
        "next_attempt_at": float(row[16]),
        "last_error": row[17],
        "delivered_chat": row[18],
        "chunks_sent": int(row[19]),
        "chunks_total": int(row[20]),
        "request_id": row[21],
        "created_at": float(row[22]),
        "updated_at": float(row[23]),
        "delivered_at": row[24],
    }


_COLS = (
    "outbox_id, idempotency_key, chat, fallback_chats_json, at_json, title, body, "
    "source, project_id, reporter, direction, owner_actions_json, allow_long_report, "
    "status, attempts, max_attempts, next_attempt_at, last_error, delivered_chat, "
    "chunks_sent, chunks_total, request_id, created_at, updated_at, delivered_at"
)


class ProactiveOutboxStore:
    """Use one owner per SQLite file. Opening it treats in-flight sends as interrupted."""

    def __init__(self, db_path: str | Path, *, clock: Callable[[], float] = time.time):
        p = Path(db_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = str(p)
        self.clock = clock
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.executescript(_SCHEMA)
        # Fail closed on items interrupted mid-send so a restart never duplicates a bubble.
        now = float(self.clock())
        self._conn.execute(
            "UPDATE proactive_outbox SET status='failed', "
            "last_error='process_restarted_while_sending_manual_check', updated_at=? "
            "WHERE status='sending'",
            (now,),
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def enqueue(
        self,
        *,
        chat: str,
        title: str = "",
        body: str,
        fallback_chats: list[str] | None = None,
        at: list[str] | None = None,
        source: str = "local",
        project_id: str = "",
        reporter: str = "",
        direction: str = "",
        owner_actions: list[str] | None = None,
        allow_long_report: bool = True,
        idempotency_key: str | None = None,
        max_attempts: int = 8,
        delay_s: float = 0.0,
        last_error: str = "",
    ) -> dict:
        clean_chat = (chat or "").strip()
        clean_body = (body or "").strip()
        if not clean_chat:
            raise ValueError("chat_required")
        if not clean_body:
            raise ValueError("body_required")
        idem = (idempotency_key or "").strip() or None
        now = float(self.clock())
        next_at = now + max(0.0, float(delay_s))
        fallbacks_json = json.dumps(list(fallback_chats or []), ensure_ascii=False)
        at_json = json.dumps(list(at or []), ensure_ascii=False)
        actions_json = json.dumps(list(owner_actions or []), ensure_ascii=False)

        with self._lock, self._conn:
            if idem:
                existing = self._conn.execute(
                    f"SELECT {_COLS} FROM proactive_outbox WHERE idempotency_key=?",
                    (idem,),
                ).fetchone()
                if existing and existing[13] != "cancelled":
                    out = _row_to_dict(existing)
                    out["duplicate"] = True
                    return out
                if existing and existing[13] == "cancelled":
                    self._conn.execute(
                        "DELETE FROM proactive_outbox WHERE outbox_id=?", (existing[0],)
                    )
            outbox_id = f"obx_{uuid4().hex[:16]}"
            self._conn.execute(
                f"INSERT INTO proactive_outbox({_COLS}) VALUES ("
                + ",".join("?" for _ in range(25))
                + ")",
                (
                    outbox_id, idem, clean_chat, fallbacks_json, at_json,
                    (title or "").strip(), clean_body, (source or "local").strip(),
                    (project_id or "").strip(), (reporter or "").strip(),
                    (direction or "").strip(), actions_json,
                    1 if allow_long_report else 0,
                    "pending", 0, max(1, int(max_attempts)), next_at,
                    str(last_error or "")[:240], "", 0, 0, "", now, now, None,
                ),
            )
            row = self._conn.execute(
                f"SELECT {_COLS} FROM proactive_outbox WHERE outbox_id=?", (outbox_id,)
            ).fetchone()
            out = _row_to_dict(row)
            out["duplicate"] = False
            return out

    def get_item(self, outbox_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                f"SELECT {_COLS} FROM proactive_outbox WHERE outbox_id=?",
                (outbox_id,),
            ).fetchone()
        return _row_to_dict(row) if row else None

    def list_items(self, *, status: str | None = None, limit: int = 50) -> list[dict]:
        lim = max(1, min(int(limit), 200))
        with self._lock:
            if status:
                rows = self._conn.execute(
                    f"SELECT {_COLS} FROM proactive_outbox WHERE status=? "
                    "ORDER BY created_at DESC LIMIT ?",
                    (status, lim),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    f"SELECT {_COLS} FROM proactive_outbox "
                    "ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'sending' THEN 1 "
                    "WHEN 'failed' THEN 2 WHEN 'sent' THEN 3 ELSE 4 END, created_at DESC LIMIT ?",
                    (lim,),
                ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def cancel(self, outbox_id: str, *, reason: str = "cancelled_by_operator") -> dict | None:
        now = float(self.clock())
        with self._lock, self._conn:
            row = self._conn.execute(
                f"SELECT {_COLS} FROM proactive_outbox WHERE outbox_id=?", (outbox_id,)
            ).fetchone()
            if not row:
                return None
            if row[13] in ("pending", "failed") and not row[17].startswith(_MANUAL_CHECK_PREFIXES):
                self._conn.execute(
                    "UPDATE proactive_outbox SET status='cancelled', last_error=?, updated_at=? "
                    "WHERE outbox_id=? AND status=? AND last_error=? AND request_id=?",
                    (str(reason or "cancelled")[:240], now, outbox_id, row[13], row[17], row[21]),
                )
            updated = self._conn.execute(
                f"SELECT {_COLS} FROM proactive_outbox WHERE outbox_id=?", (outbox_id,)
            ).fetchone()
        return _row_to_dict(updated)

    def requeue_failed(
        self,
        outbox_id: str,
        *,
        delay_s: float = 0.0,
        reset_attempts: bool = True,
    ) -> dict | None:
        """Requeue a known failure. Preserve ambiguous sends for manual review."""
        now = float(self.clock())
        next_at = now + max(0.0, float(delay_s))
        with self._lock, self._conn:
            row = self._conn.execute(
                f"SELECT {_COLS} FROM proactive_outbox WHERE outbox_id=?",
                (outbox_id,),
            ).fetchone()
            if not row:
                return None
            if row[13] == "failed" and not row[17].startswith(_MANUAL_CHECK_PREFIXES):
                new_attempts = 0 if reset_attempts else min(int(row[14]), max(0, int(row[15]) - 1))
                self._conn.execute(
                    "UPDATE proactive_outbox SET status='pending', attempts=?, next_attempt_at=?, "
                    "last_error='', request_id='', updated_at=? "
                    "WHERE outbox_id=? AND status='failed' AND last_error=? AND request_id=?",
                    (new_attempts, next_at, now, outbox_id, row[17], row[21]),
                )
            updated = self._conn.execute(
                f"SELECT {_COLS} FROM proactive_outbox WHERE outbox_id=?",
                (outbox_id,),
            ).fetchone()
        return _row_to_dict(updated) if updated else None

    def summary(self) -> dict:
        now = float(self.clock())
        counts = {"pending": 0, "sending": 0, "sent": 0, "failed": 0, "cancelled": 0}
        with self._lock:
            for st, cnt in self._conn.execute(
                "SELECT status, count(*) FROM proactive_outbox GROUP BY status"
            ).fetchall():
                counts[str(st)] = int(cnt)
            oldest = self._conn.execute(
                "SELECT min(created_at), min(next_attempt_at) FROM proactive_outbox WHERE status='pending'"
            ).fetchone()
        oldest_age = max(0, int(now - oldest[0])) if oldest and oldest[0] is not None else None
        next_due = float(oldest[1]) if oldest and oldest[1] is not None else None
        return {
            **counts,
            "total": sum(counts.values()),
            "oldest_pending_age_s": oldest_age,
            "next_attempt_at": next_due,
        }

    def drain_due(
        self,
        dispatch_fn: Callable[[dict], dict],
        can_send_fn: Callable[[], tuple[bool, str]] | None = None,
        *,
        limit: int = 3,
        now: float | None = None,
    ) -> dict:
        """Claim, commit, then call a trusted transport with the attempt_request_id.

        The callback owns recipient authorization and evidence validation. Its
        delivered=True means the send is confirmed, never merely queued.
        """
        now_ts = float(self.clock() if now is None else now)
        if callable(can_send_fn):
            try:
                ok, reason = can_send_fn()
            except Exception as exc:
                ok, reason = False, f"probe_failed:{type(exc).__name__}"
            if not ok:
                return {
                    "drained": 0,
                    "sent": 0,
                    "requeued": 0,
                    "failed": 0,
                    "skipped_reason": str(reason or "gateway_not_ready"),
                    "results": [],
                }

        results: list[dict] = []
        sent_count = 0
        requeued_count = 0
        failed_count = 0

        for _ in range(max(1, int(limit))):
            with self._lock, self._conn:
                row = self._conn.execute(
                    f"SELECT {_COLS} FROM proactive_outbox "
                    "WHERE status='pending' AND next_attempt_at <= ? AND attempts < max_attempts "
                    "ORDER BY next_attempt_at ASC, created_at ASC LIMIT 1",
                    (now_ts,),
                ).fetchone()
                if not row:
                    break
                item = _row_to_dict(row)
                prev_attempts = int(item["attempts"])
                attempt_num = prev_attempts + 1
                attempt_rid = f"{item['outbox_id']}-a{attempt_num}-{uuid4().hex[:6]}"[:48]
                cur = self._conn.execute(
                    "UPDATE proactive_outbox SET status='sending', attempts=?, request_id=?, updated_at=? "
                    "WHERE outbox_id=? AND status='pending'",
                    (attempt_num, attempt_rid, now_ts, item["outbox_id"]),
                )
                if cur.rowcount != 1:
                    continue
                item["attempts"] = attempt_num
                item["attempt_request_id"] = attempt_rid

            try:
                res = dispatch_fn(item)
                if not isinstance(res, dict):
                    res = {}
            except Exception as exc:
                res = {"delivery": {"status": "unknown", "error": type(exc).__name__}}

            done_ts = float(self.clock() if now is None else now)
            delivered = res.get("delivered") is True
            delivery = res.get("delivery") if isinstance(res.get("delivery"), dict) else {}
            d_status = str(delivery.get("status") or res.get("status") or "").lower()
            suppressed = res.get("suppressed") is True or d_status == "suppressed"
            if delivered:
                uncertain = (
                    d_status not in ("", "sent") or delivery.get("sent") is False
                    or ("chunks_total" in res and res.get("chunks_sent") != res["chunks_total"])
                )
            else:
                uncertain = (
                    d_status not in ("blocked", "failed", "deferred")
                    or dispatch_requires_review(res) or dispatch_requires_review(delivery)
                )
            if uncertain and not suppressed:
                delivered = False
                d_status = "unknown"
            err_msg = (
                "policy_suppressed" if suppressed else str(
                    res.get("error") or delivery.get("error") or delivery.get("reason")
                    or delivery.get("detail") or d_status or "dispatch_failed"
                )[:240]
            )
            pause_no_burn = (
                not delivered
                and not suppressed
                and d_status != "unknown"
                and should_pause_outbox_without_burning_attempt(err_msg)
            )

            with self._lock, self._conn:
                if delivered and not suppressed:
                    self._conn.execute(
                        "UPDATE proactive_outbox SET status='sent', delivered_chat=?, "
                        "chunks_sent=?, chunks_total=?, last_error='', delivered_at=?, updated_at=? "
                        "WHERE outbox_id=?",
                        (
                            str(res.get("chat") or item["chat"]),
                            int(res.get("chunks_sent") or 0),
                            int(res.get("chunks_total") or 0),
                            done_ts,
                            done_ts,
                            item["outbox_id"],
                        ),
                    )
                    sent_count += 1
                    results.append({
                        "outbox_id": item["outbox_id"],
                        "status": "sent",
                        "chat": str(res.get("chat") or item["chat"]),
                        "attempts": attempt_num,
                    })
                elif d_status == "unknown":
                    self._conn.execute(
                        "UPDATE proactive_outbox SET status='failed', last_error=?, updated_at=? "
                        "WHERE outbox_id=?",
                        (f"dispatch_uncertain_manual_check:{err_msg}"[:240], done_ts, item["outbox_id"]),
                    )
                    failed_count += 1
                    results.append({
                        "outbox_id": item["outbox_id"],
                        "status": "failed",
                        "error": "dispatch_uncertain_manual_check",
                        "attempts": attempt_num,
                    })
                elif pause_no_burn:
                    next_due = done_ts + backoff_seconds_for_attempt(prev_attempts + 1)
                    self._conn.execute(
                        "UPDATE proactive_outbox SET status='pending', attempts=?, "
                        "next_attempt_at=?, last_error=?, updated_at=? WHERE outbox_id=?",
                        (prev_attempts, next_due, err_msg, done_ts, item["outbox_id"]),
                    )
                    requeued_count += 1
                    results.append({
                        "outbox_id": item["outbox_id"],
                        "status": "pending",
                        "error": err_msg,
                        "attempts": prev_attempts,
                        "next_attempt_at": next_due,
                        "paused_without_attempt_burn": True,
                    })
                elif (
                    suppressed
                    or any(tok in err_msg.lower() for tok in _NON_RETRYABLE_TOKENS)
                    or attempt_num >= item["max_attempts"]
                ):
                    self._conn.execute(
                        "UPDATE proactive_outbox SET status='failed', last_error=?, updated_at=? "
                        "WHERE outbox_id=?",
                        (err_msg, done_ts, item["outbox_id"]),
                    )
                    failed_count += 1
                    results.append({
                        "outbox_id": item["outbox_id"],
                        "status": "failed",
                        "error": err_msg,
                        "attempts": attempt_num,
                    })
                else:
                    next_due = done_ts + backoff_seconds_for_attempt(attempt_num)
                    self._conn.execute(
                        "UPDATE proactive_outbox SET status='pending', next_attempt_at=?, last_error=?, updated_at=? "
                        "WHERE outbox_id=?",
                        (next_due, err_msg, done_ts, item["outbox_id"]),
                    )
                    requeued_count += 1
                    results.append({
                        "outbox_id": item["outbox_id"],
                        "status": "pending",
                        "error": err_msg,
                        "attempts": attempt_num,
                        "next_attempt_at": next_due,
                    })

            if not delivered and any(tok in err_msg.lower() for tok in _HARD_PAUSE_TOKENS):
                break

        return {
            "drained": len(results),
            "sent": sent_count,
            "requeued": requeued_count,
            "failed": failed_count,
            "skipped_reason": None,
            "results": results,
        }
