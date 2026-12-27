"""Tests for self-host-v1.3.2 ports: peer-sparring helpers, multiline quote prefix guard,
30-day echo TTL constant, and prune-before-merge RSI lesson backfill planning.
"""
from __future__ import annotations

import pytest

from weflow.orchestration.peer_sparring import (
    compute_next_slot_cst,
    compute_sparring_metrics,
    evaluate_sparring_followup_turn,
    extract_peer_sparring_signal,
    format_leading_peer_mention,
    select_next_sparring_topic,
    should_skip_sparring_for_recent_activity,
)
from weflow.rsi.lesson_keys import build_rsi_lesson_key_from_text, plan_empty_key_backfill
from weflow.wechat.echo import DEFAULT_PERSISTENT_ECHO_LIMIT, DEFAULT_PERSISTENT_ECHO_WINDOW_S
from weflow.wechat.quote_context import parse_prefixed_paren_quote


def test_format_leading_peer_mention_enforces_index_zero():
    raw = "First paragraph.\n\nSecond paragraph.\n\n@peer_bot How do you arbitrate memory conflicts?"
    out = format_leading_peer_mention(raw, peer="peer_bot")
    assert out.startswith("@peer_bot\u2005")
    assert out.find("@peer_bot") == 0
    assert out.count("@peer_bot") == 1
    assert format_leading_peer_mention(out, peer="peer_bot") == out
    assert format_leading_peer_mention("   \n\n  ", peer="peer_bot") == ""


def test_select_next_sparring_topic_rotates_without_repeating_last_four():
    topics = [{"topic_id": f"t{i}", "topic_title": f"Topic {i}"} for i in range(8)]
    recent: list[str] = []
    for _ in range(12):
        nxt = select_next_sparring_topic(topics, recent, no_repeat_window=4)
        assert nxt["topic_id"] not in recent[-4:]
        recent.append(nxt["topic_id"])
    assert len(set(recent[:8])) == 8


def test_sparring_guardrails_and_metrics():
    assert compute_next_slot_cst(["09:30", "13:30", "17:30", "21:30"], now_ts=1_798_335_000.0) in {
        "09:30", "13:30", "17:30", "21:30"
    }
    skip, reason = should_skip_sparring_for_recent_activity(1000.0, now_ts=1500.0, active_window_s=1200.0)
    assert skip is True and "500s" in reason
    skip_force, _ = should_skip_sparring_for_recent_activity(
        1000.0, now_ts=1500.0, active_window_s=1200.0, force_ignore_recent=True
    )
    assert skip_force is False

    ok_wait, reason_wait = evaluate_sparring_followup_turn(
        turns_used=0, last_turn_ts=1000.0, now_ts=1025.0, max_turns=3, min_spacing_s=60.0
    )
    assert ok_wait is False and "spacing" in reason_wait
    ok_cap, reason_cap = evaluate_sparring_followup_turn(
        turns_used=3, last_turn_ts=1000.0, now_ts=1200.0, max_turns=3, min_spacing_s=60.0
    )
    assert ok_cap is False and "cap_reached" in reason_cap
    ok_go, _ = evaluate_sparring_followup_turn(
        turns_used=1, last_turn_ts=1000.0, now_ts=1065.0, max_turns=3, min_spacing_s=60.0
    )
    assert ok_go is True

    sig = extract_peer_sparring_signal("Memory", "Keep raw turns append-only. Resolve conflicts by turn ID.")
    assert sig.startswith("[Memory]")

    metrics = compute_sparring_metrics(
        [
            {
                "status": "sent",
                "sent_at": 1_798_416_000.0,
                "mention_index": 0,
                "peer_replied": 1,
                "peer_reply_latency_s": 18.5,
                "extracted_signal": sig,
            },
            {
                "status": "skipped_active_chat",
                "scheduled_for": 1_798_419_000.0,
                "mention_index": -1,
                "peer_replied": 0,
            },
        ],
        today_prefix="2026-12-28",
    )
    assert metrics["total_sent"] == 1
    assert metrics["total_replied"] == 1
    assert metrics["reply_rate"] == 1.0
    assert metrics["avg_reply_latency_s"] == 18.5
    assert metrics["leading_mention_compliance_pct"] == 100.0
    assert metrics["extracted_signals_count"] == 1


def test_pr143_reconciliation_helpers():
    assert DEFAULT_PERSISTENT_ECHO_WINDOW_S == 2592000.0
    assert DEFAULT_PERSISTENT_ECHO_LIMIT == 1000

    body, sender, qtext = parse_prefixed_paren_quote(
        "(Quote Alice's message: Line one\nLine two) Can we verify the retry policy?"
    )
    assert sender == "Alice"
    assert "Line two" in qtext
    assert body == "Can we verify the retry policy?"

    k1 = build_rsi_lesson_key_from_text("workflow", "[workflow] Avoid duplicate retries")
    updates, deletes = plan_empty_key_backfill(
        [
            ("m1", "global:internal", "[workflow] Avoid duplicate retries"),
            ("m2", "global:internal", "[workflow] Keep leading mention at index 0"),
        ],
        {"global:internal": {k1}},
    )
    assert deletes == ["m1"]
    assert len(updates) == 1 and updates[0][0] == "m2"
