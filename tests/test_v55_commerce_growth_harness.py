"""Phase L / WeFlow-Harness v5.5.0 unit tests: Spartina Commerce & Growth OS module."""
from __future__ import annotations

from pathlib import Path

import pytest

import weflow
from weflow import (
    BUSINESS_UNITS,
    CreativeAttributionLedger,
    HybridRAGStore,
    MultimodalStudio,
    NINE_AGENT_COMMERCE_MATRIX,
    SEASONAL_FRESH_CALENDAR,
    SocialDistributionHub,
    UnitEconomicsCalculator,
    WeFlowMCPServer,
)


def test_v55_version_exports_and_matrix_counts(tmp_path: Path):
    assert tuple(int(p) for p in weflow.__version__.split(".")) >= (5, 5, 0)
    assert len(BUSINESS_UNITS) == 3
    assert len(NINE_AGENT_COMMERCE_MATRIX) == 9
    assert len(SEASONAL_FRESH_CALENDAR) == 12
    assert {bu["bu_id"] for bu in BUSINESS_UNITS} == {
        "spartina_growth",
        "spartina_fresh",
        "spartina_commerce",
    }
    # Preserve WeFlowMCPServer local 30-tool contract
    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) >= 30


def test_v55_dual_mode_unit_economics_simulator():
    agency = UnitEconomicsCalculator.simulate("agency_commission", orders=3000)
    assert agency["is_simulation"] is True
    assert "情景模拟" in agency["disclaimer"]
    assert agency["mode"] == "agency_commission"
    assert len(agency["scale_matrix"]) == 5
    assert agency["contribution_profit"] > 0

    direct = UnitEconomicsCalculator.simulate("direct_spread", daily_boxes=100, retail_price=129, supply_cost=70)
    assert direct["is_simulation"] is True
    assert direct["mode"] == "direct_spread"
    assert len(direct["scale_matrix"]) == 5


def test_v55_honest_settlement_ledger_creative_rsi_and_draft_only(tmp_path: Path):
    ledger = CreativeAttributionLedger(tmp_path / "commerce.db")

    # Starts strictly at 0 verified orders and awaiting first publish
    init_ledger = ledger.get_settlement_ledger()
    assert init_ledger["verified_order_count"] == 0
    assert init_ledger["first_milestone_target"] == 10
    assert ledger.compute_creative_rsi()["data_status"] == "awaiting_first_publish"

    # Reject DEMO/MOCK orders strictly
    for bad_id in ("DEMO-001", "mock_order_99", "TEST-123"):
        with pytest.raises(ValueError, match="DEMO/MOCK"):
            ledger.record_verified_order(bad_id, gmv=138.0, boxes=1)
    assert ledger.get_settlement_ledger()["verified_order_count"] == 0

    # Record a real verified order
    after = ledger.record_verified_order(
        "WX-20261208-0001",
        gmv=138.0,
        boxes=1,
        video_id="HMR-20261208-M01-0005",
        commission_fee=20.7,
    )
    assert after["verified_order_count"] == 1
    assert after["verified_gmv_cny"] == 138.0
    assert after["verified_commission_cny"] == 20.7

    # Attribution + Creative RSI winner distillation
    res = ledger.record_video_attribution(
        "HMR-20261208-M01-0005",
        platform="douyin",
        views=1200,
        retention_3s=45.0,
        clicks=60,
        orders=5,
        gmv=690.0,
        category="M01",
        method="B",
        hook="咬一口，会流汁",
    )
    rsi = res["creative_rsi"]
    assert rsi["data_status"] == "active_attribution"
    assert rsi["winning_categories"][0]["key"] == "M01"
    assert rsi["winning_methods"][0]["key"] == "B"

    # B2B Groupbuy lead + DRAFT_ONLY outreach
    lead = ledger.create_groupbuy_lead("上海某科技工会", contact_person="陈主任", estimated_boxes=200)
    draft_res = ledger.generate_groupbuy_outreach_draft(lead["lead_id"])
    assert draft_res["draft"]["draft_only"] is True
    assert draft_res["draft"]["status"] == "DRAFT_ONLY"
    assert "上海某科技工会" in draft_res["draft"]["message"]
