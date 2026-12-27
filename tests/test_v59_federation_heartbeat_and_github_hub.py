"""Phase P / WeFlow-Harness v5.9.0 unit tests: AgentContinueFederationBridge, CLI Heartbeat & Federation RSI Reconciler."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from unittest.mock import patch

import weflow
from weflow import (
    AgentContinueFederationBridge,
    ClosedLoopRSIReconciler,
    HybridRAGStore,
    MultimodalStudio,
    SocialDistributionHub,
    WeFlowMCPServer,
)
from weflow.cli import main as cli_main


def test_v59_version_and_30_local_mcp_tools_preserved(tmp_path: Path):
    ver_tuple = tuple(int(p) for p in weflow.__version__.split("."))
    assert ver_tuple >= (5, 9, 0)
    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) >= 30


def test_v59_reconciler_closes_agentcontinue_federation_proposal():
    props = [
        {"proposal_id": "p_fed", "dedupe_key": "rsi_agentcontinue_worker_relay_federation", "status": "proposed"},
        {"proposal_id": "p_wx", "dedupe_key": "rsi_wechat_popout_window_needed", "status": "proposed"},
    ]
    rec0 = ClosedLoopRSIReconciler.reconcile(props, {"federated_agents_online": 0, "wechat_window_found": False})
    assert rec0["reconciled_count"] == 0

    rec1 = ClosedLoopRSIReconciler.reconcile(props, {"federated_agents_online": 1, "wechat_window_found": False})
    assert rec1["reconciled_count"] == 1
    assert rec1["resolved_items"][0]["dedupe_key"] == "rsi_agentcontinue_worker_relay_federation"
    assert "federated_agents_online == 1 >= 1" in rec1["resolved_items"][0]["evidence"]


def test_v59_agentcontinue_federation_bridge_probe_and_register():
    captured: list[dict] = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=8.0):
        url = req if isinstance(req, str) else req.full_url
        if url.endswith("/readyz"):
            captured.append({"stage": "readyz", "url": url})
            return _FakeResp({
                "ok": True,
                "ready": True,
                "paused": False,
                "tools": 26,
                "tunnelMode": "openai",
                "mcpUrl": "https://agent-continue-relay.zhentongye2028.workers.dev/mcp",
            })
        captured.append({"stage": "register", "url": url, "body": json.loads(req.data.decode("utf-8"))})
        return _FakeResp({"agent_id": "agentcontinue-win-v45", "agent_type": "agentcontinue", "status": "online"})

    bridge = AgentContinueFederationBridge(forge_register_url="https://forge.example.test/api/v1/federation/agents/register")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = bridge.probe_and_register()

    assert res["ok"] is True
    assert res["registered"] is True
    assert res["forge_response"]["status"] == "online"
    assert captured[1]["body"]["transport"] == "cloudflare_worker_relay"
    assert captured[1]["body"]["host_origin"] == "https://agent-continue-relay.zhentongye2028.workers.dev/mcp"


def test_v59_cli_federation_heartbeat_dry_run(capsys):
    readyz_payload = {
        "ok": True,
        "ready": True,
        "paused": False,
        "tools": 26,
        "tunnelMode": "openai",
        "mcpUrl": "https://agent-continue-relay.zhentongye2028.workers.dev/mcp",
    }

    class _FakeResp:
        status = 200
        def read(self): return json.dumps(readyz_payload).encode("utf-8")
        def __enter__(self): return self
        def __exit__(self, *a): return False

    with patch("urllib.request.urlopen", return_value=_FakeResp()):
        rc = cli_main(["federation-heartbeat", "--dry-run"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["dry_run"] is True
    assert out["payload"]["agent_id"] == "agentcontinue-win-v45"
