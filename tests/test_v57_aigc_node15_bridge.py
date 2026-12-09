"""Phase N / WeFlow-Harness v5.7.0 unit tests: Node-15 8-GPU 4K/Audio Worker Bridge, Voice/Music/Video Catalog & 4K Gate."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import weflow
from weflow import (
    NODE15_DEFAULT_SPEC,
    HybridRAGStore,
    MultimodalStudio,
    Node15WorkerClient,
    SocialDistributionHub,
    Storefront4KPreflightGate,
    VoiceMusicVideoCatalog,
    WeFlowMCPServer,
)


def test_v57_version_spec_and_local_30_mcp_tools_preserved(tmp_path: Path):
    ver_tuple = tuple(int(p) for p in weflow.__version__.split("."))
    assert ver_tuple >= (5, 7, 0)
    assert NODE15_DEFAULT_SPEC["base_url"] == "http://192.168.51.15:8775"
    assert NODE15_DEFAULT_SPEC["gpu_count"] == 8
    assert NODE15_DEFAULT_SPEC["vram_total_gb"] == 208.0
    assert NODE15_DEFAULT_SPEC["idle_vram_mib"] == 0
    assert NODE15_DEFAULT_SPEC["min_4k_resolution"] == (2160, 3840)

    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) >= 30


def test_v57_storefront_4k_preflight_gate():
    ok = Storefront4KPreflightGate.evaluate(2160, 3848, has_blur_data_url=True)
    assert ok["gate_id"] == "G_4K_RES_STRICT_V2"
    assert ok["zero_token"] is True
    assert ok["passed"] is True
    assert ok["reasons"] == []
    assert ok["recommended_action"] == "PASS"

    low_res = Storefront4KPreflightGate.evaluate(359, 639, has_blur_data_url=False)
    assert low_res["passed"] is False
    assert len(low_res["reasons"]) == 2
    assert "359x639" in low_res["reasons"][0]
    assert "blurDataURL" in low_res["reasons"][1]
    assert "/v1/media/upscale-4k" in low_res["recommended_action"]


def test_v57_voice_music_video_catalog_readiness():
    full_probe = {
        "components": {
            "cosyvoice_tts": {"ready": True},
            "ace_step_music": {"ready": True},
            "whisper_asr": {"ready": True},
            "ffmpeg_tools": {"ready": True},
        },
        "video_engine_api": {"alive": True},
    }
    res_full = VoiceMusicVideoCatalog.summarize_readiness(full_probe)
    assert res_full["ready_count"] == 4
    assert res_full["total_components"] == 4
    assert res_full["missing_components"] == []
    assert res_full["video_engine_alive"] is True
    assert res_full["production_ready"] is True

    partial = VoiceMusicVideoCatalog.summarize_readiness({"cosyvoice_tts": {"ready": True}, "ace_step_music": {"ready": False}})
    assert partial["ready_count"] == 1
    assert partial["production_ready"] is False
    assert "ace_step_music" in partial["missing_components"]


def test_v57_node15_worker_client_mocked_http():
    calls = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=10.0):
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        calls.append({"url": req.full_url, "method": req.get_method(), "body": body, "timeout": timeout})
        if req.full_url.endswith("/health"):
            return _FakeResp({"ok": True, "node_id": "node-15"})
        if req.full_url.endswith("/v1/telemetry"):
            return _FakeResp({"gpu_count": 8, "vram_free_gb": 208.0})
        if req.full_url.endswith("/v1/media/upscale-4k"):
            return _FakeResp({"ok": True, "output_size": [2160, 3848], "meets_4k_gate": True, "blur_data_url": "data:image/webp;base64,AA=="})
        return _FakeResp({"sample_rate": 24000, "peak_dbfs": -8.7})

    client = Node15WorkerClient("http://192.168.51.15:8775/")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        h = client.health()
        t = client.telemetry()
        u = client.upscale_4k("AAAA", target_width=2160, target_height=3840)
        a = client.audio_inspect("BBBB")

    assert h["ok"] is True
    assert t["vram_free_gb"] == 208.0
    assert u["meets_4k_gate"] is True
    assert a["sample_rate"] == 24000
    assert [c["url"] for c in calls] == [
        "http://192.168.51.15:8775/health",
        "http://192.168.51.15:8775/v1/telemetry",
        "http://192.168.51.15:8775/v1/media/upscale-4k",
        "http://192.168.51.15:8775/v1/media/audio-inspect",
    ]
    assert calls[2]["method"] == "POST"
    assert calls[2]["body"]["target_width"] == 2160
