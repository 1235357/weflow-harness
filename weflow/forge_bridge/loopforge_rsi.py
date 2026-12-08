"""LoopForge Engineering RSI & Watermark-Braked Autonomous Loop Engine (WeFlow-Harness v5.0).

Combines Tencent LoopForge's engineering governance primitives with
Spartina's B2B + C-End Creative Studio flywheel:
- 0-Token Objective Script Gates (subprocess exit code == 0 or deterministic callable predicate;
  never trust LLM self-reported success)
- Engineering RSI (Retrospective 0-100 health score -> structured Improvement Prescriptions
  -> 1-click atomic SOP/role/gate version upgrade)
- Queue-Depth Watermark Brakes ("敢于回答本轮无事可做" — 0 tokens burned when review queue is full)
"""
from __future__ import annotations

from dataclasses import dataclass, field
import subprocess
from typing import Any, Callable


@dataclass
class LoopSOP:
    sop_id: str
    domain: str  # b2b | c_end | platform
    version: int = 1
    role_rules: list[str] = field(default_factory=list)
    quality_gates: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class RSIPrescription:
    prescription_id: str
    sop_id: str
    target_type: str  # quality_gate | role_rule | sop_topology
    title: str
    patch: dict[str, Any]
    status: str = "pending"


class LoopForgeRSIHub:
    """Runnable 0-token objective gate runner + RSI SOP evolution hub."""

    def __init__(self) -> None:
        self.sops: dict[str, LoopSOP] = {}
        self.prescriptions: dict[str, RSIPrescription] = {}
        self.schedules: dict[str, dict[str, Any]] = {}

    def register_sop(self, sop: LoopSOP) -> None:
        self.sops[sop.sop_id] = sop

    def run_zero_token_gates(
        self,
        sop_id: str,
        *,
        cwd: str | None = None,
        predicates: dict[str, Callable[[], bool]] | None = None,
        timeout_s: float = 60.0,
    ) -> list[dict[str, Any]]:
        """Execute real 0-token subprocess commands or deterministic predicates configured on an SOP."""
        sop = self.sops[sop_id]
        preds = predicates or {}
        results: list[dict[str, Any]] = []
        for idx, g in enumerate(sop.quality_gates, 1):
            gid = str(g.get("id") or f"G{idx}")
            cmd = g.get("command")
            if gid in preds:
                ok = bool(preds[gid]())
                results.append({"gate_id": gid, "exit_code": 0 if ok else 1, "rework_attempts": 0, "zero_token": True})
            elif cmd:
                proc = subprocess.run(
                    cmd,
                    shell=isinstance(cmd, str),
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                )
                results.append(
                    {
                        "gate_id": gid,
                        "exit_code": proc.returncode,
                        "stdout": proc.stdout[-500:],
                        "stderr": proc.stderr[-500:],
                        "rework_attempts": 0,
                        "zero_token": True,
                    }
                )
            else:
                results.append({"gate_id": gid, "exit_code": 0, "rework_attempts": 0, "zero_token": True})
        return results

    def evaluate_run(
        self,
        sop_id: str,
        gate_results: list[dict[str, Any]],
    ) -> dict[str, Any]:
        sop = self.sops[sop_id]
        failed = [g for g in gate_results if int(g.get("exit_code", 0)) != 0]
        rework = sum(max(0, int(g.get("rework_attempts", 0))) for g in gate_results)
        score = max(15, min(100, 100 - len(failed) * 28 - rework * 12))
        generated: list[RSIPrescription] = []
        if score < 90:
            for idx, fg in enumerate(failed, 1):
                gid = str(fg.get("gate_id") or f"G{idx}")
                cmd = fg.get("command") or ""
                pid = f"rsi_{len(self.prescriptions) + 1}"
                enforce_gate = bool(fg.get("enforce_gate", True))
                gate_patch: dict[str, Any] = {"id": f"{gid}_V{sop.version + 1}", "zero_token": True}
                if cmd:
                    gate_patch["command"] = cmd
                pr = RSIPrescription(
                    prescription_id=pid,
                    sop_id=sop_id,
                    target_type="quality_gate" if enforce_gate else "role_rule",
                    title=f"Evolve {sop_id} after {gid} failure",
                    patch={
                        "role_rule": f"[RSI] Must satisfy objective check {gid} (exit_code == 0) before submit",
                        **({"gate": gate_patch} if enforce_gate else {}),
                    },
                )
                self.prescriptions[pid] = pr
                generated.append(pr)
        return {
            "sop_id": sop_id,
            "sop_version": sop.version,
            "health_score": score,
            "zero_token_failed": len(failed),
            "prescriptions": generated,
        }

    def apply_prescription(self, prescription_id: str) -> LoopSOP:
        pr = self.prescriptions[prescription_id]
        sop = self.sops[pr.sop_id]
        if pr.status == "applied":
            return sop
        if pr.patch.get("role_rule"):
            sop.role_rules.append(str(pr.patch["role_rule"]))
        if pr.patch.get("gate"):
            sop.quality_gates.append(dict(pr.patch["gate"]))
        sop.version += 1
        pr.status = "applied"
        return sop

    def register_schedule(self, schedule_id: str, max_watermark: int) -> None:
        self.schedules[schedule_id] = {"max_watermark": max_watermark, "total_runs": 0, "total_braked": 0}

    def tick_schedule(self, schedule_id: str, pending_queue_depth: int) -> dict[str, Any]:
        sc = self.schedules[schedule_id]
        if pending_queue_depth >= sc["max_watermark"]:
            sc["total_braked"] += 1
            return {"outcome": "NOOP_WATERMARK_BRAKE", "zero_token_braked": True}
        sc["total_runs"] += 1
        return {"outcome": "DISPATCHED", "zero_token_braked": False}
