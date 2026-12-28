"""Public parity tests for R27.4 recursive Chat History parser, digest, and capability manifest."""
from __future__ import annotations

from weflow.orchestration.capability_manifest import (
    get_capability_manifest,
    render_capability_manifest_prompt,
)
from weflow.orchestration.group_daily_digest import (
    DEFAULT_GAP_DISCLAIMER,
    build_group_daily_digest_stats,
    format_group_daily_digest_markdown,
)
from weflow.wechat.chat_history import (
    CHAT_HISTORY_SCHEMA,
    build_recursive_history_tree,
    is_chat_history_card_text,
    parse_chat_history_item,
    parse_raw_viewport_batches,
    reconcile_senders_from_quotes,
    stitch_viewport_batches,
)


def test_chat_history_detection_and_parsing():
    assert is_chat_history_card_text("Chat History for Saved Groups\nAlice: hello")
    assert is_chat_history_card_text("聊天记录\n甲: 收到")
    assert not is_chat_history_card_text("ordinary message")

    rec = parse_chat_history_item("@bot summarize Alice: article title 2026-12-25 09:20", sender_hint="Bob")
    assert rec["sender"] == "Bob"
    assert rec["timestamp_text"] == "2026-12-25 09:20"
    assert rec["quote_sender"] == "Alice"
    assert rec["body"] == "@bot summarize"


def test_stitch_and_quote_reconciliation():
    batches = [
        [
            {"raw_text": "@host count me in 2026-12-27 12:24", "sender_ocr": "AS"},
            {"raw_text": "last slot Carol: @host count me in 2026-12-27 12:25", "sender_ocr": ""},
        ],
        [
            {"raw_text": "last slot Carol: @host count me in 2026-12-27 12:25", "sender_ocr": "Host"},
        ],
    ]
    stitched = stitch_viewport_batches(batches)
    assert len(stitched) == 2
    assert stitched[1]["sender"] == "Host"

    fixed = reconcile_senders_from_quotes(stitched)
    assert fixed[0]["sender"] == "Carol"
    assert fixed[0]["sender_source"] == "quote_reconciled"


def test_recursive_tree_and_cycle_guard():
    nested = parse_chat_history_item("Chat History for Inner\nA: hi 2026-12-27 10:00", sender_hint="A")
    child = build_recursive_history_tree("Inner", [], depth=1, max_depth=5, cycle_detected=True)
    tree = build_recursive_history_tree("Outer", [nested], children_by_key={nested["key"]: child})
    assert tree["schema"] == CHAT_HISTORY_SCHEMA
    assert tree["stats"]["nested_cards"] == 1
    assert tree["items"][0]["nested_history"]["cycle_detected"] is True
    assert parse_raw_viewport_batches("Demo", [[{"raw_text": "hi 2026-12-27 10:01"}]])["stats"]["total_items"] == 1


def test_daily_digest_and_capability_manifest():
    stats = build_group_daily_digest_stats([
        {"sender": "Alice", "text": "morning", "timestamp_text": "09:10"},
        {"sender": "Assistant", "text": "hi", "is_bot": True, "timestamp_text": "09:11"},
    ], date_label="2026-12-28")
    assert stats["total_records"] == 2
    assert stats["member_messages"] == 1
    assert stats["bot_replies"] == 1
    assert stats["unique_participants"] == 1
    assert DEFAULT_GAP_DISCLAIMER in format_group_daily_digest_markdown(stats)

    manifest = get_capability_manifest()
    assert manifest["schema"] == "weflow.capability_manifest.v1"
    assert "merged_forward_recursive_parse" in manifest["enabled"]
    assert "send_file_attachment" in manifest["not_supported"]
    assert "Capability manifest" in render_capability_manifest_prompt()
