"""Zero-mock tests for WeFlow-Harness v5.2.0:
- aliyun/ai-agent-handbook Context Engineering (ScratchpadOffloader, ProgressiveSkillRegistry, DynamicContextCompiler)
- AgentOps Observability & Controlled Self-Evolution Flywheel (TrajectoryStore, GoldenEvalFlywheel)
- C-End Digital Product SKU Catalog & Series Promo Video Factory (studio.spartina.tech + Video MCP)
- 24-Tool JSON-RPC MCP Server & CLI subcommands
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from PIL import Image

import weflow
from weflow import (
    C_END_SKU_CATALOG,
    CEndSeriesVideoOrchestrator,
    DynamicContextCompiler,
    EvalReport,
    GoldenEvalFlywheel,
    HybridRAGStore,
    MultimodalStudio,
    ProgressiveSkillRegistry,
    ScratchpadOffloader,
    SocialDistributionHub,
    TrajectoryStore,
    WeFlowMCPServer,
    plan_sku_drop,
)


def test_scratchpad_offloader_lossless_slice_and_list(tmp_path: Path):
    offloader = ScratchpadOffloader(tmp_path / "scratch", threshold_chars=500)
    big_log = "".join(f"[LINE {i:04d}] deterministic benchmark log output abcdefghij\n" for i in range(120))
    art = offloader.offload("bench_log", big_log)

    assert art.char_count == len(big_log)
    assert art.scratch_id.startswith("scr_")
    assert Path(art.path).exists()
    assert f"offloaded:{art.scratch_id}" in art.pointer_text

    head_slice = offloader.read_slice(art.scratch_id, offset=0, limit=140)
    assert head_slice.startswith("[LINE 0000]")
    mid_slice = offloader.read_slice(art.scratch_id, offset=300, limit=200)
    assert len(mid_slice) == 200
    listed = offloader.list_artifacts()
    assert len(listed) == 1
    assert listed[0].sha256 == art.sha256


def test_progressive_skill_registry_role_isolation():
    reg = ProgressiveSkillRegistry()
    client_res = reg.discover(role="client", stage="execute", intent="我想买壁纸和wechat微信git冲突")
    client_ids = {c["skill_id"] for c in client_res.compact_index}
    assert "rag_grounding" in client_ids
    assert "egm_gate" not in client_ids
    assert "wechat_driver" not in client_ids
    assert "git_conflict_heal" not in client_ids
    assert set(client_res.disclosed_ids).issubset({"rag_grounding"})

    dev_res = reg.discover(role="dev", stage="verify", intent="请检查 egm 冷审回执和 git merge conflict")
    assert "egm_gate" in dev_res.disclosed_ids
    assert "git_conflict_heal" in dev_res.disclosed_ids


def test_dynamic_context_compiler_kv_prefix_and_budget(tmp_path: Path):
    offloader = ScratchpadOffloader(tmp_path / "scratch", threshold_chars=600)
    compiler = DynamicContextCompiler(offloader, ProgressiveSkillRegistry())

    huge_history = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i}: " + ("详细工具日志结果 " * 80)}
        for i in range(10)
    ]
    system_rules = "Never fabricate commercial quotes or expose private LAN IPs."
    ctx_a = compiler.compile(
        role="dev",
        stage="execute",
        token_budget=950,
        system_rules=system_rules,
        workspace_facts="repo=spartina-forge branch=feat/forge-grass-m2-fusion",
        history=huge_history,
        intent="准备 studio.spartina.tech 系列视频和 SKU",
        rag_evidence="4K wallpaper pack verified at 3840x2160.",
    )
    ctx_b = compiler.compile(
        role="dev",
        stage="execute",
        token_budget=950,
        system_rules=system_rules,
        workspace_facts="different workspace details",
        history=[{"role": "user", "content": "short question"}],
        intent="hello",
    )

    # Immutable prefix hash stays identical across requests with same role/stage/rules -> KV-cache friendly
    assert ctx_a.prefix_hash == ctx_b.prefix_hash
    assert ctx_a.messages[0]["content"] == ctx_b.messages[0]["content"]
    assert ctx_a.est_tokens <= ctx_a.token_budget
    assert ctx_a.manifest["history_offloaded"] >= 1
    assert len(ctx_a.offloaded_artifacts) >= 1


def test_agentops_trajectory_redaction_golden_flywheel_and_evolution_gate(tmp_path: Path):
    store = TrajectoryStore(tmp_path / "agentops.db")
    tid_ok = store.start_trace("run_1", "sales", "flash_primary", "Query product spec for 192.168.51.18")
    store.record_span(
        tid_ok,
        "tool",
        "rag_query",
        tokens_in=120,
        tokens_out=60,
        latency_ms=42.5,
        payload={"auth": "Bearer super_secret_token_123456", "gh": "ghp_secretToken9876543210", "host": "10.33.112.141"},
    )
    tr_ok = store.finish_trace(tid_ok, outcome="passed", score=0.95)
    assert "192.168.51.18" not in tr_ok["task_summary"]
    assert "[REDACTED_TOKEN]" in json.dumps(tr_ok["spans"])
    assert "[REDACTED_GH_TOKEN]" in json.dumps(tr_ok["spans"])
    assert "10.33.112.141" not in json.dumps(tr_ok["spans"])

    tid_bad = store.start_trace("run_2", "client", "a5000_primary", "Hallucinated price quote")
    store.record_span(tid_bad, "llm", "generate", tokens_in=300, tokens_out=150, latency_ms=210.0, status="error")
    store.finish_trace(tid_bad, outcome="failed", badcase_category="pricing_hallucination", score=0.2)

    flywheel = GoldenEvalFlywheel(store)
    harvested = flywheel.harvest_badcases_to_golden(limit=10)
    assert len(harvested) == 1
    assert harvested[0].category == "pricing_hallucination"

    # Second harvest is idempotent
    harvested_again = flywheel.harvest_badcases_to_golden(limit=10)
    assert len(flywheel.list_golden_cases()) == 1
    assert len(harvested_again) == 1

    baseline = flywheel.run_eval(
        harvested,
        lambda c: {"passed": False, "rbac_violation": False, "guardrail_regression": False, "latency_ms": 120, "tokens": 1000},
    )
    cand_promote = flywheel.run_eval(
        harvested,
        lambda c: {"passed": True, "rbac_violation": False, "guardrail_regression": False, "latency_ms": 95, "tokens": 1100},
    )
    cand_rbac_leak = flywheel.run_eval(
        harvested,
        lambda c: {"passed": True, "rbac_violation": True, "guardrail_regression": False, "latency_ms": 80, "tokens": 900},
    )
    cand_bloat = EvalReport(
        total=10, passed=10, pass_rate=1.0, rbac_violations=0, guardrail_regressions=0, avg_latency_ms=90.0, avg_tokens=1500.0
    )

    dec_ok = flywheel.evaluate_evolution_candidate(baseline, cand_promote, prescription="Enable 0.64 hard abstention")
    assert dec_ok.decision == "PROMOTE"
    assert dec_ok.approved is True

    dec_rbac = flywheel.evaluate_evolution_candidate(baseline, cand_rbac_leak, prescription="Broken RBAC filter")
    assert dec_rbac.decision == "REJECT_ROLLBACK"
    assert dec_rbac.approved is False
    assert any("rbac_violations" in r for r in dec_rbac.reasons)

    dec_bloat = flywheel.evaluate_evolution_candidate(baseline, cand_bloat, prescription="Huge unfiltered prompt")
    assert dec_bloat.decision == "REJECT_ROLLBACK"
    assert any("token_bloat" in r for r in dec_bloat.reasons)


def test_c_end_sku_catalog_series_video_and_distribution_staging(tmp_path: Path):
    assert len(C_END_SKU_CATALOG) == 6
    for cat in C_END_SKU_CATALOG:
        drop = plan_sku_drop("SpartinaNeon", f"全网最低 极光海岸 {cat}", category=cat, sku_count=3)
        assert drop["sku_count"] == 3
        assert drop["review_required"] is True
        assert all(item["guardrail_ok"] for item in drop["items"])
        assert all("全网最低" not in item["title"] for item in drop["items"])

    drop4k = plan_sku_drop("SpartinaAurora", "赛博极光 4K 极简壁纸", category="4k_wallpaper_drop", sku_count=4)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    orch = CEndSeriesVideoOrchestrator(dist_hub=dist)

    campaign = orch.plan_series_promo_video(
        "SpartinaAurora",
        drop4k,
        episodes=4,
        platforms=("xiaohongshu", "douyin", "instagram_reels", "pinterest", "wechat_oa"),
    )
    assert campaign["episodes_count"] == 4
    assert len(campaign["episodes"]) == 4
    assert campaign["review_required"] is True
    assert all(ep["aspect_ratio"] == "9:16" and ep["ad_law_clean"] for ep in campaign["episodes"])
    assert campaign["video_mcp_batch_payload"]["tool"] == "video_create_batch"
    assert len(campaign["video_mcp_batch_payload"]["arguments"]["shots"]) == 12

    img = tmp_path / "cover.png"
    Image.new("RGB", (600, 800), (20, 90, 75)).save(img)
    # 4 episodes x 4 mapped platforms = 16 attempted drafts > max_watermark (12) -> hits Watermark Brake cleanly
    staged = orch.stage_promo_drafts(campaign, project_id="spartina_cend", image_paths=[str(img)])
    assert len(staged) == 16
    assert sum(1 for s in staged if s.get("status") == "REVIEW_REQUIRED") == 12
    assert any(s.get("outcome") == "NOOP_WATERMARK_BRAKE" for s in staged)


def test_mcp_24_tools_and_cli_v52(tmp_path: Path):
    assert tuple(int(p) for p in weflow.__version__.split(".")) >= (5, 2, 0)
    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    compiler = DynamicContextCompiler(ScratchpadOffloader(tmp_path / "scratch"))
    trace_store = TrajectoryStore(tmp_path / "agentops.db")

    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist, compiler=compiler, trace_store=trace_store)
    tools_list = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    tool_names = [t["name"] for t in tools_list["result"]["tools"]]
    assert len(tool_names) >= 24
    for required_tool in (
        "weflow_context_compile",
        "weflow_skill_discover",
        "weflow_trace_record",
        "weflow_eval_evolution_gate",
        "weflow_cend_plan_sku_drop",
        "weflow_cend_plan_series_video",
    ):
        assert required_tool in tool_names

    c_call = mcp.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "weflow_cend_plan_series_video", "arguments": {"ip_name": "SpartinaZen", "theme_brief": "极简山水", "episodes": 3}},
        }
    )
    assert c_call["result"]["isError"] is False
    parsed = json.loads(c_call["result"]["content"][0]["text"])
    assert parsed["episodes_count"] == 3

    repo_root = Path(__file__).resolve().parents[1]
    for cmd in (
        ["cend-sku-plan", "--ip", "SpartinaTest", "--brief", "极简光影壁纸", "--category", "live_animated_wallpaper", "--count", "2"],
        ["cend-video-series", "--ip", "SpartinaTest", "--brief", "极简光影壁纸", "--episodes", "3"],
    ):
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "weflow.cli", "--state-dir", str(tmp_path / "cli_state"), *cmd],
            cwd=str(repo_root),
            capture_output=True,
            encoding="utf-8",
            check=True,
        )
        out_json = json.loads(proc.stdout)
        assert out_json["ip_name"] == "SpartinaTest"
