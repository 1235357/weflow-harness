"""Tests for WeFlow-Harness v6.1.0: Sticker Vision, 3-Mode Group Memory & Protocol-Agnostic TransportAdapter."""
from __future__ import annotations

import base64
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

import weflow
from weflow import (
    FORBIDDEN_PROTOCOLS,
    DualQwenVisionClient,
    GroupMemoryPolicy,
    InboundEnvelope,
    StickerToImagePipeline,
    TransportAdapter,
    WeComExternalGroupAdapter,
    Win32UIATransportAdapter,
    compact_history_segments,
    resolve_group_session_key,
    translate_text_emojis,
    validate_transport_policy,
)


def _make_png_bytes(color: tuple[int, int, int] = (20, 70, 180)) -> bytes:
    from PIL import Image

    im = Image.new("RGB", (96, 96), color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _make_gif_bytes() -> bytes:
    from PIL import Image, ImageDraw

    f1 = Image.new("RGB", (96, 96), (255, 213, 0))
    ImageDraw.Draw(f1).ellipse([20, 20, 76, 76], fill=(220, 40, 40))
    f2 = Image.new("RGB", (96, 96), (255, 213, 0))
    ImageDraw.Draw(f2).rectangle([20, 20, 76, 76], fill=(0, 80, 190))
    buf = io.BytesIO()
    f1.save(buf, format="GIF", save_all=True, append_images=[f2], duration=150, loop=0)
    return buf.getvalue()


def test_v610_version_and_lazy_import_footprint():
    assert tuple(int(p) for p in weflow.__version__.split(".")[:3]) >= (6, 1, 0)
    code = (
        "import sys, weflow; "
        "subs = [m for m in sys.modules if m.startswith('weflow.')]; "
        "print(len(subs), weflow.__version__)"
    )
    out = subprocess.check_output([sys.executable, "-c", code], text=True).strip()
    sub_count, ver = out.split()
    assert int(sub_count) == 0
    assert ver == weflow.__version__


def test_wechat_emoji_translation_and_sticker_pipeline():
    enriched, tags = translate_text_emojis("[捂脸] 进度稍微卡住 [旺柴]")
    assert len(tags) == 2
    assert "[微信表情语义:" in enriched

    static_norm = StickerToImagePipeline.normalize_bytes_to_png(_make_png_bytes())
    assert static_norm["ok"] is True
    assert static_norm["frames_used"] == 1
    assert static_norm["data_uri"].startswith("data:image/png;base64,")

    gif_norm = StickerToImagePipeline.normalize_bytes_to_png(_make_gif_bytes(), is_sticker=True)
    assert gif_norm["ok"] is True
    assert gif_norm["source_format"] == "GIF"
    assert gif_norm["frames_used"] == 2
    assert gif_norm["width"] > 96


def test_dual_qwen_vision_failover_and_reasoning_fallback():
    client = DualQwenVisionClient(
        endpoints=[
            {"name": "vision_primary", "url": "https://primary.example.test/v1/chat/completions", "model": "qwen-fp4"},
            {"name": "vision_backup", "url": "http://fallback.example.test/v1/chat/completions", "model": "qwen-a5000"},
        ]
    )
    b64 = base64.b64encode(_make_png_bytes()).decode("ascii")
    calls: list[str] = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self._data = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=28.0, context=None):
        calls.append(req.full_url)
        if "primary.example.test" in req.full_url:
            raise TimeoutError("simulated primary congestion")
        return _FakeResp({"choices": [{"message": {"content": "", "reasoning_content": "蓝底橙块测试图"}}]})

    with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        res = client.analyze_media(image_base64=b64, is_sticker=False)

    assert res["ok"] is True
    assert res["endpoint"] == "vision_backup"
    assert "蓝底橙块" in res["description"]
    assert len(calls) == 2


def test_three_mode_group_memory_and_segment_compaction():
    p_clamped = GroupMemoryPolicy(memory_mode="hybrid_dual_track", memory_turns=150)
    assert p_clamped.memory_turns == 100
    with pytest.raises(ValueError):
        GroupMemoryPolicy(memory_mode="unknown_mode", memory_turns=50)

    assert resolve_group_session_key("自适应", "alice", memory_mode="shared_group") == "自适应"
    assert resolve_group_session_key("自适应", "alice", memory_mode="per_member") == "自适应::member:alice"
    assert resolve_group_session_key("自适应", "bob", memory_mode="hybrid_dual_track") == "自适应::member:bob"

    turns = [{"role": "user" if i % 2 == 0 else "assistant", "sender_name": f"u{i%3}", "content": f"第{i}轮讨论内容"} for i in range(40)]
    compacted = compact_history_segments(turns, max_turns=30, tail_keep=10)
    assert compacted[0]["role"] == "system"
    assert "历史分段压缩摘要" in compacted[0]["content"]
    assert len(compacted) == 11  # 1 summary + 10 verbatim tail turns


def test_transport_adapters_and_forbidden_protocol_policy():
    assert "native_dll_hook" in FORBIDDEN_PROTOCOLS
    assert "unofficial_ipad_protocol" in FORBIDDEN_PROTOCOLS

    for bad in ("native_dll_hook", "unofficial_ipad_protocol", "sqlcipher_db_decrypt"):
        with pytest.raises(ValueError):
            validate_transport_policy(bad)

    uia = Win32UIATransportAdapter()
    wecom = WeComExternalGroupAdapter(corp_id="ww_test", agent_id="100001", configured=True)
    assert isinstance(uia, TransportAdapter)
    assert isinstance(wecom, TransportAdapter)

    env1 = uia.normalize_inbound({"chat_id": "自适应", "sender_id": "u1", "text": "[OK]", "msg_type": "sticker"})
    env2 = wecom.normalize_inbound({"ChatId": "wr_ext_01", "ExternalUserID": "wm_123", "Content": "报价", "MsgType": "emotion"})
    assert isinstance(env1, InboundEnvelope) and env1.is_sticker is True
    assert env2.sender_id == "wm_123" and env2.is_sticker is True
