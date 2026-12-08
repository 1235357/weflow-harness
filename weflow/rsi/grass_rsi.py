"""WeFlow-Harness v5.4.0 — Factual Grass Runtime RSI Diagnostics & Prescriptions.

Computes observable IM/operational quality metrics (sender_unknown_rate, pending approval backlog,
unmapped project repositories) and emits strictly proposal-only prescriptions. Never modifies code automatically.
"""
from __future__ import annotations

from typing import Any


class GrassRSIDiagnostician:
    """Computes read-only RSI health metrics and bounded prescriptions from Grass runtime telemetry."""

    POLICY = "仅生成审计提案（proposal_only），不自动修改生产代码，须经人工审批。"

    @classmethod
    def analyze(
        cls,
        user_messages: list[dict[str, Any]] | None = None,
        *,
        pending_approvals: int = 0,
        projects: list[dict[str, Any]] | None = None,
        unknown_rate_threshold: float = 0.30,
    ) -> dict[str, Any]:
        msgs = list(user_messages or [])
        total = len(msgs)
        unk = sum(
            1
            for m in msgs
            if (m.get("sender_id") in ("", "unknown", None) and m.get("sender_name") in ("", "unknown", None))
        )
        unk_rate = round(unk / total, 4) if total > 0 else 0.0

        unmapped: list[str] = []
        for p in projects or []:
            repos = p.get("repositories") or []
            if not repos:
                pid = str(p.get("project_id") or p.get("name") or "")
                if pid:
                    unmapped.append(pid)

        metrics = {
            "total_user_msgs": total,
            "sender_unknown_msgs": unk,
            "sender_unknown_rate": unk_rate,
            "event_bus_pending_approvals": max(0, int(pending_approvals)),
            "unmapped_project_repos": unmapped,
        }

        prescriptions: list[dict[str, Any]] = []
        if unk_rate > unknown_rate_threshold:
            prescriptions.append({
                "kind": "identity_grounding",
                "title": "群聊 UIA 匿名发送者占比偏高：引导 1:1 私聊建档或扩展昵称解析",
                "priority": "high",
                "safety": "proposal_only",
                "evidence": {"sender_unknown_rate": unk_rate, "sample": total},
            })
        if unmapped:
            prescriptions.append({
                "kind": "project_registry_gap",
                "title": "补全项目 GitHub/本地仓库映射以消除研发汇报盲区",
                "priority": "medium",
                "safety": "proposal_only",
                "evidence": unmapped,
            })
        if int(pending_approvals) > 5:
            prescriptions.append({
                "kind": "approval_backlog",
                "title": "主动外发事件待审批积压超过阈值：建议人工集中批复并开启规则防抖",
                "priority": "medium",
                "safety": "proposal_only",
                "evidence": {"pending_approvals": int(pending_approvals)},
            })

        return {
            "ok": True,
            "policy": cls.POLICY,
            "rsi_metrics": metrics,
            "prescriptions": prescriptions,
        }
