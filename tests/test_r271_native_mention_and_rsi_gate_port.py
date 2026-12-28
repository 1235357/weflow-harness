"""Tests for self-host-v1.3.3 ports: Linux mention-popup AT-SPI matching,
A/B mention_mode stats, ISO-8601 UTC coercion, and honest 7-day RSI gate metrics.
"""
from __future__ import annotations

from weflow.orchestration.peer_sparring import (
    compute_mention_mode_stats,
    compute_rsi_gate_metrics_7d,
    epoch_to_iso_utc,
    evaluate_sparring_followup_turn,
    should_skip_sparring_for_recent_activity,
)
from weflow.wechat.linux_snapshot import (
    find_mention_popup_items,
    find_mention_popup_match,
)


def _popup_nodes(names: list[str], *, x: int = 634, base_y: int = 651) -> list[dict]:
    total_h = max(34, len(names) * 34)
    nodes = [
        {"role": "frame", "name": "Weixin", "depth": 0, "x": 341, "y": 166, "w": 918, "h": 667, "top_frame": "Weixin"},
        {"role": "list item", "name": "peer_bot", "depth": 17, "x": 660, "y": 400, "w": 420, "h": 32, "top_frame": "Weixin", "visible": True, "showing": True},
        {"role": "filler", "name": "", "depth": 0, "x": x - 29, "y": base_y - 29, "w": 227, "h": total_h + 58, "top_frame": ""},
        {"role": "filler", "name": "", "depth": 1, "x": x - 4, "y": base_y - 4, "w": 177, "h": total_h + 8, "top_frame": ""},
        {"role": "list", "name": "", "depth": 2, "x": x, "y": base_y, "w": 169, "h": total_h, "top_frame": ""},
    ]
    for idx, nm in enumerate(names):
        nodes.append({
            "role": "list item",
            "name": nm,
            "depth": 3,
            "x": x,
            "y": base_y + idx * 34,
            "w": 169,
            "h": 33,
            "top_frame": "",
            "visible": True,
            "showing": True,
        })
    return nodes


def test_find_mention_popup_match_exact_and_fail_closed():
    nodes = _popup_nodes(["Alice", "peer_bot", "Bob"])
    items = find_mention_popup_items(nodes, frame_x=341, frame_y=166, input_x=672, input_y=695)
    assert [i["name"] for i in items] == ["Alice", "peer_bot", "Bob"]

    match, reason, cands = find_mention_popup_match(
        nodes, "peer_bot", frame_x=341, frame_y=166, input_x=672, input_y=695,
    )
    assert reason == "ok" and match is not None and match["name"] == "peer_bot"
    assert cands == ["Alice", "peer_bot", "Bob"]

    ambig_match, ambig_reason, _ = find_mention_popup_match(
        _popup_nodes(["peer_bot", "peer_bot"]), "peer_bot", frame_x=341, frame_y=166, input_x=672, input_y=695,
    )
    assert ambig_match is None and ambig_reason == "mention_popup_ambiguous"

    mis_match, mis_reason, _ = find_mention_popup_match(
        _popup_nodes(["peer_bot_2"]), "peer_bot", frame_x=341, frame_y=166, input_x=672, input_y=695,
    )
    assert mis_match is None and mis_reason == "mention_popup_target_mismatch"


def test_mention_mode_stats_and_rsi_gate_metrics_honesty():
    assert epoch_to_iso_utc(None) is None
    assert epoch_to_iso_utc(1_798_412_198.3974762) == "2026-12-27T22:56:38Z"

    now = 1_798_416_000.0
    sessions = [
        {"status": "sent", "sent_at": now - 7200, "mention_index": 0, "mention_mode": "leading_prefix", "peer_replied": 0},
        {"status": "sent", "sent_at": now - 3600, "mention_index": 0, "mention_mode": "native_picker", "peer_replied": 1, "peer_reply_latency_s": 14.2},
    ]
    ab = compute_mention_mode_stats(sessions)
    assert ab["leading_prefix"] == {"sent": 1, "replied": 0, "reply_rate": 0.0, "avg_reply_latency_s": None}
    assert ab["native_picker"] == {"sent": 1, "replied": 1, "reply_rate": 1.0, "avg_reply_latency_s": 14.2}

    gate_small = compute_rsi_gate_metrics_7d(
        sessions, now_ts=now, intel_errors_12h=0, reply_inflight=0, work_admission="open",
    )
    assert gate_small["sample_count_7d"] == 2
    assert gate_small["reply_rate_7d"] is None
    assert gate_small["status"] == "insufficient_data"
    assert gate_small["grounded_honesty_rate_7d"] is None
    assert gate_small["zero_noise_pass"] is True

    sessions.append(
        {"status": "sent", "sent_at": now - 600, "mention_index": 0, "mention_mode": "native_picker", "peer_replied": 1, "peer_reply_latency_s": 22.8}
    )
    gate_ready = compute_rsi_gate_metrics_7d(
        sessions, now_ts=now, intel_errors_12h=0, reply_inflight=0, work_admission="open",
    )
    assert gate_ready["sample_count_7d"] == 3
    assert gate_ready["reply_rate_7d"] == round(2 / 3, 4)
    assert gate_ready["native_picker_sent_7d"] == 2
    assert gate_ready["native_picker_replied_7d"] == 2
    assert gate_ready["status"] == "ready"


def test_unlimited_zero_cooldown_sparring_mode():
    ok, reason = evaluate_sparring_followup_turn(
        turns_used=50, last_turn_ts=1000.0, now_ts=1001.0, max_turns=0, min_spacing_s=0.0,
    )
    assert ok is True and reason == "allowed"
    ok_none, _ = evaluate_sparring_followup_turn(
        turns_used=99, last_turn_ts=1000.0, now_ts=1000.1, max_turns=None, min_spacing_s=0.0,
    )
    assert ok_none is True
    skip, _ = should_skip_sparring_for_recent_activity(1000.0, now_ts=1005.0, active_window_s=0.0)
    assert skip is False
