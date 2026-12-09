"""WeFlow-Harness v6.3.0 (Phase AB) tests: MiniMax-Code context ledger, Growth Registry, 34 MCP tools & Draw.io."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

import weflow
from weflow import (
    DEFAULT_GROWTH_PLATFORMS,
    GrowthDistributionRegistry,
    LosslessContextLedger,
    PlatformCapabilityRecord,
    READINESS_STATES,
    WeFlowMCPServer,
    is_private_scope,
)


def test_v630_version_and_pep562_lazy_footprint():
    assert weflow.__version__ == "6.3.0"
    for sym in (
        "LosslessContextLedger",
        "is_private_scope",
        "GrowthDistributionRegistry",
        "PlatformCapabilityRecord",
        "READINESS_STATES",
        "DEFAULT_GROWTH_PLATFORMS",
    ):
        assert sym in weflow.__all__

    code = (
        "import sys, weflow; "
        "subs = [m for m in sys.modules if m.startswith('weflow.')]; "
        "print(len(sys.modules), len(subs), weflow.__version__)"
    )
    out = subprocess.check_output([sys.executable, "-c", code], text=True).strip()
    mod_count_s, sub_count_s, ver = out.split()
    assert ver == "6.3.0"
    assert int(sub_count_s) == 0
    assert int(mod_count_s) < 85


def test_lossless_context_ledger_compaction_and_fail_closed_privacy(tmp_path: Path):
    assert is_private_scope("家") is True
    assert is_private_scope("group:家") is True
    assert is_private_scope("dm:家") is True
    assert is_private_scope("daily_life") is True
    assert is_private_scope("家居") is False
    assert is_private_scope("专家群") is False

    ledger = LosslessContextLedger(tmp_path / "wf_ledger.sqlite3")
    try:
        with pytest.raises(PermissionError):
            ledger.record_turn("grass_enterprise", "s1", "user", "family note", scope_id="conv:家")

        priv = ledger.record_turn("forge_chat", "s_priv", "user", "SECRET_FAMILY_TEXT", scope_id="家")
        assert priv["rsi_eligible"] == 0

        for i in range(16):
            txt = f"任务 {i}: 接口 404 报错" if i < 3 else f"常规对话轮次 {i}"
            ledger.record_turn("super_agent", "sa_1", "user", txt, scope_id="spartina-forge")

        assert ledger.query_turns(session_id="s_priv") == []
        assert ledger.search_turns("SECRET_FAMILY_TEXT") == []

        compacted = ledger.compact_window(channel="super_agent", session_id="sa_1", max_turns=20, tail_keep=4)
        assert compacted[0]["role"] == "system"
        assert len([m for m in compacted if m["role"] != "system"]) == 4

        cold = ledger.synthesize_rsi_cold_read(days=7, limit=100)
        assert cold["turns_analyzed"] == 16
        assert cold["friction_count"] == 3
        assert "SECRET_FAMILY_TEXT" not in str(cold)
        assert ledger.get_stats()["total_turns"] == 16
    finally:
        ledger.close()


def test_growth_registry_atomic_quota_kill_switch_and_honest_na(tmp_path: Path):
    assert len(DEFAULT_GROWTH_PLATFORMS) >= 16
    assert "PRODUCTION_READY" in READINESS_STATES
    assert isinstance(DEFAULT_GROWTH_PLATFORMS[0], PlatformCapabilityRecord)

    reg = GrowthDistributionRegistry(tmp_path / "wf_growth.sqlite3")

    # 5 concurrent threads against limit=2 -> strictly 2 succeed, 3 rejected
    with ThreadPoolExecutor(max_workers=5) as pool:
        outcomes = list(pool.map(lambda _i: reg.reserve_daily_quota("acc1", "33", "2026-12-09", limit=2), range(5)))
    assert sum(1 for ok in outcomes if ok) == 2
    assert sum(1 for ok in outcomes if not ok) == 3

    # DOCUMENTED platform fails closed
    with pytest.raises(PermissionError, match="PRODUCTION_READY"):
        reg.schedule_or_fail_closed("proj-a", "38", "acc1", approved=True)

    reg.set_readiness("proj-a", "38", "PRODUCTION_READY", actor="owner")
    reg.set_emergency_stop(True, actor="owner", reason="halt")
    with pytest.raises(PermissionError, match="EMERGENCY_STOP"):
        reg.schedule_or_fail_closed("proj-a", "38", "acc1", approved=True)

    reg.set_emergency_stop(False, actor="owner", reason="resume")
    created = reg.schedule_or_fail_closed("proj-a", "38", "acc1", approved=True, daily_limit=5)
    assert created["status"] == "SCHEDULED"

    rec = reg.reconcile_ambiguous_timeout("proj-a", created["job_id"], remote_post_id="")
    assert rec["status"] == "AMBIGUOUS_MANUAL_CHECK"

    report = reg.generate_daily_report("proj-a", date_cst="2026-12-09")
    assert report["metrics"]["impressions"] == "N/A"
    assert report["metrics"]["views"] == "N/A"


def test_v630_mcp_server_34_tools_and_drawio_zero_overlap(tmp_path: Path):
    ledger = LosslessContextLedger(tmp_path / "mcp_ledger.sqlite3")
    growth = GrowthDistributionRegistry(tmp_path / "mcp_growth.sqlite3")
    try:
        srv = WeFlowMCPServer(context_ledger=ledger, growth_registry=growth)
        listed = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        tools = listed["result"]["tools"]
        assert len(tools) == 34
        by_name = {t["name"]: t for t in tools}
        for ro_tool in (
            "weflow_context_ledger_search",
            "weflow_context_ledger_cold_read",
            "weflow_growth_list_platforms",
            "weflow_growth_daily_report",
        ):
            assert by_name[ro_tool]["annotations"]["readOnlyHint"] is True

        r_rep = srv.handle_jsonrpc({
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "weflow_growth_daily_report", "arguments": {"project_id": "demo"}},
        })
        assert r_rep["result"]["isError"] is False
    finally:
        ledger.close()

    diag = Path(__file__).resolve().parents[1] / "docs/diagrams/06-spartina-ecosystem-and-growth-engine-v630.drawio"
    raw = diag.read_text(encoding="utf-8")
    for forbidden in ("192.168.", "10.33.", "自适应", "雨影", "yingda", "/data/", ".18", ".141"):
        assert forbidden not in raw

    root = ET.fromstring(raw)
    boxes = []
    for cell in root.findall(".//mxCell"):
        if cell.attrib.get("vertex") == "1":
            geo = cell.find("mxGeometry")
            assert geo is not None
            x, y, w, h = float(geo.attrib["x"]), float(geo.attrib["y"]), float(geo.attrib["width"]), float(geo.attrib["height"])
            boxes.append((cell.attrib["id"], x, y, x + w, y + h))
    assert len(boxes) >= 12
    for i, (id1, x1a, y1a, x1b, y1b) in enumerate(boxes):
        for id2, x2a, y2a, x2b, y2b in boxes[i + 1 :]:
            overlap = (x1a < x2b and x1b > x2a) and (y1a < y2b and y1b > y2a)
            assert not overlap, f"Overlapping boxes: {id1} and {id2}"
