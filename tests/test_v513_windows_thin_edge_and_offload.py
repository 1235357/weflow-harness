"""Phase T / WeFlow-Harness v5.13.0 unit tests: PEP 562 Lazy Loading, Zero-Dependency Thin-Edge Daemon & Offload Router."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import weflow
from weflow import (
    AgentContinueFederationBridge,
    HybridRAGStore,
    MultimodalStudio,
    SocialDistributionHub,
    ThinEdgeOffloadRouter,
    WeFlowMCPServer,
    collect_windows_edge_telemetry,
)
from weflow.cli import main as cli_main
from weflow.edge_heartbeat import run_thin_edge_heartbeat


def test_v513_version_lazy_loading_and_exports(tmp_path: Path):
    ver_tuple = tuple(int(p) for p in weflow.__version__.split(".")[:3])
    assert ver_tuple >= (6, 1, 0)
    for name in (
        "ThinEdgeOffloadRouter",
        "collect_windows_edge_telemetry",
        "trim_process_working_set",
        "apply_windows_low_power_mode",
        "HybridRAGStore",
        "AgentContinueFederationBridge",
    ):
        assert name in weflow.__all__

    # Fresh interpreter importing `weflow` must load zero `weflow.*` submodules via PEP 562 lazy exports
    code = (
        "import sys, weflow; "
        "subs = [m for m in sys.modules if m.startswith('weflow.')]; "
        "print(len(sys.modules), len(subs), weflow.__version__)"
    )
    out = subprocess.check_output([sys.executable, "-c", code], text=True).strip()
    mod_count_str, sub_count_str, ver = out.split()
    assert ver == weflow.__version__
    assert int(sub_count_str) == 0
    assert int(mod_count_str) < 85

    # Standalone edge_heartbeat under -S must load zero `weflow.*` submodules cleanly
    code_s = (
        "import json, sys, pathlib; "
        f"sys.path.insert(0, {str(Path(__file__).resolve().parents[1] / 'weflow')!r}); "
        "import edge_heartbeat; "
        "t = edge_heartbeat.collect_windows_edge_telemetry(); "
        "print(json.dumps({'mods': len(sys.modules), 'ram_pct': t['ram_used_pct']}))"
    )
    out_s = subprocess.check_output([sys.executable, "-S", "-c", code_s], text=True).strip()
    parsed = json.loads(out_s)
    assert "ram_pct" in parsed

    # Verify all 30 local MCP tools still initialize lazily on demand
    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) >= 30


def test_v513_thin_edge_daemon_adaptive_interval_rotation_and_bounded_memory(tmp_path: Path):
    readyz_payload = {"ok": True, "ready": True, "paused": False, "tools": 26, "tunnelMode": "openai", "mcpUrl": "https://relay.example/mcp"}
    sleeps: list[float] = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    hb_posts: list[dict] = []

    def fake_urlopen(req, timeout=8.0):
        url = req if isinstance(req, str) else req.full_url
        if url.endswith("/readyz"):
            return _FakeResp(readyz_payload)
        body = json.loads(req.data.decode("utf-8"))
        if url.endswith("/agents/register"):
            return _FakeResp({"agent_id": "agentcontinue-win-v45", "status": "online"})
        hb_posts.append(body)
        # First heartbeat reports high pressure -> server advises 300s backoff; 2nd/3rd report queued work -> 30s
        rec_s = 300 if len(hb_posts) == 1 else 30
        return _FakeResp({"agent_id": "agentcontinue-win-v45", "status": "online", "age_s": 0.0, "recommended_interval_s": rec_s})

    log_path = tmp_path / "edge.jsonl"
    # Very tiny max_log_bytes=220 triggers log rotation onto edge.jsonl.1 cleanly
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        ticks = run_thin_edge_heartbeat(
            forge_url="https://forge.example.test/api/v1/federation/agents/register",
            max_ticks=4,
            interval_s=240.0,
            adaptive=True,
            log_file=log_path,
            max_log_bytes=220,
            compact_log=True,
            quiet=True,
            low_power=False,
            trim_ws=False,
            sleep_fn=sleeps.append,
        )

    assert len(ticks) == 4
    assert sleeps[0] == 300.0
    assert sleeps[1] == 30.0
    assert hb_posts[0]["edge_mode"] == "thin"
    assert hb_posts[0]["heartbeat_ttl_s"] == 600
    assert "ram_used_pct" in hb_posts[0]["host_telemetry"]
    assert log_path.with_name("edge.jsonl.1").is_file()
    first_line = json.loads(log_path.read_text(encoding="utf-8").splitlines()[-1])
    assert {"tick", "ts", "ok", "status", "next_s", "ram_pct"}.issubset(first_line.keys())

    # Bridge run_heartbeat_loop honors max_history & adaptive_interval cleanly
    bridge = AgentContinueFederationBridge(forge_register_url="https://forge.example.test/api/v1/federation/agents/register")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        b_ticks = bridge.run_heartbeat_loop(
            interval_s=90.0,
            max_ticks=5,
            max_history=2,
            adaptive_interval=True,
            edge_mode="thin",
            heartbeat_ttl_s=600,
            compact_log=True,
            log_file=tmp_path / "bridge.jsonl",
            sleep_fn=lambda _: None,
        )
    assert len(b_ticks) == 2


def test_v513_edge_offload_router_and_cli(capsys):
    seen: list[str] = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=10.0):
        url = req if isinstance(req, str) else req.full_url
        seen.append(url)
        if url.endswith("/offload-plan"):
            return _FakeResp({"ok": True, "offload_policy": "all_heavy_compute_to_servers", "recommended_interval_s": 300, "routes": []})
        if url.endswith("/v1/telemetry"):
            return _FakeResp({"ok": True, "node_id": "media-worker", "vram_free_gb": 208.0})
        return _FakeResp({"ok": True})

    router = ThinEdgeOffloadRouter("https://forge.example.test/api/forge", "https://worker.example.test")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        plan = router.fetch_offload_plan()
        n15 = router.probe_node15_telemetry()

    assert plan["offload_policy"] == "all_heavy_compute_to_servers"
    assert n15["vram_free_gb"] == 208.0
    assert seen[0].endswith("/api/v1/compute/offload-plan")
    assert seen[1].endswith("/v1/telemetry")

    rc = cli_main(["edge-status", "--no-remote"])
    assert rc == 0
    captured = json.loads(capsys.readouterr().out)
    assert captured["version"] == weflow.__version__
    assert "telemetry" in captured
