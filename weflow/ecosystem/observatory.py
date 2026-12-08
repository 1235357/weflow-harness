"""WeFlow-Harness v5.6.0 — Ecosystem Observatory, Self-Healing Sentinels & AgentContinue v4.5.0 Relay Spec."""
from __future__ import annotations

from typing import Any

AGENT_CONTINUE_V45_RELAY_SPEC: dict[str, Any] = {
    "product": "AgentContinue v4.5.0",
    "local_mcp_url": "http://127.0.0.1:39140/mcp",
    "readyz_url": "http://127.0.0.1:39140/readyz",
    "tools_count": 26,
    "node22_ws_hardening_commit": "13231d6",
    "relay_providers": (
        "cloudflare-worker",
        "openai",
        "cloudflare-quick",
        "cloudflare-named",
        "tailscale-funnel",
    ),
    "cloudflare_worker_relay": {
        "provider_id": "cloudflare-worker",
        "permanent_mcp_url_pattern": "https://<worker>.workers.dev/mcp",
        "outbound_ws_pattern": "wss://<worker>/relay/connect",
        "chunk_bytes": 262144,
        "keepalive_s": 25,
        "forced_headers": ("Host", "X-Agent-Continue-Relay: 1"),
        "scrubbed_headers": ("x-bridge-local-token", "x-agent-continue-ext-token"),
    },
}


class WeChatGatewayHealthDiagnostic:
    """Evaluates `:18765/api/v1/status` gateway telemetry into actionable background-send readiness."""

    @staticmethod
    def diagnose(payload: dict[str, Any] | None) -> dict[str, Any]:
        if not payload:
            return {
                "reachable": False,
                "state": "tunnel_unreachable",
                "popout_window_count": 0,
                "diagnosis": "Unable to reach Windows WeChat reverse gateway (:18765).",
            }
        wx = payload.get("wechat") or {}
        rx = payload.get("receiver") or {}
        q = payload.get("queue") or {}
        inbound = q.get("inbound") or {}
        popouts = rx.get("popout_windows") or {}
        popout_count = max(len(popouts.get("windows") or []), len(popouts.get("managed") or {}))
        running = bool(wx.get("wechat_running", False))
        window_found = bool(wx.get("window_found", False))

        if running and (window_found or popout_count > 0):
            state = "healthy_background_ready"
            diagnosis = "Weixin.exe and background popout chat window are ready for BACKGROUND_ONLY sends."
        elif running and not window_found and popout_count == 0:
            state = "popout_window_required"
            diagnosis = (
                "Weixin.exe is online, but popout_windows=0 / window_found=false (409 window_unavailable risk). "
                "Open a popout chat window in Weixin.exe to restore background send."
            )
        else:
            state = "wechat_not_running"
            diagnosis = "Reverse tunnel reachable, but Weixin.exe process is not running."

        return {
            "reachable": True,
            "state": state,
            "exe_version": str(wx.get("exe_version", "")),
            "wechat_running": running,
            "window_found": window_found,
            "popout_window_count": popout_count,
            "events_collected": int(rx.get("events_collected", 0)),
            "inbound_completed": int(inbound.get("completed", 0)),
            "outbound_total": int(q.get("outbound_total", 0)),
            "diagnosis": diagnosis,
        }


class SystemdHealthSentinel:
    """Classifies systemd service states honestly (distinguishing oneshot timers & standalone port servers)."""

    @staticmethod
    def classify(
        unit: str,
        active_state: str,
        *,
        oneshot_idle_units: frozenset[str] = frozenset({"jinhong-queue-builder"}),
        standalone_port_alive: bool = False,
    ) -> str:
        st = (active_state or "unknown").strip().lower()
        if st == "active":
            return "healthy"
        if st == "failed":
            return "failed"
        if unit in oneshot_idle_units and st == "inactive":
            return "oneshot_idle"
        if standalone_port_alive and st == "inactive":
            return "standalone_port_active"
        return st or "unknown"


class ResearchEnterpriseObservatory:
    """Unified RSI signal aggregator across research repos, AIGC microservices, systemd, and WeChat."""

    @staticmethod
    def summarize_rsi_signals(
        *,
        repos: list[dict[str, Any]],
        services: list[dict[str, Any]],
        systemd_units: list[dict[str, Any]],
        wechat_status: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        dirty_repos = [r["name"] for r in repos if int(r.get("dirty_files", 0)) > 0]
        down_services = [s["service_id"] for s in services if not bool(s.get("alive"))]
        failed_units = [u["unit"] for u in systemd_units if u.get("classification") == "failed"]
        wx_diag = WeChatGatewayHealthDiagnostic.diagnose(wechat_status)
        alerts: list[str] = []
        if failed_units:
            alerts.append("systemd_unit_recovery")
        if down_services:
            alerts.append("aigc_service_recovery")
        if wx_diag["state"] == "popout_window_required":
            alerts.append("wechat_popout_window_needed")
        if len(dirty_repos) >= 3:
            alerts.append("research_worktree_checkpoint_audit")
        return {
            "repos_total": len(repos),
            "dirty_repos": dirty_repos,
            "services_total": len(services),
            "down_services": down_services,
            "failed_units": failed_units,
            "wechat_state": wx_diag["state"],
            "alerts": alerts,
        }
