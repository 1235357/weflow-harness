"""Phase O / WeFlow-Harness v5.8.0 unit tests: ClosedLoopRSIReconciler, WallMock Issue #17 Separation & batch_4k_manifest."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import weflow
from weflow import (
    AGENT_CONTINUE_V45_RELAY_SPEC,
    NODE15_DEFAULT_SPEC,
    ClosedLoopRSIReconciler,
    HybridRAGStore,
    MultimodalStudio,
    Node15WorkerClient,
    SocialDistributionHub,
    WallMockIssue17ManifestBuilder,
    WeFlowMCPServer,
)


def test_v58_version_relay_spec_and_30_local_mcp_tools(tmp_path: Path):
    ver_tuple = tuple(int(p) for p in weflow.__version__.split("."))
    assert ver_tuple >= (5, 8, 0)
    assert NODE15_DEFAULT_SPEC["version"] == "1.1.0"
    assert NODE15_DEFAULT_SPEC["endpoints"]["batch_4k_manifest"] == "/v1/media/batch-4k-manifest"
    assert AGENT_CONTINUE_V45_RELAY_SPEC["node22_ws_hardening_commit"] == "13231d6"

    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) >= 30


def test_v58_closed_loop_rsi_reconciler_and_brake_release():
    open_props = [
        {"proposal_id": "p1", "dedupe_key": "rsi_loopforge_prescriptions_review", "status": "proposed"},
        {"proposal_id": "p2", "dedupe_key": "rsi_node15_aigc_worker_blueprint", "status": "proposed"},
        {"proposal_id": "p3", "dedupe_key": "rsi_grass_schedule_self_heal", "status": "proposed"},
        {"proposal_id": "p4", "dedupe_key": "rsi_wechat_popout_window_needed", "status": "proposed"},
        {"proposal_id": "p5", "dedupe_key": "rsi_wallmock_issue17_4k_separation", "status": "proposed"},
        {"proposal_id": "p6", "dedupe_key": "rsi_cend_dot_social_drop_batch", "status": "proposed"},
    ]
    live_signals = {
        "loopforge_pending_prescriptions": 0,
        "node15_worker_online": True,
        "node15_vram_free_gb": 208.0,
        "node15_worker_version": "1.1.0",
        "grass_health_ok": True,
        "grass_recent_schedule_runs": 4,
        "grass_recent_schedule_fails": 0,
        "wechat_window_found": False,
        "wechat_popout_count": 0,
        "wallmock_manifests_count": 1,
    }
    rec = ClosedLoopRSIReconciler.reconcile(open_props, live_signals, max_open_proposals=6)
    assert rec["ok"] is True
    assert rec["reconciled_count"] == 4
    assert rec["open_before"] == 6
    assert rec["open_after"] == 2
    assert rec["brake_released"] is True
    remaining_keys = {p["dedupe_key"] for p in rec["remaining_open"]}
    assert remaining_keys == {"rsi_wechat_popout_window_needed", "rsi_cend_dot_social_drop_batch"}


def test_v58_wallmock_issue17_manifest_separation_validator():
    valid = {
        "items": [
            {
                "asset_id": "wp_01",
                "storefront_preview": {"role": "shopify_product_media", "public_visible": True, "sha256": "aaa111"},
                "downloadable_asset": {"role": "shopify_digital_product_delivery", "public_visible": False, "meets_4k_gate": True, "sha256": "bbb222"},
            }
        ]
    }
    res_ok = WallMockIssue17ManifestBuilder.validate_manifest_separation(valid)
    assert res_ok["passed"] is True
    assert res_ok["violations"] == []

    bad = {
        "items": [
            {
                "asset_id": "wp_bad",
                "storefront_preview": {"role": "shopify_product_media", "public_visible": True, "sha256": "same"},
                "downloadable_asset": {"role": "shopify_digital_product_delivery", "public_visible": True, "meets_4k_gate": False, "sha256": "same"},
            }
        ]
    }
    res_bad = WallMockIssue17ManifestBuilder.validate_manifest_separation(bad)
    assert res_bad["passed"] is False
    assert len(res_bad["violations"]) == 3


def test_v58_node15_client_batch_4k_manifest_mocked():
    captured = {}

    class _FakeResp:
        def read(self) -> bytes:
            return json.dumps({
                "ok": True,
                "schema": "wallmock.issue17.media_source_of_truth.v1",
                "item_count": 1,
                "all_passed_4k_gate": True,
                "all_separated_from_preview": True,
                "items": [{
                    "asset_id": "wp_aurora_01",
                    "storefront_preview": {"role": "shopify_product_media", "public_visible": True, "sha256": "prev123"},
                    "downloadable_asset": {"role": "shopify_digital_product_delivery", "public_visible": False, "meets_4k_gate": True, "sha256": "dl456"},
                }],
            }).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=30.0):
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp()

    client = Node15WorkerClient("https://worker.example.test")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        out = client.batch_4k_manifest([{"asset_id": "wp_aurora_01", "title": "Aurora", "image_b64": "AAAA"}])

    assert captured["url"] == "https://worker.example.test/v1/media/batch-4k-manifest"
    assert captured["body"]["target_width"] == 2160
    assert out["all_passed_4k_gate"] is True
    assert WallMockIssue17ManifestBuilder.validate_manifest_separation(out)["passed"] is True
