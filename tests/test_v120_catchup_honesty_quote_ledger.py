"""Offline tests for self-host-v1.3.0 (R25): quote context, catch-up, claim gate, dual ledger, RSI keys, and live adapters."""
from __future__ import annotations

import ast
import ipaddress
import math
from pathlib import Path
import re
import sys
from unittest.mock import patch

import pytest

from examples.live_adapter_contract import run_contract, validate_worker_endpoint
from weflow.agentops.dual_ledger import DualStageLatencyLedger, STAGE_LATENCY_FIELDS, is_tool_result_ok
from weflow.egm.claim_gate import CapabilitySpec, ClaimVerdict, verify_capability_claims
from weflow.rsi.lesson_keys import (
    build_rsi_lesson_key_from_text,
    build_rsi_lesson_memory_key,
    lesson_content_sha256,
    parse_rsi_lesson_memory_key,
)
from weflow.wechat.catchup import (
    CatchupCandidate,
    CatchupSeenStore,
    DEFAULT_FRESHNESS_WINDOW_S,
    evaluate_catchup_batch,
    has_meaningful_digest_overlap,
)
from weflow.wechat.quote_context import (
    FORBIDDEN_DESKTOP_KEYS,
    assert_safe_desktop_keys,
    check_multiline_quote_preview_bounds,
    is_implicit_quote_to_assistant,
    split_quote_envelope,
)
from weflow_site.sanitization import scan_tier_b

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def no_http():
    with patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected HTTP request")) as req:
        yield
        req.assert_not_called()


# ---------------------------------------------------------------------------
# 1. Quote context, implicit assistant targeting, preview bounds & Escape guard
# ---------------------------------------------------------------------------

def test_split_quote_envelope_en_and_zh_prefix_and_suffix():
    assert split_quote_envelope("") == ("", "", "")
    assert split_quote_envelope("plain question") == ("plain question", "", "")

    assert split_quote_envelope("(Quote Alice's message: old cut v2) Please check audio.") == (
        "Please check audio.",
        "Alice",
        "old cut v2",
    )
    assert split_quote_envelope("（Quote Alice’s message：old cut v2）Keep soundtrack.") == (
        "Keep soundtrack.",
        "Alice",
        "old cut v2",
    )
    assert split_quote_envelope("(引用 评审员的消息: 请发第二版) 已补发审片日期") == (
        "已补发审片日期",
        "评审员",
        "请发第二版",
    )
    assert split_quote_envelope("（引用 助手：周四可取件）改成周五了吗？") == (
        "改成周五了吗？",
        "助手",
        "周四可取件",
    )
    assert split_quote_envelope("Include the date.\nQuote Assistant's message: Cut v2 is ready.") == (
        "Include the date.",
        "Assistant",
        "Cut v2 is ready.",
    )
    assert split_quote_envelope("把日期也带上\n（引用 小草助手的消息：第二版已审核通过）") == (
        "把日期也带上",
        "小草助手",
        "第二版已审核通过",
    )


def test_is_implicit_quote_to_assistant():
    assert is_implicit_quote_to_assistant(
        "(Quote Assistant's message: Cut v2 verified.) Add the date please.",
        ["assistant", "WeFlow"],
    )
    assert is_implicit_quote_to_assistant(
        "补充一下日期\n引用 小草的消息：第二版已经核验",
        ["@小草"],
    )
    assert not is_implicit_quote_to_assistant(
        "(Quote Reviewer's message: Cut v2 verified.) Add the date please.",
        ["Assistant"],
    )
    assert not is_implicit_quote_to_assistant("No quote here at all.", ["Assistant"])
    assert not is_implicit_quote_to_assistant(
        "Quote Assistant's message: only a quote with empty body",
        ["Assistant"],
    )
    assert not is_implicit_quote_to_assistant(
        "(Quote Assistant's message: hello) reply",
        [],
    )


def test_check_multiline_quote_preview_bounds():
    # Composer shifted upward by 40px for a multiline quote preview
    up = check_multiline_quote_preview_bounds(620, 580, (100, 584, 540, 620), min_visible_px=12)
    assert up.ok is True and bool(up) is True
    assert up.visible_px == 36
    assert up.input_shift_px == -40
    assert up.effective_top == 580

    # Text input shifted downward by 48px
    down = check_multiline_quote_preview_bounds(
        600, 648, {"left": 100, "top": 604, "right": 500, "bottom": 644}, min_visible_px=12
    )
    assert down.ok is True and down.visible_px == 40 and down.input_shift_px == 48

    # Dict x/y/width/height & 2-tuple support
    xywh = check_multiline_quote_preview_bounds(600, 600, {"x": 80, "y": 605, "width": 320, "height": 18})
    assert xywh.ok is True and xywh.visible_px == 18
    two_tuple = check_multiline_quote_preview_bounds(600, 600, (605, 617), min_visible_px=12)
    assert two_tuple.ok is True and two_tuple.visible_px == 12

    # Clipped to 11px -> fail closed
    clipped = check_multiline_quote_preview_bounds(620, 580, (100, 570, 540, 591), min_visible_px=12)
    assert clipped.ok is False and clipped.visible_px == 11 and clipped.reason == "preview_clipped_below_minimum"

    # Detached above composer (inside message list) -> fail closed
    detached = check_multiline_quote_preview_bounds(620, 580, (100, 320, 540, 380), min_visible_px=12)
    assert detached.ok is False and detached.reason == "preview_above_composer_bounds"

    # Malformed / bool / missing boxes -> fail closed
    assert check_multiline_quote_preview_bounds(620, 580, None).ok is False
    assert check_multiline_quote_preview_bounds(True, 580, (100, 584, 540, 620)).ok is False
    assert check_multiline_quote_preview_bounds(620, 580, (540, 584, 100, 620)).ok is False


def test_forbidden_desktop_keys_blocks_escape_variants():
    assert FORBIDDEN_DESKTOP_KEYS == frozenset({"Escape"})
    assert assert_safe_desktop_keys(["Ctrl+V", "Return", "Page_Up"]) == ("Ctrl+V", "Return", "Page_Up")
    assert assert_safe_desktop_keys("Enter") == ("Enter",)
    for bad in ("Escape", "escape", "ESC", "Ctrl+Escape", "Shift+Esc", "XK_Escape", "", "   "):
        with pytest.raises(ValueError):
            assert_safe_desktop_keys([bad])


# ---------------------------------------------------------------------------
# 2. Catch-up overlap, SQLite CatchupSeenStore, 1800s freshness & max-1 reply
# ---------------------------------------------------------------------------

def test_has_meaningful_digest_overlap():
    assert has_meaningful_digest_overlap(
        "Please check the Thursday parcel pickup schedule!",
        "Daily digest: Thursday parcel pickup schedule moved to depot B.",
    )
    assert has_meaningful_digest_overlap(
        "请核对第二版审片清单与导出摘要，谢谢！",
        "今日汇总：已核对第二版审片清单与导出摘要并归档。",
    )
    # Only 9 normalized characters overlap (< default min_chars=10)
    assert not has_meaningful_digest_overlap("abcdefghi111", "abcdefghi222", min_chars=10)
    assert not has_meaningful_digest_overlap("short", "short", min_chars=10)
    assert not has_meaningful_digest_overlap("abcdef", "abcdef", min_chars=3)


def test_catchup_seen_store_and_batch_evaluation(tmp_path: Path):
    db_path = tmp_path / "catchup_seen.sqlite3"
    store = CatchupSeenStore(db_path)
    now = 1_750_000_000.0
    assert DEFAULT_FRESHNESS_WINDOW_S == 1800.0

    # Pre-mark one seen event and confirm reopen persistence
    assert store.mark_seen("room-a", "evt-prior", text="older item", disposition="eligible", seen_at=now - 500) is True
    assert store.mark_seen("room-a", "evt-prior", text="older item", disposition="eligible", seen_at=now - 400) is False
    reopened = CatchupSeenStore(db_path)
    assert reopened.is_seen("room-a", "evt-prior") is True
    assert reopened.count("room-a") == 1

    candidates = [
        CatchupCandidate("evt-prior", "room-a", "u1", "Need status on cut v2.", now - 100),
        CatchupCandidate("evt-stale", "room-a", "u1", "Question from 31 minutes ago.", now - 1801),
        CatchupCandidate("evt-boundary", "room-a", "u2", "Exact 1800s boundary request for cut v2.", now - 1800),
        CatchupCandidate("evt-echo-flag", "room-a", "u3", "Echoed assistant text.", now - 60, is_echo=True),
        CatchupCandidate("evt-echo-name", "room-a", "Assistant", "Another self bubble.", now - 55),
        CatchupCandidate("evt-notice", "room-a", "sys", "张三邀请李四加入了群聊", now - 50),
        CatchupCandidate("evt-other", "room-a", "u4", "@editor please send v3", now - 45, addressed_to_other=True),
        CatchupCandidate("evt-chitchat", "room-a", "u5", "收到！", now - 40),
        CatchupCandidate("evt-anchored-id", "room-a", "u6", "Already answered by anchor id.", now - 35, anchor_reply_id="r-1"),
        CatchupCandidate(
            "evt-anchored-text",
            "room-a",
            "u7",
            "Please confirm the review checksum for cut v2 before export.",
            now - 30,
        ),
        CatchupCandidate(
            "evt-digest",
            "room-a",
            "u8",
            "Thursday parcel pickup schedule confirmed for warehouse B.",
            now - 25,
        ),
        CatchupCandidate("evt-keep-2", "room-a", "u9", "Can you verify the audio track on cut v2?", now - 15),
    ]

    plan = evaluate_catchup_batch(
        candidates,
        room_id="room-a",
        now=now,
        seen_store=reopened,
        anchored_reply_texts=["Reply anchored: review checksum for cut v2 matches manifest."],
        daily_digest_texts=["Summary: Thursday parcel pickup schedule confirmed for warehouse B."],
        assistant_names=["Assistant"],
        mark_seen=True,
    )

    assert plan.should_reply is True
    assert plan.max_replies == 1
    assert [c.event_id for c in plan.selected] == ["evt-boundary", "evt-keep-2"]
    assert "evt-boundary" in plan.aggregated_prompt and "evt-keep-2" in plan.aggregated_prompt

    reasons = {d.event_id: d.reason for d in plan.suppressed}
    assert reasons == {
        "evt-prior": "already_seen",
        "evt-stale": "stale_outside_freshness_window",
        "evt-echo-flag": "echo",
        "evt-echo-name": "echo",
        "evt-notice": "system_notice",
        "evt-other": "addressed_to_other",
        "evt-chitchat": "chitchat_or_noise",
        "evt-anchored-id": "anchored_reply_exists",
        "evt-anchored-text": "anchored_reply_exists",
        "evt-digest": "covered_by_daily_digest",
    }

    # Re-evaluating the same selected events after mark_seen=True suppresses everything
    second = evaluate_catchup_batch(
        [candidates[2], candidates[-1]],
        room_id="room-a",
        now=now + 10,
        seen_store=reopened,
    )
    assert second.should_reply is False
    assert second.max_replies == 0
    assert second.aggregated_prompt == ""
    assert all(d.reason == "already_seen" for d in second.suppressed)

    # Cross-room mixing fails closed
    with pytest.raises(ValueError, match="Mixed room_id"):
        evaluate_catchup_batch(
            [CatchupCandidate("evt-x", "room-b", "u1", "wrong room", now - 10)],
            room_id="room-a",
            now=now,
        )


# ---------------------------------------------------------------------------
# 3. Claim-vs-Code honesty gate
# ---------------------------------------------------------------------------

def test_claim_gate_blocks_present_tense_claims_on_planned_or_disabled():
    specs = [
        CapabilitySpec("receipt_verify", "live", ("receipt verification", "回执核验")),
        CapabilitySpec("auto_rollback", "planned", ("auto rollback", "自动回滚")),
        CapabilitySpec("voice_transcription", "disabled", ("voice transcription", "语音自动转写")),
    ]

    bad_samples = [
        ("我现在的做法是开启自动回滚保护。", "auto_rollback"),
        ("目前已经上线语音自动转写功能。", "voice_transcription"),
        ("The gateway currently enforces auto rollback on send failures.", "auto_rollback"),
        ("Voice transcription is already live in every room.", "voice_transcription"),
    ]
    for draft, expected_key in bad_samples:
        verdict = verify_capability_claims(draft, specs)
        assert isinstance(verdict, ClaimVerdict)
        assert verdict.ok is False and bool(verdict) is False
        assert any(v.capability_key == expected_key for v in verdict.violations), draft

    # Honest prose, live capabilities, and explicit negations must pass
    good_samples = [
        "Receipt verification is already live, while auto rollback is planned.",
        "回执核验目前已经上线，但自动回滚尚未上线。",
        "We do not currently enforce auto rollback; it remains planned.",
        "Voice transcription is not already live and is currently disabled.",
        "目前已经上线回执核验。",
    ]
    for draft in good_samples:
        verdict = verify_capability_claims(draft, specs)
        assert verdict.ok is True and verdict.violations == (), draft

    # Fallback key matching when claim_patterns is empty
    fallback_verdict = verify_capability_claims(
        "Our worker currently enforces sandbox_attestation.",
        [CapabilitySpec("sandbox_attestation", "planned")],
    )
    assert fallback_verdict.ok is False

    with pytest.raises(ValueError):
        CapabilitySpec("bad", "unknown_status")


# ---------------------------------------------------------------------------
# 4. Dual transport-vs-payload truth ledger & 6-stage latencies
# ---------------------------------------------------------------------------

def test_is_tool_result_ok_and_dual_stage_latency_ledger(tmp_path: Path):
    assert is_tool_result_ok("ok") is True
    assert is_tool_result_ok(None) is True
    assert is_tool_result_ok({"ok": True, "status": "accepted"}) is True
    assert is_tool_result_ok({"ok": False, "status": "accepted"}) is False
    assert is_tool_result_ok({"status": "error"}) is False
    assert is_tool_result_ok({"status": "DENIED"}) is False
    assert is_tool_result_ok({"status": " failed "}) is False

    db = tmp_path / "dual_ledger.sqlite3"
    ledger = DualStageLatencyLedger(db)

    # HTTP 200 with inner denied payload -> silent_failure=True
    r1 = ledger.record(
        trace_id="t1",
        tool_name="forge_dispatch",
        transport_status=200,
        payload={"ok": True, "status": "denied", "error": "scope_denied"},
        poll_ms=10.0,
        queue_wait_ms=5.0,
        context_read_ms=10890.0,
        llm_ms=320.0,
        quote_ms=25.0,
        send_ms=40.0,
        room_id="room-1",
    )
    assert r1.transport_ok is True
    assert r1.payload_ok is False
    assert r1.effective_ok is False
    assert r1.silent_failure is True
    assert r1.error_code == "scope_denied"

    # Healthy SQLite read path
    r2 = ledger.record(
        trace_id="t2",
        tool_name="sqlite_lookup",
        transport_status=200,
        payload={"ok": True, "status": "ok"},
        poll_ms=8.0,
        queue_wait_ms=2.0,
        context_read_ms=18.0,
        llm_ms=280.0,
        quote_ms=15.0,
        send_ms=30.0,
        room_id="room-1",
    )
    assert r2.effective_ok is True and r2.silent_failure is False

    # Transport 504 error
    r3 = ledger.record(
        trace_id="t3",
        tool_name="forge_dispatch",
        transport_status=504,
        payload=None,
        poll_ms=12.0,
        queue_wait_ms=6.0,
        context_read_ms=20.0,
        llm_ms=0.0,
        quote_ms=0.0,
        send_ms=0.0,
        room_id="room-1",
    )
    assert r3.transport_ok is False and r3.effective_ok is False and r3.silent_failure is False

    # Reopen SQLite and verify summary & silent failure filtering
    reopened = DualStageLatencyLedger(db)
    assert len(reopened.entries(only_silent_failures=True)) == 1
    summary = reopened.summary(room_id="room-1")
    assert summary["total_calls"] == 3
    assert summary["transport_ok_count"] == 2
    assert summary["payload_ok_count"] == 2
    assert summary["effective_ok_count"] == 1
    assert summary["silent_failure_count"] == 1
    assert summary["bottleneck_stage"] == "context_read_ms"
    assert set(STAGE_LATENCY_FIELDS) <= set(summary["stage_averages_ms"])

    with pytest.raises(ValueError):
        ledger.record(trace_id="bad", tool_name="x", transport_status=200, poll_ms=-1.0)
    with pytest.raises(ValueError):
        ledger.record(trace_id="bad", tool_name="x", transport_status=200, llm_ms=math.nan)


# ---------------------------------------------------------------------------
# 5. Deterministic RSI lesson keys
# ---------------------------------------------------------------------------

def test_rsi_lesson_memory_keys():
    digest = "A1B2C3D4E5F607089999"
    assert build_rsi_lesson_memory_key("Desktop-Safety / Escape!", digest) == "rsi_lesson:desktop_safety_escape:a1b2c3d4e5f60708"
    assert build_rsi_lesson_memory_key("  ", "12345678") == "rsi_lesson:other:12345678"
    with pytest.raises(ValueError, match="content_sha256 required"):
        build_rsi_lesson_memory_key("ops", "1234567")

    key_lf = build_rsi_lesson_key_from_text("Catchup Overlap", "Line 1\nLine 2")
    key_crlf = build_rsi_lesson_key_from_text("Catchup Overlap", "  Line 1\r\nLine 2  ")
    assert key_lf == key_crlf
    cat, short_hash = parse_rsi_lesson_memory_key(key_lf)
    assert cat == "catchup_overlap"
    assert short_hash == lesson_content_sha256("Line 1\nLine 2")[:16]


# ---------------------------------------------------------------------------
# 6. Offline live adapter contract + stdlib-only + zero-leak guardrails
# ---------------------------------------------------------------------------

def test_live_adapter_contract_runs_offline():
    result = run_contract()
    assert result["all_checks_passed"] is True
    assert result["lifecycle"] == ["presence", "inbox", "claim", "heartbeat", "result", "receipt"]
    assert result["endpoints"]["local_loopback"] == "http://127.0.0.1:8769"
    assert result["endpoints"]["remote_example"] == "https://forge.example.test"

    with pytest.raises(ValueError):
        validate_worker_endpoint("http://forge.example.test")


def test_new_modules_are_stdlib_only_and_v120_files_are_sanitized():
    new_modules = [
        REPO_ROOT / "weflow/wechat/quote_context.py",
        REPO_ROOT / "weflow/wechat/catchup.py",
        REPO_ROOT / "weflow/egm/claim_gate.py",
        REPO_ROOT / "weflow/agentops/dual_ledger.py",
        REPO_ROOT / "weflow/rsi/lesson_keys.py",
    ]
    stdlib = sys.stdlib_module_names
    for path in new_modules:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top in stdlib or top == "weflow", (path.name, top)
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    top = node.module.split(".")[0]
                    assert top in stdlib or top == "weflow", (path.name, top)

    # Zero private IPv4 literals and Tier-B clean across all v1.2.0 files
    v120_files = [
        *new_modules,
        REPO_ROOT / "examples/live_adapter_contract.py",
        REPO_ROOT / "docs/TRADEOFFS.md",
        REPO_ROOT / "docs/LIVE-ADAPTERS.md",
        REPO_ROOT / "docs/RUNTIME-MAP.md",
        REPO_ROOT / "CHANGELOG.md",
        REPO_ROOT / "README.md",
    ]
    ipv4_re = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")

    for path in v120_files:
        text = path.read_text(encoding="utf-8")
        assert scan_tier_b(text, label=path.name, forbid_cjk_home=True) == []
        for match in ipv4_re.finditer(text):
            try:
                addr = ipaddress.ip_address(match.group(0))
            except ValueError:
                continue
            assert not (addr.is_private and not addr.is_loopback), (path.name, match.group(0))
