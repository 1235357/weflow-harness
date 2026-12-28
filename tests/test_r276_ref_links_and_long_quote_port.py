"""Public parity tests for R27.6 pointer-article ref extraction and long-quote splitting."""
from __future__ import annotations

from weflow.wechat.article_reader import (
    clean_copied_article_text,
    extract_primary_reference_urls,
)
from weflow.wechat.chat_history import (
    parse_chat_history_item,
    reconcile_senders_from_quotes,
    stitch_viewport_batches,
)


def test_clean_copied_and_extract_primary_refs():
    raw = (
        "Demo MCP\n"
        "Repo: https://github.com/org/demo-mcp\n"
        "Other: https://mp.weixin.qq.com/s/skip\n"
        "Paper: https://arxiv.org/abs/2612.00001\n\n\n"
        "留言\n写留言\n还没有留言，来写首评\n"
    )
    cleaned = clean_copied_article_text(raw)
    assert "留言" not in cleaned
    assert extract_primary_reference_urls(cleaned, limit=2) == [
        "https://github.com/org/demo-mcp",
        "https://arxiv.org/abs/2612.00001",
    ]


def test_long_quote_splits_and_reconciles():
    long_q = "Four steps to deploy: " + ("detail " * 80)
    raw_row = f"What host specs? Bot: {long_q} 2026-12-28 11:46"
    parsed = parse_chat_history_item(raw_row, sender_hint="")
    assert parsed["body"] == "What host specs?"
    assert parsed["quote_sender"] == "Bot"

    fixed = reconcile_senders_from_quotes(stitch_viewport_batches([[
        {"raw_text": raw_row, "sender_ocr": ""},
        {"raw_text": "2C4G works. leon: What host specs? 2026-12-28 11:47", "sender_ocr": "Bot"},
    ]]))
    assert fixed[0]["sender"] == "leon"
