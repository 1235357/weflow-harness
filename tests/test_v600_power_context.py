"""Unit tests for WeFlow-Harness v6.0.0 PowerContext federation, CJK hybrid recall, isolation & atomic handoffs."""
from __future__ import annotations

from pathlib import Path

import pytest

from weflow import (
    HandoffClaimConflictError,
    PowerContextEngine,
    __version__,
)


def test_version_and_source_dedupe(tmp_path: Path):
    import weflow as _wf
    assert __version__ == _wf.__version__
    engine = PowerContextEngine(tmp_path / "pc.sqlite3", embedding_url="")
    try:
        r1 = engine.ingest_source("project:hongmeiren", "note", "冷链方案", "红美人采用预冷保鲜与礼盒分级。")
        r2 = engine.ingest_source("project:hongmeiren", "note", "冷链方案重复", "红美人采用预冷保鲜与礼盒分级。")
        assert r1["deduplicated"] is False
        assert r2["deduplicated"] is True
        assert r1["source"]["content_hash"] == r2["source"]["content_hash"]
    finally:
        engine.close()


def test_artifact_revision_cjk_recall_and_group_isolation(tmp_path: Path):
    engine = PowerContextEngine(tmp_path / "pc.sqlite3", embedding_url="")
    try:
        a1 = engine.commit_artifact(
            "hongmeiren-brief",
            "project:hongmeiren",
            "project_snapshot",
            "红美人小程序与视觉交付",
            "首期聚焦礼盒摄影原图锁定与小红书 3:4 排版。",
            created_by="forge",
        )
        a2 = engine.commit_artifact(
            "hongmeiren-brief",
            "project:hongmeiren",
            "project_snapshot",
            "红美人小程序 v2 联调",
            "补充 262K 多模态质检与 Grass @雨影 汇报链路。",
            created_by="forge",
        )
        assert a1["revision"] == 1
        assert a2["revision"] == 2
        assert a2["artifact_ref"] == "hongmeiren-brief@2"

        engine.commit_artifact(
            "family-note",
            "group:家",
            "private_note",
            "家庭隐私记事",
            "家庭晚餐采购清单绝不外泄。",
            created_by="grass",
        )

        # Enterprise query MUST NOT leak group:家
        ent = engine.recall([], "红美人 家庭", token_budget=2400)
        refs = {item["artifact_ref"] for item in ent["items"]}
        assert "hongmeiren-brief@2" in refs
        assert all(item["scope_id"] != "group:家" for item in ent["items"])
        assert "group:家" not in ent["effective_scopes"]

        # Explicit caller_scope grants access to group:家
        fam = engine.recall(["group:家"], "家庭晚餐", caller_scope="group:家")
        assert len(fam["items"]) == 1
        assert fam["items"][0]["scope_id"] == "group:家"
    finally:
        engine.close()


def test_atomic_handoff_claim_single_winner(tmp_path: Path):
    engine = PowerContextEngine(tmp_path / "pc.sqlite3", embedding_url="")
    try:
        engine.commit_artifact(
            "forge-release",
            "project:spartina-forge",
            "release_spec",
            "Phase Y 上线清单",
            "完成双 262K 路由与瑞士风控制台发布。",
        )
        ho = engine.create_handoff(
            "project:spartina-forge",
            "forge-release",
            from_agent="grass",
            to_agent="forge",
            goal="部署并回归测试 console-web",
        )
        assert ho["status"] == "open"
        claimed = engine.claim_handoff(ho["handoff_id"], claimant="worker-1")
        assert claimed["status"] == "claimed"
        assert claimed["claimed_by"] == "worker-1"

        with pytest.raises(HandoffClaimConflictError):
            engine.claim_handoff(ho["handoff_id"], claimant="worker-2")
    finally:
        engine.close()
