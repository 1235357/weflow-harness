"""Dual transport-vs-payload truth ledger and 6-stage latency accounting.

Separates HTTP/RPC transport status from inner tool payload success (`is_tool_result_ok`) so
an HTTP 200 carrying `{"ok": false}` or `{"status": "denied"}` is never miscounted as healthy.
Pure Python 3.10+ standard library only.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import asdict, dataclass
import math
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any

STAGE_LATENCY_FIELDS: tuple[str, ...] = (
    "poll_ms",
    "queue_wait_ms",
    "context_read_ms",
    "llm_ms",
    "quote_ms",
    "send_ms",
)


def is_tool_result_ok(result: object) -> bool:
    if not isinstance(result, dict):
        return True
    if result.get("ok") is False:
        return False
    status = str(result.get("status") or "").strip().lower()
    return status not in {"error", "denied", "failed"}


def _validate_ms(name: str, value: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")
    return float(value)


def _infer_transport_ok(transport_status: int | str | bool) -> bool:
    if isinstance(transport_status, bool):
        return transport_status
    if type(transport_status) is int:
        return 200 <= transport_status < 300
    text = str(transport_status or "").strip().lower()
    if text.isdigit():
        code = int(text)
        return 200 <= code < 300
    return text in {"ok", "success", "accepted", "healthy"}


def _extract_error_code(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    for key in ("error", "error_code", "reason", "status"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            lowered = val.strip().lower()
            if key != "status" or lowered in {"error", "denied", "failed"}:
                return val.strip()[:128]
    if payload.get("ok") is False:
        return "payload_ok_false"
    return ""


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


@dataclass(frozen=True)
class StageLatencyRecord:
    """Single tool/turn observation recording transport truth, inner payload truth, and stage latencies."""

    trace_id: str
    tool_name: str
    transport_status: str
    transport_ok: bool
    payload_ok: bool
    effective_ok: bool
    silent_failure: bool
    poll_ms: float
    queue_wait_ms: float
    context_read_ms: float
    llm_ms: float
    quote_ms: float
    send_ms: float
    total_ms: float
    room_id: str = ""
    error_code: str = ""
    recorded_at: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DualStageLatencyLedger:
    """Tracks transport-vs-payload truth alongside per-stage pipeline latencies.

    Works in memory by default, or persists durably to SQLite when `db_path` is provided.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else None
        self._lock = threading.Lock()
        self._records: list[StageLatencyRecord] = []
        if self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA busy_timeout=5000")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dual_stage_latency_ledger (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        trace_id TEXT NOT NULL,
                        tool_name TEXT NOT NULL,
                        room_id TEXT NOT NULL,
                        transport_status TEXT NOT NULL,
                        transport_ok INTEGER NOT NULL,
                        payload_ok INTEGER NOT NULL,
                        effective_ok INTEGER NOT NULL,
                        silent_failure INTEGER NOT NULL,
                        poll_ms REAL NOT NULL,
                        queue_wait_ms REAL NOT NULL,
                        context_read_ms REAL NOT NULL,
                        llm_ms REAL NOT NULL,
                        quote_ms REAL NOT NULL,
                        send_ms REAL NOT NULL,
                        total_ms REAL NOT NULL,
                        error_code TEXT NOT NULL,
                        recorded_at REAL NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_dual_ledger_room_time
                    ON dual_stage_latency_ledger(room_id, recorded_at DESC)
                    """
                )
                conn.commit()

    def _connect(self) -> closing[sqlite3.Connection]:
        assert self.db_path is not None
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return closing(conn)

    def record(
        self,
        *,
        trace_id: str,
        tool_name: str,
        transport_status: int | str | bool,
        payload: object = None,
        transport_ok: bool | None = None,
        poll_ms: float = 0.0,
        queue_wait_ms: float = 0.0,
        context_read_ms: float = 0.0,
        llm_ms: float = 0.0,
        quote_ms: float = 0.0,
        send_ms: float = 0.0,
        room_id: str = "",
        recorded_at: float | None = None,
    ) -> StageLatencyRecord:
        if not isinstance(trace_id, str) or not trace_id.strip():
            raise ValueError("trace_id is required")
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError("tool_name is required")

        p_ms = _validate_ms("poll_ms", poll_ms)
        q_ms = _validate_ms("queue_wait_ms", queue_wait_ms)
        c_ms = _validate_ms("context_read_ms", context_read_ms)
        l_ms = _validate_ms("llm_ms", llm_ms)
        qt_ms = _validate_ms("quote_ms", quote_ms)
        s_ms = _validate_ms("send_ms", send_ms)
        total = round(p_ms + q_ms + c_ms + l_ms + qt_ms + s_ms, 3)

        t_ok = _infer_transport_ok(transport_status) if transport_ok is None else bool(transport_ok)
        p_ok = is_tool_result_ok(payload)
        e_ok = bool(t_ok and p_ok)
        silent_fail = bool(t_ok and not p_ok)
        err = "" if e_ok else (_extract_error_code(payload) or f"transport:{transport_status}")
        ts = time.time() if recorded_at is None else _validate_ms("recorded_at", recorded_at)

        rec = StageLatencyRecord(
            trace_id=trace_id.strip(),
            tool_name=tool_name.strip(),
            transport_status=str(transport_status),
            transport_ok=t_ok,
            payload_ok=p_ok,
            effective_ok=e_ok,
            silent_failure=silent_fail,
            poll_ms=p_ms,
            queue_wait_ms=q_ms,
            context_read_ms=c_ms,
            llm_ms=l_ms,
            quote_ms=qt_ms,
            send_ms=s_ms,
            total_ms=total,
            room_id=str(room_id or "").strip(),
            error_code=err,
            recorded_at=ts,
        )

        with self._lock:
            if self.db_path is not None:
                with self._connect() as conn:
                    conn.execute(
                        """
                        INSERT INTO dual_stage_latency_ledger (
                            trace_id, tool_name, room_id, transport_status,
                            transport_ok, payload_ok, effective_ok, silent_failure,
                            poll_ms, queue_wait_ms, context_read_ms, llm_ms, quote_ms, send_ms,
                            total_ms, error_code, recorded_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rec.trace_id,
                            rec.tool_name,
                            rec.room_id,
                            rec.transport_status,
                            int(rec.transport_ok),
                            int(rec.payload_ok),
                            int(rec.effective_ok),
                            int(rec.silent_failure),
                            rec.poll_ms,
                            rec.queue_wait_ms,
                            rec.context_read_ms,
                            rec.llm_ms,
                            rec.quote_ms,
                            rec.send_ms,
                            rec.total_ms,
                            rec.error_code,
                            rec.recorded_at,
                        ),
                    )
                    conn.commit()
            else:
                self._records.append(rec)
        return rec

    def _load_records(self) -> list[StageLatencyRecord]:
        if self.db_path is None:
            with self._lock:
                return list(self._records)
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM dual_stage_latency_ledger ORDER BY id ASC").fetchall()
        return [
            StageLatencyRecord(
                trace_id=r["trace_id"],
                tool_name=r["tool_name"],
                transport_status=r["transport_status"],
                transport_ok=bool(r["transport_ok"]),
                payload_ok=bool(r["payload_ok"]),
                effective_ok=bool(r["effective_ok"]),
                silent_failure=bool(r["silent_failure"]),
                poll_ms=float(r["poll_ms"]),
                queue_wait_ms=float(r["queue_wait_ms"]),
                context_read_ms=float(r["context_read_ms"]),
                llm_ms=float(r["llm_ms"]),
                quote_ms=float(r["quote_ms"]),
                send_ms=float(r["send_ms"]),
                total_ms=float(r["total_ms"]),
                room_id=r["room_id"],
                error_code=r["error_code"],
                recorded_at=float(r["recorded_at"]),
            )
            for r in rows
        ]

    def entries(
        self,
        *,
        room_id: str | None = None,
        only_silent_failures: bool = False,
    ) -> list[StageLatencyRecord]:
        items = self._load_records()
        if room_id is not None:
            items = [item for item in items if item.room_id == room_id]
        if only_silent_failures:
            items = [item for item in items if item.silent_failure]
        return items

    def summary(self, *, room_id: str | None = None) -> dict[str, Any]:
        items = self.entries(room_id=room_id)
        total = len(items)
        if total == 0:
            zeros = {field: 0.0 for field in (*STAGE_LATENCY_FIELDS, "total_ms")}
            return {
                "total_calls": 0,
                "transport_ok_count": 0,
                "payload_ok_count": 0,
                "effective_ok_count": 0,
                "silent_failure_count": 0,
                "stage_averages_ms": dict(zeros),
                "stage_p95_ms": dict(zeros),
                "bottleneck_stage": None,
            }

        stage_averages: dict[str, float] = {}
        stage_p95: dict[str, float] = {}
        for field in (*STAGE_LATENCY_FIELDS, "total_ms"):
            vals = [float(getattr(item, field)) for item in items]
            stage_averages[field] = round(sum(vals) / total, 2)
            stage_p95[field] = _percentile(vals, 95.0)

        bottleneck = max(STAGE_LATENCY_FIELDS, key=lambda name: stage_averages[name])
        return {
            "total_calls": total,
            "transport_ok_count": sum(1 for item in items if item.transport_ok),
            "payload_ok_count": sum(1 for item in items if item.payload_ok),
            "effective_ok_count": sum(1 for item in items if item.effective_ok),
            "silent_failure_count": sum(1 for item in items if item.silent_failure),
            "stage_averages_ms": stage_averages,
            "stage_p95_ms": stage_p95,
            "bottleneck_stage": bottleneck,
        }


__all__ = [
    "DualStageLatencyLedger",
    "STAGE_LATENCY_FIELDS",
    "StageLatencyRecord",
    "is_tool_result_ok",
]
