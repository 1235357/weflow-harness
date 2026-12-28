"""Public parity tests for R27.5 deep article reader and Read-Before-Reply gate."""
from __future__ import annotations

from weflow.wechat.article_reader import (
    build_deep_reading_context,
    clean_html_article,
    is_article_link_card_event,
    should_defer_autonomous_link_card,
    smart_excerpt,
)


def test_clean_html_article_extracts_js_content():
    doc = """
    <html><head><meta property="og:title" content="Deep Note"/><meta name="author" content="Lab"/></head>
    <body><nav>noise</nav><div id="js_content"><div><p>Line one auth.</p></div><p>Line two limits.</p></div><footer>foot</footer></body></html>
    """
    title, author, body = clean_html_article(doc)
    assert title == "Deep Note"
    assert author == "Lab"
    assert "Line one auth." in body
    assert "Line two limits." in body
    assert "noise" not in body
    assert "foot" not in body


def test_smart_excerpt_and_read_before_reply_gate():
    big = ("A" * 14000) + ("M" * 6000) + "ENDING_OK"
    ex, trunc = smart_excerpt(big, max_chars=18000)
    assert trunc is True
    assert ex.endswith("ENDING_OK")
    assert "中段已折叠" in ex

    assert is_article_link_card_event("[Link]Demo Article")
    assert should_defer_autonomous_link_card(is_autonomous=True, explicit_mention=False, has_full_article=False) is True
    assert should_defer_autonomous_link_card(is_autonomous=True, explicit_mention=False, has_full_article=True) is False
    assert should_defer_autonomous_link_card(is_autonomous=False, explicit_mention=True, has_full_article=False) is False

    assert "尚未读取" in build_deep_reading_context({"ok": False}, card_title="Demo")
    assert "验证门禁" in build_deep_reading_context({"ok": False, "blocked_by_verification": True}, card_title="Demo")
    assert "已深入阅读推文正文" in build_deep_reading_context({"ok": True, "excerpt": "x" * 200, "full_char_count": 200})
