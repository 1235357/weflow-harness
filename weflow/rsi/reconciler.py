"""Closed-Loop Self-Verifying RSI Reconciler (WeFlow-Harness v5.10.0)."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any


def _count(value: Any) -> int | None:
    """An unknown counter is neither a zero nor a reason to skip other checks."""
    if type(value) is int:
        return value if 0 <= value <= 2**63 - 1 else None
    if isinstance(value, str) and 0 < len(value) <= 19 and value.isascii() and value.isdecimal():
        return _count(int(value))
    return None


class ClosedLoopRSIReconciler:
    """Deterministic 0-Token verifier that auto-closes healed RSI proposals and releases watermark brakes."""

    PREDICATES: dict[str, Callable[[dict[str, Any]], str | None]] = {
        "rsi_loopforge_prescriptions_review": lambda sig: (
            "0-Token verified: loopforge_pending_prescriptions == 0"
            if _count(sig.get("loopforge_pending_prescriptions")) == 0
            else None
        ),
        "rsi_node15_aigc_worker_blueprint": lambda sig: (
            "0-Token verified: node15_worker_online == True"
            if sig.get("node15_worker_online") is True
            else None
        ),
        "rsi_grass_schedule_self_heal": lambda sig: (
            f"0-Token verified: grass_health_ok == True & latest {int(sig['grass_recent_schedule_runs'])} scheduler runs 100% success"
            if (
                sig.get("grass_health_ok") is True
                and sig.get("grass_recent_schedule_fails") is not None
                and _count(sig["grass_recent_schedule_fails"]) == 0
                and (_count(sig.get("grass_recent_schedule_runs")) or 0) >= 1
            )
            else None
        ),
        "rsi_wechat_popout_window_needed": lambda sig: (
            f"0-Token verified: Windows WeChat popout window active (count={int(sig['wechat_popout_count'])})"
            if sig.get("wechat_window_found") is True and (_count(sig.get("wechat_popout_count")) or 0) >= 1
            else None
        ),
        "rsi_systemd_unit_recovery": lambda sig: (
            "0-Token verified: 0 failed systemd units"
            if "failed_systemd_units" in sig
            and isinstance(sig["failed_systemd_units"], list)
            and len(sig["failed_systemd_units"]) == 0
            else None
        ),
        "rsi_wallmock_issue17_4k_separation": lambda sig: (
            f"0-Token verified: {int(sig['wallmock_manifests_count'])} Issue #17 4K/Preview manifests generated"
            if "wallmock_manifests_count" in sig and (_count(sig["wallmock_manifests_count"]) or 0) >= 1
            else None
        ),
        "rsi_agentcontinue_worker_relay_federation": lambda sig: (
            f"0-Token verified: federated_agents_online == {int(sig['federated_agents_online'])} >= 1"
            if "federated_agents_online" in sig and (_count(sig["federated_agents_online"]) or 0) >= 1
            else None
        ),
        "rsi_research_worktree_checkpoint_audit": lambda sig: (
            f"0-Token verified: readonly research worktree audit {sig.get('research_audit_id', 'reported')} fresh, zero_dirty_mutation=True"
            if sig.get("research_audit_fresh") is True and sig.get("research_audit_zero_mutation") is True
            else None
        ),
        "rsi_b2b_hongmeiren_crm_pulse": lambda sig: (
            f"0-Token verified: B2B CRM pulse {sig.get('b2b_crm_pulse_id', 'reported')} fresh, approval_gate_respected=True, rbac_isolated=True"
            if (
                sig.get("b2b_crm_pulse_fresh") is True
                and sig.get("b2b_crm_pulse_approval_gated") is True
                and sig.get("b2b_crm_pulse_rbac_isolated") is True
            )
            else None
        ),
    }

    @classmethod
    def reconcile(
        cls,
        open_proposals: list[dict[str, Any]],
        signals: dict[str, Any],
        *,
        max_open_proposals: int = 6,
        prior_verified_keys: set[str] | None = None,
    ) -> dict[str, Any]:
        """Evaluate open proposals against live signals and collapse duplicate flapping items."""
        verified_keys = {
            str(p.get("dedupe_key", ""))
            for p in open_proposals
            if str(p.get("status", "")) == "resolved_verified" and p.get("dedupe_key")
        }
        if prior_verified_keys:
            verified_keys.update(str(k) for k in prior_verified_keys if k)

        resolved_items: list[dict[str, Any]] = []
        superseded_items: list[dict[str, Any]] = []
        remaining_open: list[dict[str, Any]] = []

        for prop in open_proposals:
            status = str(prop.get("status", "proposed"))
            if status not in ("proposed", "approved"):
                continue
            dkey = str(prop.get("dedupe_key", ""))
            pred = cls.PREDICATES.get(dkey)
            evidence = pred(signals) if pred is not None else None
            if evidence:
                if dkey in verified_keys:
                    item = {**prop, "status": "superseded", "evidence": f"collapsed_duplicate: {evidence}"}
                    superseded_items.append(item)
                    resolved_items.append(item)
                else:
                    verified_keys.add(dkey)
                    resolved_items.append(
                        {
                            **prop,
                            "status": "resolved_verified",
                            "evidence": evidence,
                        }
                    )
            else:
                remaining_open.append(dict(prop))

        open_before = len(resolved_items) + len(remaining_open)
        open_after = len(remaining_open)
        brake_released = bool(open_before >= max_open_proposals and open_after < max_open_proposals)
        return {
            "ok": True,
            "reconciled_count": len(resolved_items),
            "reconciled_ids": [p.get("proposal_id", "") for p in resolved_items],
            "resolved_items": resolved_items,
            "superseded_items": superseded_items,
            "remaining_open": remaining_open,
            "open_before": open_before,
            "open_after": open_after,
            "brake_released": brake_released,
        }
