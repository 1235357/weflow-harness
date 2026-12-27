"""Phase Q / WeFlow-Harness v5.10.0 unit tests: Persistent Heartbeat Loop, 0-Mutation ResearchWorktreeAuditor, B2BCrmPulseBuilder & Anti-Flapping RSI Reconciler."""
from __future__ import annotations

import json
import subprocess
import urllib.error
from pathlib import Path
from unittest.mock import patch

import weflow
from weflow import (
    AgentContinueFederationBridge,
    B2BCrmPulseBuilder,
    ClosedLoopRSIReconciler,
    HybridRAGStore,
    MultimodalStudio,
    ResearchWorktreeAuditor,
    SocialDistributionHub,
    WeFlowMCPServer,
)
from weflow.cli import main as cli_main


def test_v510_version_and_30_local_mcp_tools_preserved(tmp_path: Path):
    ver_tuple = tuple(int(p) for p in weflow.__version__.split("."))
    assert ver_tuple >= (5, 10, 0)
    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) >= 30


def test_v510_persistent_heartbeat_loop_registers_keeps_alive_and_survives_transient_error(tmp_path: Path):
    calls: list[dict] = []
    readyz_payload = {
        "ok": True,
        "ready": True,
        "paused": False,
        "tools": 26,
        "tunnelMode": "openai",
        "mcpUrl": "https://agent-continue-relay.zhentongye2028.workers.dev/mcp",
    }

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    hb_attempt = {"n": 0}

    def fake_urlopen(req, timeout=8.0):
        url = req if isinstance(req, str) else req.full_url
        if url.endswith("/readyz"):
            calls.append({"stage": "readyz", "url": url})
            return _FakeResp(readyz_payload)
        body = json.loads(req.data.decode("utf-8"))
        calls.append({"stage": "forge", "url": url, "body": body})
        if url.endswith("/agents/register"):
            return _FakeResp({"agent_id": "agentcontinue-win-v45", "status": "online"})
        hb_attempt["n"] += 1
        if hb_attempt["n"] == 1:
            raise urllib.error.URLError("transient vpn blip")
        return _FakeResp({"agent_id": "agentcontinue-win-v45", "status": "online"})

    log_path = tmp_path / "heartbeat.jsonl"
    bridge = AgentContinueFederationBridge(forge_register_url="https://forge.example.test/api/v1/federation/agents/register")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        ticks = bridge.run_heartbeat_loop(
            interval_s=1.0,
            max_ticks=3,
            log_file=log_path,
            sleep_fn=lambda _: None,
        )

    assert len(ticks) == 3
    assert ticks[0]["ok"] is True and ticks[0]["registered"] is True
    assert ticks[1]["ok"] is False and "URLError" in ticks[1]["error"]
    assert ticks[2]["ok"] is True and ticks[2]["heartbeat"] is True
    assert log_path.is_file()
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 3


def test_v510_cli_federation_heartbeat_watch(tmp_path: Path, capsys):
    readyz_payload = {"ok": True, "ready": True, "paused": False, "tools": 26, "mcpUrl": "https://relay.example/mcp"}

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._raw = json.dumps(payload).encode("utf-8")
        def read(self): return self._raw
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout=8.0):
        url = req if isinstance(req, str) else req.full_url
        if url.endswith("/readyz"):
            return _FakeResp(readyz_payload)
        return _FakeResp({"agent_id": "agentcontinue-win-v45", "status": "online"})

    log_path = tmp_path / "cli_watch.jsonl"
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        with patch("time.sleep", return_value=None):
            rc = cli_main([
                "federation-heartbeat",
                "--forge-url", "https://forge.example.test/api/v1/federation/agents/register",
                "--watch",
                "--interval",
                "1",
                "--max-ticks",
                "2",
                "--log-file",
                str(log_path),
            ])
    assert rc == 0
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["registered"] is True
    assert json.loads(lines[1])["heartbeat"] is True

    # Simulate GUI/pythonw environment where sys.stdout is None
    log_none = tmp_path / "cli_watch_stdout_none.jsonl"
    with patch("sys.stdout", None), patch("urllib.request.urlopen", side_effect=fake_urlopen), patch("time.sleep", return_value=None):
        rc2 = cli_main([
            "federation-heartbeat",
            "--forge-url", "https://forge.example.test/api/v1/federation/agents/register",
            "--watch",
            "--interval",
            "1",
            "--max-ticks",
            "2",
            "--log-file",
            str(log_none),
        ])
    assert rc2 == 0
    assert len(log_none.read_text(encoding="utf-8").splitlines()) == 2


def test_v510_research_auditor_b2b_pulse_and_reconciler_dedupe_collapse(tmp_path: Path):
    repo = tmp_path / "CurvatureLab"
    repo.mkdir()
    subprocess.check_call(["git", "init", "-q"], cwd=repo)
    subprocess.check_call(["git", "config", "user.email", "ci@spartina.local"], cwd=repo)
    subprocess.check_call(["git", "config", "user.name", "CI"], cwd=repo)
    (repo / "a.py").write_text("v = 1\n", encoding="utf-8")
    subprocess.check_call(["git", "add", "a.py"], cwd=repo)
    subprocess.check_call(["git", "commit", "-qm", "init"], cwd=repo)
    (repo / "a.py").write_text("v = 2\n", encoding="utf-8")

    audit_dir = tmp_path / "audits"
    audit = ResearchWorktreeAuditor.audit_repos([repo], audit_dir=audit_dir)
    assert audit["readonly_audit_only"] is True
    assert audit["zero_dirty_mutation"] is True
    assert audit["dirty_repos"] == 1
    assert (repo / "a.py").read_text(encoding="utf-8") == "v = 2\n"

    pulse = B2BCrmPulseBuilder.build_pulse(
        project_snapshots={"ailan-dao": {"videos_total": 157}, "jinhong": {"open_prs": 10}, "taoyuan": {"open_blockers": 4}},
        audit_dir=audit_dir,
    )
    assert pulse["approval_gate_respected"] is True
    assert pulse["rbac_isolated"] is True
    assert pulse["external_messages_sent"] == 0
    assert len(pulse["pending_approval_actions"]) == 3

    props = [
        {"proposal_id": "p_fed_old", "dedupe_key": "rsi_agentcontinue_worker_relay_federation", "status": "resolved_verified"},
        {"proposal_id": "p_fed_dup", "dedupe_key": "rsi_agentcontinue_worker_relay_federation", "status": "proposed"},
        {"proposal_id": "p_res", "dedupe_key": "rsi_research_worktree_checkpoint_audit", "status": "proposed"},
        {"proposal_id": "p_b2b", "dedupe_key": "rsi_b2b_hongmeiren_crm_pulse", "status": "proposed"},
        {"proposal_id": "p_wx", "dedupe_key": "rsi_wechat_popout_window_needed", "status": "proposed"},
    ]
    rec = ClosedLoopRSIReconciler.reconcile(
        props,
        {
            "federated_agents_online": 1,
            "research_audit_fresh": True,
            "research_audit_id": audit["audit_id"],
            "research_audit_zero_mutation": True,
            "b2b_crm_pulse_fresh": True,
            "b2b_crm_pulse_id": pulse["pulse_id"],
            "b2b_crm_pulse_approval_gated": True,
            "b2b_crm_pulse_rbac_isolated": True,
        },
        max_open_proposals=4,
    )
    assert rec["open_after"] == 1
    assert rec["brake_released"] is True
    assert len(rec["superseded_items"]) == 1
    assert rec["superseded_items"][0]["proposal_id"] == "p_fed_dup"
    assert rec["remaining_open"][0]["dedupe_key"] == "rsi_wechat_popout_window_needed"
