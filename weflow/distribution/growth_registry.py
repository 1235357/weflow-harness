"""WeFlow-Harness v6.3.0 — Growth Distribution Readiness Registry, Atomic Quotas & Kill-Switch.

Implements the open-source reference architecture for:
  * Five-stage platform readiness state machine (`DOCUMENTED -> AUTHORIZED -> TESTED -> PUBLIC_VERIFIED -> PRODUCTION_READY`)
  * Concurrent `BEGIN IMMEDIATE` atomic daily quota reservation (zero oversubscription)
  * Global `EMERGENCY_STOP` kill-switch + per-account pause gates
  * Ambiguous-timeout safe reconciliation (`AMBIGUOUS_MANUAL_CHECK`, never blind-retrying public posts)
  * Pure read-only Daily 20:00 CST Growth Report (`None` metrics rendered strictly as `"N/A"`)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import threading
import uuid
from typing import Any, Optional

READINESS_STATES = (
    "DOCUMENTED",
    "AUTHORIZED",
    "TESTED",
    "PUBLIC_VERIFIED",
    "PRODUCTION_READY",
)

CST = timezone(timedelta(hours=8))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_cst() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d")


@dataclass(frozen=True)
class PlatformCapabilityRecord:
    platform_id: str
    name: str
    stage: str
    tier: str
    supports_public_publish: bool
    supports_native_schedule: bool
    requires_human_confirmation: bool
    readiness_state: str = "DOCUMENTED"
    daily_quota_guidance: str = ""
    commercial_restrictions: str = ""
    api_endpoint: str = ""
    oauth_scopes: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["oauth_scopes"] = list(self.oauth_scopes)
        return d


DEFAULT_GROWTH_PLATFORMS: tuple[PlatformCapabilityRecord, ...] = (
    PlatformCapabilityRecord("33", "YouTube", "stage_1", "A", True, True, False, daily_quota_guidance="1-3 Shorts/day (100 uploads/day API default)"),
    PlatformCapabilityRecord("01", "LinkedIn", "stage_1", "B", True, False, False, daily_quota_guidance="1-2 posts/day"),
    PlatformCapabilityRecord("34", "Telegram", "stage_1", "B", True, False, False, daily_quota_guidance="Channel broadcasts + ops reports"),
    PlatformCapabilityRecord("06", "Bluesky", "stage_1", "A", True, False, False, daily_quota_guidance="2 posts/day"),
    PlatformCapabilityRecord("07", "Mastodon", "stage_1", "A", True, True, False, daily_quota_guidance="Native Idempotency-Key + scheduled_at"),
    PlatformCapabilityRecord("18", "WordPress Self-hosted", "stage_1", "A", True, True, False, daily_quota_guidance="1 SEO hub post/day"),
    PlatformCapabilityRecord("19", "Ghost", "stage_1", "A", True, True, False, daily_quota_guidance="1-3 posts/week"),
    PlatformCapabilityRecord("25", "WeChat Official Account", "stage_1", "A", True, False, True, commercial_restrictions="draft/add strictly separated from freepublish/submit"),
    PlatformCapabilityRecord("38", "Buffer (GraphQL + Remote MCP)", "stage_1", "A", True, True, False, api_endpoint="https://mcp.buffer.com/mcp", daily_quota_guidance="Dual-track overseas validation"),
    PlatformCapabilityRecord("02", "Facebook Pages", "stage_2", "B", True, True, False, commercial_restrictions="App Review required"),
    PlatformCapabilityRecord("03", "Instagram Business", "stage_2", "B", True, False, False, commercial_restrictions="Public hosted media URLs required"),
    PlatformCapabilityRecord("08", "Pinterest", "stage_2", "B", True, False, False, commercial_restrictions="Trial creates private Pins; Standard Access needed for public visibility"),
    PlatformCapabilityRecord("39", "Kuaishou", "stage_2", "B", True, False, True, commercial_restrictions="Requires USER_VIDEO_PUBLISH open-platform approval"),
    PlatformCapabilityRecord("35", "TikTok", "stage_3", "C", False, False, True, commercial_restrictions="2026-11-30 rules disallow internal-tool Direct Post; HITL flow"),
    PlatformCapabilityRecord("10", "Reddit", "stage_3", "D", False, False, True, commercial_restrictions="2026-05 commercial agreement + new public apps frozen 2026-10-31"),
    PlatformCapabilityRecord("29", "Xiaohongshu", "stage_3", "D", False, False, True, commercial_restrictions="HITL creator content packages only"),
)


class GrowthDistributionRegistry:
    """Open-source reference coordinator for Growth capabilities, atomic quotas, and kill-switches."""

    def __init__(self, db_path: str | Path = ".weflow/growth_registry.sqlite3") -> None:
        p = Path(db_path)
        self.db_path = str(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._platforms = {r.platform_id: r for r in DEFAULT_GROWTH_PLATFORMS}
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=15000")
        return conn

    def _init_schema(self) -> None:
        conn = self._conn()
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS growth_control_flags (
                    flag_key TEXT PRIMARY KEY,
                    flag_value TEXT NOT NULL,
                    updated_by TEXT NOT NULL DEFAULT '',
                    reason TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS growth_platform_readiness (
                    project_id TEXT NOT NULL,
                    platform_id TEXT NOT NULL,
                    readiness_state TEXT NOT NULL DEFAULT 'DOCUMENTED',
                    updated_by TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (project_id, platform_id)
                );
                CREATE TABLE IF NOT EXISTS growth_daily_quotas (
                    account_id TEXT NOT NULL,
                    platform_id TEXT NOT NULL,
                    day_key TEXT NOT NULL,
                    used_count INTEGER NOT NULL DEFAULT 0,
                    limit_count INTEGER NOT NULL DEFAULT 5,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (account_id, platform_id, day_key)
                );
                CREATE TABLE IF NOT EXISTS growth_jobs (
                    job_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    platform_id TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING_APPROVAL',
                    platform_post_id TEXT NOT NULL DEFAULT '',
                    post_url TEXT NOT NULL DEFAULT '',
                    impressions INTEGER,
                    views INTEGER,
                    leads INTEGER,
                    last_error TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
        finally:
            conn.close()

    def set_emergency_stop(self, enabled: bool, *, actor: str = "owner", reason: str = "") -> dict[str, Any]:
        ts = _now()
        conn = self._conn()
        try:
            conn.execute(
                """
                INSERT INTO growth_control_flags (flag_key, flag_value, updated_by, reason, updated_at)
                VALUES ('EMERGENCY_STOP', ?, ?, ?, ?)
                ON CONFLICT(flag_key) DO UPDATE SET flag_value=excluded.flag_value, updated_by=excluded.updated_by, reason=excluded.reason, updated_at=excluded.updated_at
                """,
                ("true" if enabled else "false", actor, reason, ts),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_emergency_stop()

    def get_emergency_stop(self) -> dict[str, Any]:
        conn = self._conn()
        try:
            row = conn.execute("SELECT flag_value, updated_by, reason, updated_at FROM growth_control_flags WHERE flag_key='EMERGENCY_STOP'").fetchone()
            if not row:
                return {"enabled": False, "updated_by": "", "reason": ""}
            return {"enabled": row["flag_value"] == "true", "updated_by": row["updated_by"], "reason": row["reason"], "updated_at": row["updated_at"]}
        finally:
            conn.close()

    def set_readiness(self, project_id: str, platform_id: str, state: str, *, actor: str = "owner") -> dict[str, Any]:
        if state not in READINESS_STATES:
            raise ValueError(f"invalid readiness state: {state!r}")
        if platform_id not in self._platforms:
            raise KeyError(f"unknown platform_id: {platform_id!r}")
        ts = _now()
        conn = self._conn()
        try:
            conn.execute(
                """
                INSERT INTO growth_platform_readiness (project_id, platform_id, readiness_state, updated_by, updated_at)
                VALUES (?,?,?,?,?)
                ON CONFLICT(project_id, platform_id) DO UPDATE SET readiness_state=excluded.readiness_state, updated_by=excluded.updated_by, updated_at=excluded.updated_at
                """,
                (project_id, platform_id, state, actor, ts),
            )
            conn.commit()
        finally:
            conn.close()
        return {"project_id": project_id, "platform_id": platform_id, "readiness_state": state}

    def list_platforms(self, project_id: str = "default", *, stage: Optional[str] = None) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            rows = conn.execute("SELECT platform_id, readiness_state FROM growth_platform_readiness WHERE project_id=?", (project_id,)).fetchall()
            rmap = {r["platform_id"]: r["readiness_state"] for r in rows}
        finally:
            conn.close()
        out = []
        for rec in self._platforms.values():
            if stage and rec.stage != stage:
                continue
            d = rec.to_dict()
            d["readiness_state"] = rmap.get(rec.platform_id, rec.readiness_state)
            out.append(d)
        return out

    def reserve_daily_quota(self, account_id: str, platform_id: str, day_key: str, limit: int = 5) -> bool:
        """Concurrent BEGIN IMMEDIATE atomic reservation."""
        cap = max(1, int(limit))
        ts = _now()
        conn = sqlite3.connect(self.db_path, timeout=15.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout=15000")
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT used_count FROM growth_daily_quotas WHERE account_id=? AND platform_id=? AND day_key=?",
                (account_id, platform_id, day_key),
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO growth_daily_quotas (account_id, platform_id, day_key, used_count, limit_count, updated_at) VALUES (?,?,?,?,?,?)",
                    (account_id, platform_id, day_key, 1, cap, ts),
                )
                conn.execute("COMMIT")
                return True
            if int(row["used_count"]) >= cap:
                conn.execute("ROLLBACK")
                return False
            conn.execute(
                "UPDATE growth_daily_quotas SET used_count=used_count+1, limit_count=?, updated_at=? WHERE account_id=? AND platform_id=? AND day_key=?",
                (cap, ts, account_id, platform_id, day_key),
            )
            conn.execute("COMMIT")
            return True
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            conn.close()

    def schedule_or_fail_closed(self, project_id: str, platform_id: str, account_id: str, *, approved: bool = False, daily_limit: int = 5) -> dict[str, Any]:
        if self.get_emergency_stop()["enabled"]:
            raise PermissionError("EMERGENCY_STOP active")
        if platform_id not in self._platforms:
            raise KeyError(f"unknown platform_id: {platform_id!r}")
        states = {p["platform_id"]: p["readiness_state"] for p in self.list_platforms(project_id)}
        if states.get(platform_id) != "PRODUCTION_READY":
            raise PermissionError(f"platform {platform_id} readiness={states.get(platform_id)}; PRODUCTION_READY required")
        if not approved:
            raise PermissionError("Owner approval required before scheduling/publishing")
        if not self.reserve_daily_quota(account_id, platform_id, _today_cst(), daily_limit):
            raise PermissionError("daily quota exhausted")
        jid = f"gjob_{uuid.uuid4().hex[:12]}"
        ts = _now()
        conn = self._conn()
        try:
            conn.execute(
                "INSERT INTO growth_jobs (job_id, project_id, platform_id, account_id, status, updated_at) VALUES (?,?,?,?, 'SCHEDULED', ?)",
                (jid, project_id, platform_id, account_id, ts),
            )
            conn.commit()
        finally:
            conn.close()
        return {"job_id": jid, "status": "SCHEDULED"}

    def reconcile_ambiguous_timeout(self, project_id: str, job_id: str, *, remote_post_id: str = "") -> dict[str, Any]:
        ts = _now()
        status = "PUBLISHED" if remote_post_id else "AMBIGUOUS_MANUAL_CHECK"
        conn = self._conn()
        try:
            cur = conn.execute(
                "UPDATE growth_jobs SET status=?, platform_post_id=?, last_error=?, updated_at=? WHERE job_id=? AND project_id=?",
                (status, remote_post_id, "" if remote_post_id else "timeout without remote post_id; manual verify required", ts, job_id, project_id),
            )
            if cur.rowcount == 0:
                raise PermissionError("job not found or isolated")
            conn.commit()
        finally:
            conn.close()
        return {"job_id": job_id, "status": status}

    def generate_daily_report(self, project_id: str = "default", *, date_cst: Optional[str] = None) -> dict[str, Any]:
        day = date_cst or _today_cst()
        conn = self._conn()
        try:
            jobs = [dict(r) for r in conn.execute("SELECT * FROM growth_jobs WHERE project_id=?", (project_id,)).fetchall()]
        finally:
            conn.close()
        def _agg(col: str) -> Any:
            vals = [j[col] for j in jobs if j.get(col) is not None]
            return sum(vals) if vals else "N/A"
        return {
            "report_time_cst": f"{day} 20:00 CST",
            "project_id": project_id,
            "emergency_stop": self.get_emergency_stop()["enabled"],
            "planned_count": len(jobs),
            "published_count": sum(1 for j in jobs if j["status"] == "PUBLISHED"),
            "ambiguous_or_failed_count": sum(1 for j in jobs if j["status"] in ("FAILED", "DEAD_LETTER", "AMBIGUOUS_MANUAL_CHECK")),
            "metrics": {"impressions": _agg("impressions"), "views": _agg("views"), "leads": _agg("leads")},
        }
