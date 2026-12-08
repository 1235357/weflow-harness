"""Phase M / WeFlow-Harness v5.6.0 unit tests: Ecosystem Observatory, Self-Healing Sentinels & AgentContinue v4.5.0."""
from __future__ import annotations

from pathlib import Path

import weflow
from weflow import (
    AGENT_CONTINUE_V45_RELAY_SPEC,
    HybridRAGStore,
    MultimodalStudio,
    ResearchEnterpriseObservatory,
    SocialDistributionHub,
    SystemdHealthSentinel,
    WeChatGatewayHealthDiagnostic,
    WeFlowMCPServer,
)
from weflow.forge_bridge import AGENT_CONTINUE_PROFILES


def test_v56_version_and_agentcontinue_v45_relay_contract(tmp_path: Path):
    ver_tuple = tuple(int(p) for p in weflow.__version__.split("."))
    assert ver_tuple >= (5, 6, 0)
    assert AGENT_CONTINUE_V45_RELAY_SPEC["product"] == "AgentContinue v4.5.0"
    assert "cloudflare-worker" in AGENT_CONTINUE_V45_RELAY_SPEC["relay_providers"]
    assert AGENT_CONTINUE_V45_RELAY_SPEC["cloudflare_worker_relay"]["chunk_bytes"] == 262144
    joined = " | ".join(p.product for p in AGENT_CONTINUE_PROFILES)
    assert "v4.5.0" in joined
    assert "v4.4.0" in joined

    # Preserve local 30-tool WeFlowMCPServer contract
    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) == 30


def test_v56_wechat_gateway_and_systemd_sentinels():
    popout = WeChatGatewayHealthDiagnostic.diagnose({
        "wechat": {"wechat_running": True, "exe_version": "4.2.1.11", "window_found": False},
        "receiver": {"popout_windows": {"windows": [], "managed": {}}, "events_collected": 55},
        "queue": {"inbound": {"completed": 215}, "outbound_total": 51},
    })
    assert popout["state"] == "popout_window_required"
    assert popout["popout_window_count"] == 0
    assert "409" in popout["diagnosis"]

    ok = WeChatGatewayHealthDiagnostic.diagnose({
        "wechat": {"wechat_running": True, "window_found": True},
        "receiver": {"popout_windows": {"windows": [{"title": "自适应"}], "managed": {}}},
    })
    assert ok["state"] == "healthy_background_ready"

    assert SystemdHealthSentinel.classify("forge-api", "active") == "healthy"
    assert SystemdHealthSentinel.classify("jinhong-queue-builder", "inactive") == "oneshot_idle"
    assert SystemdHealthSentinel.classify("jinhong-queue-builder", "failed") == "failed"
    assert SystemdHealthSentinel.classify("spartina-video-backend", "inactive", standalone_port_alive=True) == "standalone_port_active"


def test_v56_research_enterprise_observatory_alerts():
    summary = ResearchEnterpriseObservatory.summarize_rsi_signals(
        repos=[
            {"name": "CurvatureLab", "dirty_files": 0},
            {"name": "Spartina-Earth", "dirty_files": 13},
            {"name": "Ophthalmic-Digital-Twin", "dirty_files": 3},
            {"name": "fractal", "dirty_files": 1},
        ],
        services=[
            {"service_id": "comfyui-gpu3", "alive": True},
            {"service_id": "spartina-video-studio-api", "alive": False},
        ],
        systemd_units=[{"unit": "jinhong-queue-builder", "classification": "failed"}],
        wechat_status={"wechat": {"wechat_running": True, "window_found": False}, "receiver": {"popout_windows": {"windows": []}}},
    )
    assert summary["repos_total"] == 4
    assert len(summary["dirty_repos"]) == 3
    assert summary["failed_units"] == ["jinhong-queue-builder"]
    assert summary["down_services"] == ["spartina-video-studio-api"]
    assert summary["wechat_state"] == "popout_window_required"
    assert set(summary["alerts"]) == {
        "systemd_unit_recovery",
        "aigc_service_recovery",
        "wechat_popout_window_needed",
        "research_worktree_checkpoint_audit",
    }
