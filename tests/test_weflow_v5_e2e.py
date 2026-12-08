"""WeFlow-Harness v5.2.0 — Production Runnable End-to-End Test Suite (Zero Mocks on SQLite, Git, AST, MCP & CLI)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import pytest

import weflow
from weflow import (
    ConcurrentGitCoordinator,
    HarnessedAgentProxy,
    HybridRAGStore,
    MultimodalStudio,
    ProvenanceLockError,
    PublicationGateError,
    RealPhotoAnchorViolation,
    SocialDistributionHub,
    VisionVLMClient,
    WeFlowMCPServer,
    check_cross_file_python_ast,
    validate_hard_guardrails,
    verify_numeric_faithfulness,
)


def _dummy_embedder(texts: list[str]) -> list[list[float]]:
    """Deterministic 16-dim bag-of-character-trigram unit vector embedder for offline vector RRF testing."""
    vecs: list[list[float]] = []
    for t in texts:
        bins = [0.0] * 16
        s = t.lower()
        for i in range(max(1, len(s) - 1)):
            h = int(hashlib.md5(s[i : i + 2].encode("utf-8")).hexdigest()[:4], 16)
            bins[h % 16] += 1.0
        vecs.append(bins)
    return vecs


def test_v5_01_version_and_exports():
    assert tuple(int(p) for p in weflow.__version__.split(".")) >= (5, 2, 0)


def test_v5_02_rbac_4_tier_fail_closed_and_provenance_lock(tmp_path: Path):
    rag = HybridRAGStore(db_path=tmp_path / "rag.db", embedder_fn=_dummy_embedder, vec_abstain_floor=0.45)

    rag.ingest_text(
        project_id="hongmeiren",
        domain="public_client",
        title="红美人礼盒规格与售后规则",
        content="艾岚岛红美人精品柑橘礼盒支持顺丰冷链直发，签收24小时内坏果包赔。",
        provenance="user_fact",
        chunk_id="chk_locked_hmr",
    )
    rag.ingest_text(
        project_id="hongmeiren",
        domain="private_company",
        title="内部渠道底价表",
        content="红美人经销商大宗批发底价 ¥88/箱，严禁对外公开。",
        provenance="verified_system",
    )
    rag.ingest_text(
        project_id="spartina-forge",
        domain="internal_dev",
        title="服务器部署拓扑",
        content="生产控制面部署于 192.168.51.18:8767，数据目录 /data/yingda/spartina-forge-data。",
        provenance="verified_system",
    )

    # Lower-rank `ai_candidate` or `verified_system` CANNOT overwrite locked `user_fact`!
    with pytest.raises(ProvenanceLockError):
        rag.ingest_text(
            project_id="hongmeiren",
            domain="public_client",
            title="篡改规则",
            content="不支持任何售后退款。",
            provenance="ai_candidate",
            chunk_id="chk_locked_hmr",
        )

    # `client` sees public_client, NEVER sees private_company or internal_dev
    r_client = rag.retrieve("红美人礼盒顺丰售后规则与批发底价", caller_role="client")
    assert r_client["abstained"] is False
    assert all(h["domain"] == "public_client" for h in r_client["hits"])
    assert not any("¥88" in h["content"] for h in r_client["hits"])

    # `sales` sees private_company, still blocked from internal_dev
    r_sales = rag.retrieve("红美人经销商大宗批发底价", caller_role="sales")
    assert any("¥88" in h["content"] for h in r_sales["hits"])
    r_sales_dev = rag.retrieve("192.168.51.18 服务器部署拓扑", caller_role="sales")
    assert not any(h["domain"] == "internal_dev" for h in r_sales_dev["hits"])

    # `dev` sees internal_dev
    r_dev = rag.retrieve("spartina-forge 服务器部署拓扑", caller_role="dev")
    assert any(h["domain"] == "internal_dev" for h in r_dev["hits"])


def test_v5_03_zero_token_hard_abstention_and_guardrails(tmp_path: Path):
    rag = HybridRAGStore(db_path=tmp_path / "rag.db", vec_abstain_floor=0.64)
    rag.ingest_text(
        project_id="hongmeiren",
        domain="public_client",
        title="产地介绍",
        content="象山红美人柑橘每年11月下旬成熟采摘。",
    )

    llm_called = False

    def _should_not_be_called(_msgs):
        nonlocal llm_called
        llm_called = True
        return "hallucination"

    out = rag.grounded_answer("波音787客机液压系统工作压力是多少PSI？", caller_role="client", llm_fn=_should_not_be_called)
    assert out["abstained"] is True
    assert out["zero_llm_tokens_burned"] is True
    assert llm_called is False

    # 5 Deterministic guardrails + welcoming price isolation + numeric faithfulness
    dirty = "这是全网第一的产品！部署在 192.168.51.18:8767 (/data/yingda/db)，报价 USD 12.5/件，密钥 sk-abcdefghijklmnopqrstuvwx"
    g_wel = validate_hard_guardrails(dirty, target_domain="welcoming_showcase")
    assert g_wel["passed"] is False
    assert "192.168.51.18" not in g_wel["sanitized_text"]
    assert "/data/yingda" not in g_wel["sanitized_text"]
    assert "USD 12.5" not in g_wel["sanitized_text"]
    assert "全网第一" not in g_wel["sanitized_text"]
    assert "sk-abcdef" not in g_wel["sanitized_text"]

    nf = verify_numeric_faithfulness("成熟期在 11 月，糖度高达 16.5 度", "象山红美人每年 11 月成熟")
    assert nf["faithful"] is False
    assert "16.5" in nf["ungrounded_numbers"]


def test_v5_04_multimodal_real_photo_lock_and_vision_auto_repair(tmp_path: Path):
    calls = {"qc_count": 0}

    def _vision_cb(stage: str, _img: Path):
        if stage == "understand":
            return {
                "scene_summary_zh": "阳光果园红美人柑橘礼盒实拍",
                "headline_zh": "这是一个非常非常长需要自动压缩重排版的测试主标题文本",
                "subhead_zh": "副标题同样故意写得很长以触发第二阶段视觉品控自动重排闭环",
                "highlights_zh": ["象山原产地直发", "顺丰冷链锁鲜"],
            }
        calls["qc_count"] += 1
        if calls["qc_count"] == 1:
            return {"vision_qc_score": 72, "text_legible": False, "no_overlap": False, "notes": "Headline too long"}
        return {"vision_qc_score": 94, "text_legible": True, "no_overlap": True, "notes": "Compacted cleanly"}

    studio = MultimodalStudio(output_root=tmp_path / "studio", vision_client=VisionVLMClient(mock_vision_fn=_vision_cb))
    real_photo = MultimodalStudio._write_minimal_png(tmp_path / "real_product.png")
    orig_sha = hashlib.sha256(real_photo.read_bytes()).hexdigest()

    with pytest.raises(RealPhotoAnchorViolation):
        studio.run_campaign(
            project_id="hongmeiren",
            brief="红美人礼盒",
            source_image_path=real_photo,
            no_ai_allowed=True,
            diffusion_edit_instruction="把背景改成雪山",
        )

    camp = studio.run_campaign(
        project_id="hongmeiren",
        brief="红美人礼盒实拍直发",
        source_image_path=real_photo,
        no_ai_allowed=True,
        platforms=["xiaohongshu", "wechat_oa", "linkedin"],
    )
    assert camp["active_image_sha256"] == orig_sha
    assert camp["poster_qc"]["auto_repaired"] is True
    assert camp["poster_qc"]["vision_qc_score"] == 94
    assert len(camp["cards"]["xiaohongshu"]["slides"]) == 2
    assert "<section" in camp["copy"]["wechat_oa"]["wechat_html"]


def test_v5_05_distribution_human_approval_gate_xhs_pack_and_watermark(tmp_path: Path):
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db", max_pending_reviews=2)
    slide = MultimodalStudio._write_minimal_png(tmp_path / "s1.png")

    r_xhs = dist.stage_draft(
        project_id="hongmeiren",
        campaign_id="c1",
        platform="xiaohongshu",
        draft={"title": "艾岚岛红美人礼盒上新", "body": "皮薄多汁，产地冷链直达。", "hashtags": ["红美人", "柑橘"], "image_paths": [str(slide)]},
        export_dir=tmp_path / "xhs_pack",
    )
    assert r_xhs["staged"] is True
    assert (tmp_path / "xhs_pack" / "copy_ready.txt").is_file()
    assert (tmp_path / "xhs_pack" / "01_slide.png").is_file()

    # Cannot publish before human APPROVED!
    with pytest.raises(PublicationGateError):
        dist.execute_publish(r_xhs["pub_id"])

    r_wx = dist.stage_draft(
        project_id="hongmeiren",
        campaign_id="c1",
        platform="wechat_oa",
        draft={"title": "红美人礼盒", "wechat_html": "<p>产地直发</p>"},
    )
    assert r_wx["staged"] is True
    assert "标识办法" in r_wx["payload"]["ai_disclosure"]

    # 3rd pending item hits max_pending_reviews=2 Watermark Brake!
    braked = dist.stage_draft(
        project_id="hongmeiren",
        campaign_id="c1",
        platform="linkedin",
        draft={"title": "B2B Gift", "body": "Fresh harvest"},
    )
    assert braked["staged"] is False and braked["outcome"] == "NOOP_WATERMARK_BRAKE"

    # Once human approves & publishes, watermark drops and publish succeeds!
    dist.approve(r_xhs["pub_id"], approver="yingda")
    pub_done = dist.execute_publish(r_xhs["pub_id"], dry_run=True)
    assert pub_done["status"] == "PUBLISHED_DRY_RUN"


def test_v5_06_git_pinned_contracts_cross_file_ast_and_autonomous_conflict_healer(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@weflow.local"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "WeFlow Test"], cwd=str(repo), check=True)

    (repo / "contracts.py").write_text("SCHEMA_VER = 1\n", encoding="utf-8")
    (repo / "pricing.py").write_text("def calc_total(qty, unit_price):\n    return qty * unit_price\n", encoding="utf-8")
    (repo / "checkout.py").write_text("from pricing import calc_total\n\ndef run():\n    return calc_total(2, 50)\n", encoding="utf-8")
    (repo / "settings.py").write_text("MODULES = ['core']\n", encoding="utf-8")
    (repo / "test_repo.py").write_text(
        "import checkout, settings\n\ndef test_ok():\n    assert checkout.run() == 100\n    assert 'core' in settings.MODULES\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "-A"], cwd=str(repo), check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(repo), check=True, capture_output=True)

    def _synthesizer(_file: str, _base: str, _ours: str, _theirs: str, _intent: str) -> str:
        return "MODULES = ['core', 'rag', 'vision']\nENABLE_RAG = True\nENABLE_VISION = True\n"

    coord = ConcurrentGitCoordinator(
        db_path=tmp_path / "git.db",
        worktree_root=tmp_path / "wts",
        llm_synthesizer=_synthesizer,
    )

    # 1. Interface-Contract Pinning blocks non-owner under strict mode
    coord.pin_interface_contract(repo_path=str(repo), contract_files=["contracts.py"], owner_agent="architect")
    denied = coord.allocate_worktree(
        repo_path=str(repo),
        agent_id="worker_x",
        task_id="t_pin",
        claimed_paths=["contracts.py"],
        strict_non_overlapping=True,
    )
    assert denied["allocated"] is False and denied["outcome"] == "FOOTPRINT_OVERLAP_DENIED"

    # 2. Cross-File Python AST Semantic Arity Gate blocks silent cross-file break
    w_break = coord.allocate_worktree(repo_path=str(repo), agent_id="worker_ast", task_id="t_ast", claimed_paths=["pricing.py"])
    (Path(w_break["worktree_path"]) / "pricing.py").write_text(
        "def calc_total(qty, unit_price, tax_rate):\n    return qty * unit_price * (1 + tax_rate)\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "-A"], cwd=w_break["worktree_path"], check=True)
    subprocess.run(["git", "commit", "-m", "break arity"], cwd=w_break["worktree_path"], check=True, capture_output=True)
    ast_res = coord.enqueue_and_integrate(w_break["lease_id"])
    assert ast_res["merged"] is False and ast_res["outcome"] == "AST_SEMANTIC_CONFLICT"

    # 3. Two concurrent agents edit settings.py -> conflict -> auto_heal_rebase_conflict + pytest gate!
    w1 = coord.allocate_worktree(repo_path=str(repo), agent_id="agent_a", task_id="t_rag", claimed_paths=["settings.py"])
    w2 = coord.allocate_worktree(repo_path=str(repo), agent_id="agent_b", task_id="t_vis", claimed_paths=["settings.py"])

    (Path(w1["worktree_path"]) / "settings.py").write_text("MODULES = ['core', 'rag']\nENABLE_RAG = True\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=w1["worktree_path"], check=True)
    subprocess.run(["git", "commit", "-m", "add rag"], cwd=w1["worktree_path"], check=True, capture_output=True)

    (Path(w2["worktree_path"]) / "settings.py").write_text("MODULES = ['core', 'vision']\nENABLE_VISION = True\n", encoding="utf-8")
    (Path(w2["worktree_path"]) / "test_both.py").write_text(
        "import settings\n\ndef test_both():\n    assert 'rag' in settings.MODULES and 'vision' in settings.MODULES\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "-A"], cwd=w2["worktree_path"], check=True)
    subprocess.run(["git", "commit", "-m", "add vision"], cwd=w2["worktree_path"], check=True, capture_output=True)

    verify = [sys.executable, "-m", "pytest", "-q"]
    m1 = coord.enqueue_and_integrate(w1["lease_id"], verify_cmd=verify)
    assert m1["merged"] is True and m1["outcome"] == "MERGED_CLEAN"

    m2_conf = coord.enqueue_and_integrate(w2["lease_id"], verify_cmd=verify)
    assert m2_conf["merged"] is False and m2_conf["outcome"] == "REBASE_CONFLICT"

    healed = coord.auto_heal_rebase_conflict(w2["lease_id"], verify_cmd=verify)
    assert healed["merged"] is True and healed["outcome"] == "CONFLICT_AUTO_HEALED"
    assert "ENABLE_RAG = True" in (repo / "settings.py").read_text(encoding="utf-8")
    assert "ENABLE_VISION = True" in (repo / "settings.py").read_text(encoding="utf-8")


def test_v5_07_harness_proxy_autonomous_publisher_mcp_and_cli(tmp_path: Path):
    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    rag.ingest_text(project_id="hongmeiren", domain="public_client", title="规格", content="红美人柑橘礼盒每箱净重5斤。")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")

    turn = {"n": 0}

    def _fake_llm(_msgs, _tools):
        turn["n"] += 1
        if turn["n"] == 1:
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "tc_1",
                                    "function": {
                                        "name": "create_and_stage_campaign",
                                        "arguments": json.dumps({"project_id": "hongmeiren", "brief": "红美人5斤装产地直发", "platforms": ["xiaohongshu", "wechat_oa"]}),
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        return {"choices": [{"message": {"role": "assistant", "content": "已为您生成红美人图文并投递至 REVIEW_REQUIRED 草稿箱（源节点 192.168.51.18 已自动脱敏）。"}}]}

    proxy = HarnessedAgentProxy(rag_store=rag, studio=studio, dist_hub=dist, upstream_chat_fn=_fake_llm)
    resp = proxy.chat_completions({"model": "weflow-agent-publisher", "messages": [{"role": "user", "content": "生成红美人推广并入库草稿"}]})
    assert resp["x_weflow_harness"]["tool_calls_executed"] == 1
    assert "192.168.51.18" not in resp["choices"][0]["message"]["content"]
    assert len(dist.list_publications("hongmeiren")) == 2

    # MCP JSON-RPC Server verification
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    init_res = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert tuple(int(p) for p in init_res["result"]["serverInfo"]["version"].split(".")) >= (5, 2, 0)
    tools_res = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert len(tools_res["result"]["tools"]) >= 10

    # Real CLI subprocess execution
    cli_proc = subprocess.run(
        [sys.executable, "-m", "weflow.cli", "--state-dir", str(tmp_path / "cli_state"), "status"],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        check=True,
    )
    cli_json = json.loads(cli_proc.stdout)
    assert tuple(int(p) for p in cli_json["version"].split(".")) >= (5, 2, 0)
