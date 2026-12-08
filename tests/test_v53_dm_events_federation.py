"""End-to-end verification of WeFlow-Harness v5.3.0:
- Dual-scope 1:1 DM isolated context + global ACL & friend onboarding
- Event-driven proactive trigger bus with debounce and approval gating
- External Agent Federation Hub (Dot / Gemini / AgentContinue) & 24/7 RSI Engine
- 30-tool WeFlowMCPServer contract
"""
from __future__ import annotations

import json
from pathlib import Path

import weflow
from weflow.agentops import TrajectoryStore
from weflow.context_compiler import DynamicContextCompiler, ScratchpadOffloader
from weflow.distribution.connectors import SocialDistributionHub
from weflow.forge_bridge import AgentFederationClient, LocalFederationHub, LocalRSIEngine
from weflow.mcp_server import WeFlowMCPServer
from weflow.multimodal.studio import MultimodalStudio
from weflow.rag.engine import HybridRAGStore
from weflow.wechat import ContactDirectory, ProactiveEventBus


def test_v53_contact_dm_isolation_and_proactive_events(tmp_path: Path):
    cd = ContactDirectory(tmp_path / "contacts.db")
    res_a = cd.on_friend_accepted("wx_client_a", "Client A", trust_tier="client_verified", bound_projects=["hongmeiren"])
    res_b = cd.on_friend_accepted("wx_staff_b", "Staff B", trust_tier="internal", bound_projects=["spartina-forge"])

    assert res_a["dm_conversation_id"] == "dm:wx_client_a"
    assert res_a["scopes"]["private_namespaces"] == ["dm:wx_client_a"]
    assert "global:internal" not in res_a["scopes"]["global_namespaces"]
    assert "global:internal" in res_b["scopes"]["global_namespaces"]
    assert "dm:wx_client_a" not in res_b["scopes"]["all_namespaces"]

    eb = ProactiveEventBus(tmp_path / "events.db")
    eb.upsert_rule("r1", "forge.task.*", "自适应", min_severity="warn", debounce_s=60, require_approval=False)
    eb.upsert_rule("r2", "crm.*", "艾岚岛红美人", min_severity="info", debounce_s=60, require_approval=True)

    delivered: list[str] = []
    out1 = eb.emit_event("forge.task.done", "Build Green", severity="warn", event_key="k1", enqueue_fn=lambda c, t, m: delivered.append(t) or "q1")
    out2 = eb.emit_event("forge.task.done", "Build Green", severity="warn", event_key="k1", enqueue_fn=lambda c, t, m: delivered.append(t) or "q2")
    out_hold = eb.emit_event("crm.lead", "New Lead", severity="info", enqueue_fn=lambda c, t, m: delivered.append(t) or "q3")

    assert out1["dispatches"][0]["status"] == "dispatched"
    assert out2["dispatches"][0]["status"] == "debounced"
    assert out_hold["dispatches"][0]["status"] == "pending_approval"
    assert len(delivered) == 1
    eb.close()
    cd.close()


def test_v53_federation_hub_rsi_and_30_mcp_tools(tmp_path: Path):
    assert tuple(int(p) for p in weflow.__version__.split(".")) >= (5, 3, 0)
    clock_t = [1_700_000_000.0]
    hub = LocalFederationHub(tmp_path / "fed.db", clock=lambda: clock_t[0])
    hub.register_agent("dot-win", "dot", ["social_browser", "computer_use"])
    hub.enqueue_work("Post RedNote Promo", kind="social_computer_use", required_capabilities=["social_browser"], lease_ttl_s=60)
    hub.enqueue_work("CUDA Bench", kind="coding_pr", required_capabilities=["cuda"], priority=99)

    claim = hub.claim_work("dot-win")
    assert claim is not None
    assert claim["title"] == "Post RedNote Promo"

    clock_t[0] += 70.0
    assert hub.reclaim_expired() == 1
    claim2 = hub.claim_work("dot-win")
    assert claim2 is not None
    done = hub.complete_work(claim2["work_id"], "dot-win", claim2["lease_token"], summary="Posted", proof_urls=["https://xiaohongshu.com/1"])
    assert done["status"] == "completed"

    profiles = AgentFederationClient().compatibility_matrix()
    assert len(profiles) == 3
    assert any("AgentContinue" in p["product"] for p in profiles)

    rsi = LocalRSIEngine(tmp_path / "rsi.db", max_open=2)
    r1 = rsi.run_cycle(trigger="test_idle", max_new=2)
    r2 = rsi.run_cycle(trigger="test_brake", max_new=2)
    assert r1["proposals_created"] == 2
    assert r2["brake_engaged"] is True

    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    compiler = DynamicContextCompiler(ScratchpadOffloader(tmp_path / "scratch"))
    trace_store = TrajectoryStore(tmp_path / "agentops.db")

    mcp = WeFlowMCPServer(
        rag=rag,
        studio=studio,
        dist=dist,
        compiler=compiler,
        trace_store=trace_store,
        contacts=ContactDirectory(tmp_path / "mcp_contacts.db"),
        event_bus=ProactiveEventBus(tmp_path / "mcp_events.db"),
        fed_hub=hub,
        rsi_engine=rsi,
    )
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    names = {t["name"] for t in tools}
    assert len(tools) == 30
    for expected in (
        "wechat_upsert_contact",
        "wechat_resolve_dm_context",
        "wechat_friend_accepted",
        "wechat_emit_proactive_event",
        "forge_federation_claim_work",
        "forge_rsi_trigger_cycle",
    ):
        assert expected in names

    call_rsi = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "forge_rsi_trigger_cycle", "arguments": {}}})
    assert call_rsi["result"]["isError"] is False
    parsed = json.loads(call_rsi["result"]["content"][0]["text"])
    assert "compatibility_matrix" in parsed

    hub.close()
    rsi.close()
