"""Tests for WeFlow-Harness v5.15.0 Unified 5-Architecture Super-Agent Harness."""
from __future__ import annotations

import weflow
from weflow import (
    AlibabaThreeGateEvaluator,
    DeliverableItem,
    LoopForgeWatermarkBrake,
    OpportunityCandidate,
    ToonflowDeliverableLedger,
    UnifiedSuperHarness,
    format_mention_prefix,
    parse_forwarded_chat_history,
)


def test_v515_version_and_exports():
    assert tuple(int(p) for p in weflow.__version__.split(".")[:3]) >= (6, 1, 0)
    for name in (
        "UnifiedSuperHarness",
        "ToonflowDeliverableLedger",
        "LoopForgeWatermarkBrake",
        "AlibabaThreeGateEvaluator",
        "parse_forwarded_chat_history",
        "format_mention_prefix",
    ):
        assert hasattr(weflow, name)


def test_forwarded_chat_history_parser_and_mention_prefix():
    raw = (
        "Group Chat History\n"
        "发挥: @小马 帮我生成一个 30 秒左右的视频，内容是教育小孩子好好学习\n"
        "小马: 视频这块我目前真做不了\n"
        "Chat History"
    )
    parsed = parse_forwarded_chat_history(raw, cls="mmui::ChatRecordItemView")
    assert parsed is not None
    assert parsed["msg_type"] == "forwarded_chat_history"
    assert "[转发聊天记录]" in parsed["text"]
    assert "@小马" in parsed["text"]

    assert format_mention_prefix("任务完成", ["雨影"]) == "@雨影\u2005任务完成"
    assert format_mention_prefix("@雨影\u2005任务完成", ["雨影"]) == "@雨影\u2005任务完成"


def test_unified_super_harness_hunt_and_toonflow_ledger():
    harness = UnifiedSuperHarness(max_active_watermark=5, owner_name="雨影")
    cands = [
        OpportunityCandidate(
            opp_id="opp-code-1",
            source="b2b_blockers",
            project_id="taoyuan-academy",
            deliverable_type="code",
            priority=92,
            title="完成桃源书院小程序打印核验",
            action_hint="运行 0-Token 门禁并提交",
        ),
        OpportunityCandidate(
            opp_id="opp-vid-1",
            source="grass_context",
            project_id="hongmeiren",
            deliverable_type="video",
            priority=88,
            title="响应群转发需求：制作 30s 教育短视频",
            action_hint="调度 Video MCP + ComfyUI",
        ),
    ]
    res = harness.hunt(cands, active_tasks=2, limit=5)
    assert res["pipeline"] == ["Source", "Trigger", "Thread", "Eval(Gate)", "Ticket", "Channel"]
    assert res["brake"]["engaged"] is False
    assert res["auto_dispatch_allowed"] is True
    assert res["discovered_count"] == 2
    assert res["opportunities"][0]["gates"]["constrain"]
    assert "0-Token" in res["opportunities"][0]["gates"]["verify"]

    braked = harness.hunt(cands, active_tasks=6, limit=5)
    assert braked["brake"]["engaged"] is True
    assert braked["auto_dispatch_allowed"] is False

    report = harness.format_owner_report("进展同步", "已完成 5 架构联调")
    assert report.startswith("@雨影\u2005【进展同步】")

    ledger = ToonflowDeliverableLedger.classify([
        DeliverableItem("d1", "code", "Forge PR", "spartina-forge", "merged"),
        DeliverableItem("d2", "video", "HMR Video #1", "hongmeiren", "ready"),
        DeliverableItem("d3", "image", "4K Poster", "studio", "ready"),
        DeliverableItem("d4", "grass", "@雨影 日报", "grass", "delivered"),
    ])
    assert ledger["total"] == 4
    assert ledger["counts"] == {"code": 1, "video": 1, "image": 1, "grass": 1}
