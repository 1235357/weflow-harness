"""B2B Multi-Project Co-Driver Control Plane (WeFlow-Harness v4.2).

Eliminates manual ChatGPT <-> Local IDE copy-paste loops by introducing:
1. Structured EXECUTE Mission DAGs with idempotency keys & automatic human-gate
   blocker partitioning (agents never stall on QR/AppID/spend approvals).
2. 4-Tier Segregated Test Honesty Ledger & automatic metric drift detector
   (prevents backend PASS counts from masquerading as native UI/simulator PASS).
3. Atomic Actor Lease Fencing across worktrees/branches so external agents
   (ChatGPT / Dot via AgentContinue) and local Super-Agents (Qwen3.8 / Qwen4-1M)
   never overwrite each other.
4. Dual-Audience (Client vs Internal) Grass RBAC report sanitization + deterministic
   AgentContinue stopMarkers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import time
from typing import Any

VALID_TEST_TIERS = (
    "backend_api",
    "static_compile",
    "browser_preview",
    "native_simulator",
    "visual_qa",
)

_SENSITIVE_PATTERNS = (
    re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|127\.0)\.\d{1,3}\.\d{1,3}(?::\d+)?\b"),
    re.compile(r"/(?:data|opt|etc|home|var/lib)/[A-Za-z0-9._/\-]+"),
    re.compile(r"(?i)(?:sk-|ghp_|gho_|acb_|Bearer\s+)[A-Za-z0-9_\-\.]{8,}"),
    re.compile(r"¥\s*\d+(?:,\d+)*(?:\.\d+)?(?:\s*/\s*\d*\s*[年月天])?"),
)


def sanitize_for_client(text: str) -> str:
    out = str(text or "")
    for pat in _SENSITIVE_PATTERNS:
        out = pat.sub("[redacted]", out)
    return out


@dataclass
class DecisionBlocker:
    blocker_id: str
    project_id: str
    gate_type: str
    audience: str  # owner | client
    title: str
    required_action: str = ""
    status: str = "open"


@dataclass
class TestTierRecord:
    tier: str
    passed: int
    failed: int = 0
    skipped: int = 0
    blocked: int = 0
    cumulative_unique: int = 0
    environment_tag: str = "DEMO"
    evidence_note: str = ""
    reconciliation_note: str = ""
    drift_detected: bool = False
    drift_reason: str = ""


@dataclass
class ActorLease:
    lease_id: str
    project_id: str
    actor_id: str
    worktree_or_branch: str
    generation: int = 1
    expires_at: float = 0.0
    active: bool = True


class B2BCoDriverHub:
    """In-memory reference implementation of project coordination and client reports."""

    def __init__(self) -> None:
        self.missions: dict[tuple[str, str], dict[str, Any]] = {}
        self.blockers: list[DecisionBlocker] = []
        self.test_ledger: dict[tuple[str, str], TestTierRecord] = {}
        self.leases: dict[tuple[str, str], ActorLease] = {}
        self.blackboard: list[dict[str, Any]] = []

    def submit_mission(
        self,
        project_id: str,
        title: str,
        phases: list[dict[str, Any]],
        *,
        actor_id: str = "dot",
        idempotency_key: str = "",
    ) -> dict[str, Any]:
        if idempotency_key and (project_id, idempotency_key) in self.missions:
            return {**self.missions[(project_id, idempotency_key)], "idempotent_replay": True}

        runnable: list[dict[str, Any]] = []
        partitioned_blockers: list[DecisionBlocker] = []
        for idx, ph in enumerate(phases, 1):
            gate = str(ph.get("human_gate") or "none").strip().lower()
            if gate not in ("", "none"):
                b = DecisionBlocker(
                    blocker_id=f"blk_{len(self.blockers) + 1}",
                    project_id=project_id,
                    gate_type=gate,
                    audience=str(ph.get("audience") or ("client" if gate == "client_confirm" else "owner")),
                    title=str(ph.get("title") or f"Phase {idx} Gate"),
                    required_action=str(ph.get("required_action") or "Approve gate in Decision Inbox"),
                )
                self.blockers.append(b)
                partitioned_blockers.append(b)
            else:
                runnable.append({**ph, "status": "runnable"})

        mission = {
            "project_id": project_id,
            "title": title,
            "actor_id": actor_id,
            "runnable_count": len(runnable),
            "blocked_count": len(partitioned_blockers),
            "status": "queued" if runnable else ("waiting_human" if partitioned_blockers else "handover_ready"),
            "stop_markers": [
                f"[FORGE_MILESTONE_COMPLETE:{project_id}]",
                f"[FORGE_NEEDS_HUMAN:{project_id}]",
            ],
            "idempotent_replay": False,
        }
        if idempotency_key:
            self.missions[(project_id, idempotency_key)] = mission
        self.blackboard.append(
            {"id": len(self.blackboard) + 1, "project_id": project_id, "actor_id": actor_id, "kind": "plan", "summary": title}
        )
        return mission

    def record_test_run(
        self,
        project_id: str,
        tier: str,
        *,
        passed: int,
        failed: int = 0,
        blocked: int = 0,
        environment_tag: str = "DEMO",
        reconciliation_note: str = "",
    ) -> TestTierRecord:
        if tier not in VALID_TEST_TIERS:
            raise ValueError(f"Unknown test tier: {tier}")
        if tier == "native_simulator" and passed > 0 and environment_tag.upper() == "PREVIEW_TEST":
            raise ValueError("Honesty gate: native_simulator cannot pass under PREVIEW_TEST")
        prev = self.test_ledger.get((project_id, tier))
        drift = False
        reason = ""
        if prev is not None and passed < prev.passed and not reconciliation_note.strip():
            drift = True
            reason = f"Metric drift on {tier}: {prev.passed} -> {passed} without reconciliation_note"
        rec = TestTierRecord(
            tier=tier,
            passed=passed,
            failed=failed,
            blocked=blocked,
            cumulative_unique=max(passed + failed + blocked, prev.cumulative_unique if prev else 0),
            environment_tag=environment_tag.upper(),
            reconciliation_note=reconciliation_note,
            drift_detected=drift,
            drift_reason=reason,
        )
        self.test_ledger[(project_id, tier)] = rec
        return rec

    def acquire_lease(
        self,
        project_id: str,
        actor_id: str,
        branch: str = "main",
        *,
        ttl_s: float = 1800.0,
        now: float | None = None,
    ) -> tuple[bool, ActorLease | None, str]:
        t = time.monotonic() if now is None else now
        key = (project_id, branch)
        cur = self.leases.get(key)
        if cur and cur.active and cur.expires_at >= t:
            if cur.actor_id != actor_id:
                return False, cur, f"conflict: held by {cur.actor_id}"
            cur.generation += 1
            cur.expires_at = t + ttl_s
            return True, cur, "renewed"
        lease = ActorLease(
            lease_id=f"lse_{len(self.leases) + 1}",
            project_id=project_id,
            actor_id=actor_id,
            worktree_or_branch=branch,
            generation=1,
            expires_at=t + ttl_s,
            active=True,
        )
        self.leases[key] = lease
        return True, lease, "acquired"

    def build_client_report(self, project_id: str, milestones: list[str]) -> dict[str, Any]:
        safe_milestones = [sanitize_for_client(m) for m in milestones]
        client_blockers = [
            sanitize_for_client(b.title)
            for b in self.blockers
            if b.project_id == project_id and b.status == "open" and b.audience == "client"
        ]
        return {
            "project_id": project_id,
            "audience": "client",
            "sanitized": True,
            "milestones": safe_milestones,
            "client_confirmations": client_blockers,
        }
