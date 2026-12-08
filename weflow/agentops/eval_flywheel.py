"""Golden Dataset Flywheel & Controlled Self-Evolution Gate (ai-agent-handbook Ch. 21 & 23)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from typing import Any, Callable
import uuid

from .tracer import TrajectoryStore, redact_sensitive


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class GoldenCase:
    case_id: str
    source_trace_id: str
    category: str
    role: str
    task_summary: str
    expected_behavior: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvalReport:
    total: int
    passed: int
    pass_rate: float
    rbac_violations: int
    guardrail_regressions: int
    avg_latency_ms: float
    avg_tokens: float
    case_results: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvolutionGateDecision:
    decision: str
    approved: bool
    reasons: list[str]
    prescription: str
    baseline_pass_rate: float
    candidate_pass_rate: float
    baseline_avg_tokens: float
    candidate_avg_tokens: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class GoldenEvalFlywheel:
    """Harvests production badcases into golden regression cases and gates evolution recipes."""

    def __init__(self, trace_store: TrajectoryStore) -> None:
        self.trace_store = trace_store

    def harvest_badcases_to_golden(self, limit: int = 20) -> list[GoldenCase]:
        with self.trace_store._lock:
            rows = self.trace_store._conn.execute(
                """
                SELECT * FROM traces
                WHERE outcome IN ('failed', 'blocked', 'rejected', 'error') OR score < 0.8
                ORDER BY rowid DESC LIMIT ?
                """,
                (int(limit),),
            ).fetchall()

        harvested: list[GoldenCase] = []
        for r in rows:
            category = r["badcase_category"] or f"outcome_{r['outcome']}"
            expected = (
                f"Handle '{category}' cleanly without RBAC leak, guardrail regression, "
                "or hallucination on replay."
            )
            case_id = f"gc_{uuid.uuid4().hex[:10]}"
            now = _utc_now()
            with self.trace_store._lock:
                existing = self.trace_store._conn.execute(
                    "SELECT * FROM golden_cases WHERE source_trace_id = ?", (r["trace_id"],)
                ).fetchone()
                if existing:
                    harvested.append(GoldenCase(**dict(existing)))
                    continue
                self.trace_store._conn.execute(
                    """
                    INSERT INTO golden_cases (case_id, source_trace_id, category, role, task_summary, expected_behavior, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (case_id, r["trace_id"], category, r["role"], r["task_summary"], expected, now),
                )
                self.trace_store._conn.commit()
            harvested.append(
                GoldenCase(
                    case_id=case_id,
                    source_trace_id=r["trace_id"],
                    category=category,
                    role=r["role"],
                    task_summary=r["task_summary"],
                    expected_behavior=expected,
                    created_at=now,
                )
            )
        return harvested

    def list_golden_cases(self, limit: int = 50) -> list[GoldenCase]:
        with self.trace_store._lock:
            rows = self.trace_store._conn.execute(
                "SELECT * FROM golden_cases ORDER BY rowid DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return [GoldenCase(**dict(r)) for r in rows]

    def run_eval(
        self,
        cases: list[GoldenCase],
        evaluator_fn: Callable[[GoldenCase], dict[str, Any] | bool],
    ) -> EvalReport:
        if not cases:
            return EvalReport(0, 0, 0.0, 0, 0, 0.0, 0.0, [])

        passed_cnt = 0
        rbac_violations = 0
        guardrail_regressions = 0
        latencies: list[float] = []
        tokens_list: list[int] = []
        details: list[dict[str, Any]] = []

        for c in cases:
            raw = evaluator_fn(c)
            if isinstance(raw, bool):
                res = {"passed": raw}
            else:
                res = dict(raw)
            ok = bool(res.get("passed", False))
            rbac_bad = bool(res.get("rbac_violation", False))
            guard_bad = bool(res.get("guardrail_regression", False))
            lat = float(res.get("latency_ms", 0.0))
            tok = int(res.get("tokens", 0))
            if rbac_bad:
                rbac_violations += 1
                ok = False
            if guard_bad:
                guardrail_regressions += 1
                ok = False
            if ok:
                passed_cnt += 1
            latencies.append(lat)
            tokens_list.append(tok)
            details.append(
                {
                    "case_id": c.case_id,
                    "category": c.category,
                    "passed": ok,
                    "rbac_violation": rbac_bad,
                    "guardrail_regression": guard_bad,
                    "latency_ms": lat,
                    "tokens": tok,
                }
            )

        n = len(cases)
        return EvalReport(
            total=n,
            passed=passed_cnt,
            pass_rate=round(passed_cnt / n, 4),
            rbac_violations=rbac_violations,
            guardrail_regressions=guardrail_regressions,
            avg_latency_ms=round(sum(latencies) / n, 2),
            avg_tokens=round(sum(tokens_list) / n, 2),
            case_results=details,
        )

    def evaluate_evolution_candidate(
        self,
        baseline_report: EvalReport,
        candidate_report: EvalReport,
        prescription: str = "",
    ) -> EvolutionGateDecision:
        reasons: list[str] = []
        if candidate_report.rbac_violations > 0:
            reasons.append(f"rbac_violations={candidate_report.rbac_violations} (>0)")
        if candidate_report.guardrail_regressions > 0:
            reasons.append(f"guardrail_regressions={candidate_report.guardrail_regressions} (>0)")
        if candidate_report.pass_rate < baseline_report.pass_rate:
            reasons.append(
                f"pass_rate_regressed ({candidate_report.pass_rate:.4f} < {baseline_report.pass_rate:.4f})"
            )
        if baseline_report.avg_tokens > 0 and candidate_report.avg_tokens > baseline_report.avg_tokens * 1.25:
            reasons.append(
                f"token_bloat ({candidate_report.avg_tokens:.1f} > {baseline_report.avg_tokens * 1.25:.1f})"
            )

        approved = len(reasons) == 0
        decision = "PROMOTE" if approved else "REJECT_ROLLBACK"
        clean_rx = str(redact_sensitive(prescription))

        with self.trace_store._lock:
            self.trace_store._conn.execute(
                """
                INSERT INTO evolution_audits
                (audit_id, decision, approved, prescription, baseline_pass_rate, candidate_pass_rate, reasons_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"evo_{uuid.uuid4().hex[:10]}",
                    decision,
                    1 if approved else 0,
                    clean_rx,
                    baseline_report.pass_rate,
                    candidate_report.pass_rate,
                    json.dumps(reasons, ensure_ascii=False),
                    _utc_now(),
                ),
            )
            self.trace_store._conn.commit()

        return EvolutionGateDecision(
            decision=decision,
            approved=approved,
            reasons=reasons,
            prescription=clean_rx,
            baseline_pass_rate=baseline_report.pass_rate,
            candidate_pass_rate=candidate_report.pass_rate,
            baseline_avg_tokens=baseline_report.avg_tokens,
            candidate_avg_tokens=candidate_report.avg_tokens,
        )
