"""SQLite WAL Trajectory Tracing Store with Automatic Secret & Internal-IP Redaction (Handbook Ch. 13)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any
import uuid

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{10,}\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{8,}"), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"(?i)(FORGE_API_TOKEN|GRASS_AGENT_API_KEY|GH_TOKEN|OPENAI_API_KEY)\s*=\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"\b(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})\b"), "[REDACTED_INTERNAL_IP]"),
)


def redact_sensitive(value: Any) -> Any:
    """Recursively redacts tokens, API keys, and internal LAN IPs from trace payloads."""
    if isinstance(value, str):
        text = value
        for pattern, repl in _SECRET_PATTERNS:
            text = pattern.sub(repl, text)
        return text
    if isinstance(value, dict):
        return {str(k): redact_sensitive(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_sensitive(v) for v in value]
    return value


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TrajectoryStore:
    """Persistent execution trajectory ledger for AgentOps observability & offline evals."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS traces (
                    trace_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    model_tier TEXT NOT NULL,
                    task_summary TEXT NOT NULL,
                    outcome TEXT NOT NULL DEFAULT 'running',
                    badcase_category TEXT,
                    score REAL DEFAULT 1.0,
                    created_at TEXT NOT NULL,
                    finished_at TEXT
                );
                CREATE TABLE IF NOT EXISTS spans (
                    span_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    span_type TEXT NOT NULL,
                    name TEXT NOT NULL,
                    tokens_in INTEGER NOT NULL DEFAULT 0,
                    tokens_out INTEGER NOT NULL DEFAULT 0,
                    latency_ms REAL NOT NULL DEFAULT 0.0,
                    status TEXT NOT NULL DEFAULT 'ok',
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_spans_trace ON spans(trace_id);
                CREATE TABLE IF NOT EXISTS golden_cases (
                    case_id TEXT PRIMARY KEY,
                    source_trace_id TEXT UNIQUE NOT NULL,
                    category TEXT NOT NULL,
                    role TEXT NOT NULL,
                    task_summary TEXT NOT NULL,
                    expected_behavior TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS evolution_audits (
                    audit_id TEXT PRIMARY KEY,
                    decision TEXT NOT NULL,
                    approved INTEGER NOT NULL,
                    prescription TEXT NOT NULL,
                    baseline_pass_rate REAL NOT NULL,
                    candidate_pass_rate REAL NOT NULL,
                    reasons_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def start_trace(self, run_id: str, role: str, model_tier: str, task_summary: str) -> str:
        trace_id = f"tr_{uuid.uuid4().hex[:12]}"
        clean_summary = str(redact_sensitive(task_summary))
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO traces (trace_id, run_id, role, model_tier, task_summary, outcome, created_at)
                VALUES (?, ?, ?, ?, ?, 'running', ?)
                """,
                (trace_id, run_id, role, model_tier, clean_summary, _utc_now()),
            )
            self._conn.commit()
        return trace_id

    def record_span(
        self,
        trace_id: str,
        span_type: str,
        name: str,
        tokens_in: int = 0,
        tokens_out: int = 0,
        latency_ms: float = 0.0,
        status: str = "ok",
        payload: Any = None,
    ) -> str:
        span_id = f"sp_{uuid.uuid4().hex[:12]}"
        safe_payload = redact_sensitive(payload if payload is not None else {})
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO spans (span_id, trace_id, span_type, name, tokens_in, tokens_out, latency_ms, status, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    span_id,
                    trace_id,
                    span_type,
                    name,
                    int(tokens_in),
                    int(tokens_out),
                    float(latency_ms),
                    status,
                    json.dumps(safe_payload, ensure_ascii=False),
                    _utc_now(),
                ),
            )
            self._conn.commit()
        return span_id

    def finish_trace(
        self,
        trace_id: str,
        outcome: str,
        badcase_category: str | None = None,
        score: float = 1.0,
    ) -> dict[str, Any]:
        clean_cat = redact_sensitive(badcase_category) if badcase_category else None
        with self._lock:
            self._conn.execute(
                """
                UPDATE traces
                SET outcome = ?, badcase_category = ?, score = ?, finished_at = ?
                WHERE trace_id = ?
                """,
                (outcome, clean_cat, float(score), _utc_now(), trace_id),
            )
            self._conn.commit()
        return self.get_trace(trace_id)

    def get_trace(self, trace_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM traces WHERE trace_id = ?", (trace_id,)).fetchone()
            if not row:
                raise KeyError(f"Trace not found: {trace_id}")
            spans = self._conn.execute(
                "SELECT * FROM spans WHERE trace_id = ? ORDER BY rowid ASC", (trace_id,)
            ).fetchall()
        out = dict(row)
        out["spans"] = [
            {
                **{k: s[k] for k in s.keys() if k != "payload_json"},
                "payload": json.loads(s["payload_json"]),
            }
            for s in spans
        ]
        return out

    def list_traces(self, limit: int = 20, outcome: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if outcome:
                rows = self._conn.execute(
                    "SELECT * FROM traces WHERE outcome = ? ORDER BY rowid DESC LIMIT ?",
                    (outcome, int(limit)),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM traces ORDER BY rowid DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) FROM traces").fetchone()[0]
            passed = self._conn.execute("SELECT COUNT(*) FROM traces WHERE outcome = 'passed'").fetchone()[0]
            failed = self._conn.execute(
                "SELECT COUNT(*) FROM traces WHERE outcome IN ('failed', 'blocked', 'rejected', 'error') OR score < 0.8"
            ).fetchone()[0]
            span_agg = self._conn.execute(
                "SELECT COALESCE(AVG(latency_ms), 0.0), COALESCE(AVG(tokens_in + tokens_out), 0.0) FROM spans"
            ).fetchone()
            cat_rows = self._conn.execute(
                "SELECT badcase_category, COUNT(*) AS cnt FROM traces WHERE badcase_category IS NOT NULL GROUP BY badcase_category"
            ).fetchall()
            golden_count = self._conn.execute("SELECT COUNT(*) FROM golden_cases").fetchone()[0]
            audit_count = self._conn.execute("SELECT COUNT(*) FROM evolution_audits").fetchone()[0]
        return {
            "total_traces": total,
            "passed_traces": passed,
            "failed_or_badcase_traces": failed,
            "avg_span_latency_ms": round(float(span_agg[0]), 2),
            "avg_span_tokens": round(float(span_agg[1]), 2),
            "by_category": {r["badcase_category"]: r["cnt"] for r in cat_rows},
            "golden_cases": golden_count,
            "evolution_audits": audit_count,
        }
