"""WeFlow-Harness v4.4 End-to-End Tests (RBAC Hybrid RAG, Social Compliance Adapters & Concurrent Git/AST Merge Queue)."""
from __future__ import annotations

import subprocess
from pathlib import Path
import pytest

from weflow.rag.rbac_hybrid_rag import WeFlowRBACHybridRAG
from weflow.git_pool.concurrent_coordinator import WeFlowConcurrentGitPool
from weflow.distribution.social_adapters import (
    validate_wechat_oa_draft,
    validate_xiaohongshu_note,
    validate_instagram_post,
    check_watermark_brake,
)


def test_v44_rbac_rag_4tier_and_provenance_lock(tmp_path):
    rag = WeFlowRBACHybridRAG(tmp_path / "rag.db")
    rag.ingest(project_id="hmr", domain="public_client", section="Brand", content="象山红美人时令鲜果演示商城", provenance="user_fact", fact_key="hmr:brand")
    rag.ingest(project_id="hmr", domain="private_company", section="Contract", content="内部技术服务合同 10000 元", provenance="user_fact", fact_key="hmr:contract")
    rag.ingest(project_id="co", domain="welcoming_showcase", section="Intro", content="米草科技专注 AI 商业运营与多模态基础设施", provenance="user_fact", fact_key="co:intro")

    # ai_candidate cannot overwrite user_fact
    rej = rag.ingest(project_id="hmr", domain="public_client", section="Brand", content="已成交5000单", provenance="ai_candidate", fact_key="hmr:brand")
    assert rej["rejected_provenance"] is True

    # client cannot see private_company
    c = rag.retrieve("合同 10000 红美人", caller_role="client")
    assert all(h["domain"] == "public_client" for h in c["hits"])

    # welcoming sees welcoming_showcase but NOT private_company
    w = rag.retrieve("米草科技 合同", caller_role="welcoming")
    assert "private_company" not in w["allowed_domains"]
    assert any(h["domain"] == "welcoming_showcase" for h in w["hits"])

    # Guardrail redaction + ungrounded number check
    aud = rag.validate_output("访问 192.168.51.18，全网最低价 ¥999！", target_domain="public_client", evidence_chunks=c["hits"])
    assert aud["blocked"] is True
    assert "192.168.51.18" not in aud["sanitized_text"]
    assert any(v["rule_id"] == "HC_UNGROUNDED_NUMBER" for v in aud["violations"])


def test_v44_social_adapters_and_watermark():
    wx = validate_wechat_oa_draft(title="视觉美学周刊", content_html="<p>正文</p>")
    assert "AI" in wx["content_html"] and wx["native_drafts"] is True
    xhs = validate_xiaohongshu_note(title="由内而外之光", body="侘寂玻璃莲花概念视觉预览。", hashtags=["美学"])
    assert xhs["platform_id"] == "29"
    with pytest.raises(ValueError):
        validate_instagram_post(caption="hi", image_url="http://192.168.51.18/a.png")
    ig = validate_instagram_post(caption="Light From Within", image_url="https://studio.spartina.tech/demo.png")
    assert ig["platform_id"] == "03"
    assert check_watermark_brake(10, 10)["braked"] is True


def test_v44_concurrent_git_ast_semantic_gate(tmp_path):
    repo = tmp_path / "demo_repo"
    repo.mkdir()
    def g(cwd, *args):
        subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)
    g(repo, "init", "-b", "main")
    g(repo, "config", "user.email", "weflow@spartina.tech")
    g(repo, "config", "user.name", "WeFlow")
    (repo / "pricing.py").write_text("def calc(a, b):\n    return a * b\n", encoding="utf-8")
    g(repo, "add", "."); g(repo, "commit", "-m", "init")

    pool = WeFlowConcurrentGitPool(tmp_path / "wts")
    l1 = pool.allocate(repo_path=repo, agent_id="a1", task_id="t1", claimed_paths=["pricing.py"])
    l2 = pool.allocate(repo_path=repo, agent_id="a2", task_id="t2", claimed_paths=["app.py"])
    assert l1["allocated"] and l2["allocated"]
    assert pool.allocate(repo_path=repo, agent_id="a3", task_id="t3", claimed_paths=["pricing.py"])["allocated"] is False

    (Path(l1["worktree_path"]) / "pricing.py").write_text("def calc(a, b, tax):\n    return a * b + tax\n", encoding="utf-8")
    g(l1["worktree_path"], "add", "."); g(l1["worktree_path"], "commit", "-m", "add tax")
    assert pool.integrate(l1["lease_id"])["merged"] is True

    (Path(l2["worktree_path"]) / "app.py").write_text("from pricing import calc\ndef run():\n    return calc(1, 2)\n", encoding="utf-8")
    g(l2["worktree_path"], "add", "."); g(l2["worktree_path"], "commit", "-m", "call old calc")
    res = pool.integrate(l2["lease_id"])
    assert res["merged"] is False and res["outcome"] == "AST_SEMANTIC_REJECTED"
    pool.release(l2["lease_id"])
