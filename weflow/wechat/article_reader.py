"""Pure-Python deep article HTML extractor and Read-Before-Reply gate helpers.

Designed for self-hosted chat agents so they read full article content before
commenting autonomously on shared link cards, and fail closed without guessing
when a URL is missing or hits a verification challenge.
"""
from __future__ import annotations

import html
import re
from typing import Any

MAX_EXCERPT_CHARS = 18_000
MIN_DEEP_READ_CHARS = 120
_HEAD_EXCERPT_CHARS = 13_000

_SCRIPT_STYLE_RE = re.compile(
    r"<(?:script|style|noscript|svg|template)\b[^>]*>.*?</(?:script|style|noscript|svg|template)>",
    re.IGNORECASE | re.DOTALL,
)
_BLOCK_BREAK_RE = re.compile(
    r"</?(?:p|div|section|article|br|h[1-6]|li|tr|blockquote|pre)\b[^>]*>",
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
_TITLE_RE = re.compile(r"<title[^>]*>(?P<title>.*?)</title>", re.IGNORECASE | re.DOTALL)
_OG_TITLE_RE = re.compile(
    r"""<meta\b[^>]*property=["']og:title["'][^>]*content=["'](?P<t>[^"']*)["']|<meta\b[^>]*content=["'](?P<t2>[^"']*)["'][^>]*property=["']og:title["']""",
    re.IGNORECASE | re.DOTALL,
)
_AUTHOR_META_RE = re.compile(
    r"""<meta\b[^>]*name=["']author["'][^>]*content=["'](?P<a>[^"']*)["']|id=["']js_name["'][^>]*>\s*(?P<a2>[^<]{1,80})\s*<""",
    re.IGNORECASE | re.DOTALL,
)
_DIV_TOKEN_RE = re.compile(r"<div\b[^>]*>|</div>", re.IGNORECASE)


def extract_balanced_div_by_id(raw_html: str, element_id: str) -> str:
    """Extract inner HTML of a div with matching ``id``, balancing nested divs."""
    start_m = re.search(
        rf"""<div\b[^>]*\bid=["']{re.escape(element_id)}["'][^>]*>""",
        raw_html,
        re.IGNORECASE,
    )
    if not start_m:
        return ""
    pos = start_m.end()
    depth = 1
    for tok in _DIV_TOKEN_RE.finditer(raw_html, pos):
        if tok.group(0).lower().startswith("</div"):
            depth -= 1
            if depth == 0:
                return raw_html[pos : tok.start()]
        else:
            depth += 1
    return raw_html[pos:]


def extract_main_article_html(raw_html: str) -> str:
    """Prefer ``#js_content``, then ``<article>``, then ``<main>``, else full HTML."""
    js_content = extract_balanced_div_by_id(raw_html, "js_content")
    if js_content and len(js_content.strip()) >= 20:
        return js_content
    for tag in ("article", "main"):
        m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", raw_html, re.IGNORECASE | re.DOTALL)
        if m and len(m.group(1).strip()) >= 20:
            return m.group(1)
    return raw_html


def smart_excerpt(text: str, max_chars: int = MAX_EXCERPT_CHARS) -> tuple[str, bool]:
    """Preserve opening thesis plus closing conclusion/limits when article exceeds cap."""
    clean = (text or "").strip()
    if len(clean) <= max_chars:
        return clean, False
    head_len = min(_HEAD_EXCERPT_CHARS, int(max_chars * 0.72))
    tail_len = max(0, max_chars - head_len - 32)
    marker = "\n…[中段已折叠，保留首尾论点与结论]…\n"
    if tail_len < 200:
        return clean[:max_chars], True
    return clean[:head_len].rstrip() + marker + clean[-tail_len:].lstrip(), True


def clean_html_article(raw_html: str) -> tuple[str, str, str]:
    """Return ``(title, author, body_text)`` with paragraph breaks preserved."""
    og_t_m = _OG_TITLE_RE.search(raw_html)
    title = ""
    if og_t_m:
        title = html.unescape(re.sub(r"\s+", " ", (og_t_m.group("t") or og_t_m.group("t2") or ""))).strip()
    if not title:
        title_m = _TITLE_RE.search(raw_html)
        title = html.unescape(re.sub(r"\s+", " ", title_m.group("title"))).strip() if title_m else ""

    author_m = _AUTHOR_META_RE.search(raw_html)
    author = ""
    if author_m:
        author = html.unescape(re.sub(r"\s+", " ", (author_m.group("a") or author_m.group("a2") or ""))).strip()

    main_html = extract_main_article_html(raw_html)
    no_scripts = _SCRIPT_STYLE_RE.sub(" ", main_html)
    with_breaks = _BLOCK_BREAK_RE.sub("\n", no_scripts)
    plain = html.unescape(_TAG_RE.sub(" ", with_breaks))
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in plain.splitlines()]
    body = "\n".join(ln for ln in lines if ln)
    return title[:300], author[:120], body


def is_article_link_card_event(
    text: str,
    msg_type: str = "",
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Return True if an inbound event represents a shared article/link card."""
    mt = str(msg_type or "").strip().lower()
    if mt == "link_card":
        return True
    meta = metadata if isinstance(metadata, dict) else {}
    if isinstance(meta.get("link_card"), dict) and meta["link_card"]:
        return True
    raw = str(text or "").strip()
    return raw.startswith("[Link]") or raw.startswith("[链接]")


def should_defer_autonomous_link_card(
    *,
    is_autonomous: bool,
    explicit_mention: bool,
    has_full_article: bool,
) -> bool:
    """Read-Before-Reply gate: suppress unprompted card-only guesses without reading."""
    return bool(is_autonomous) and not bool(explicit_mention) and not bool(has_full_article)


def build_deep_reading_context(
    article_result: dict[str, Any] | None,
    *,
    card_title: str = "",
    card_digest: str = "",
    card_account: str = "",
) -> str:
    """Format grounded reading instructions to inject BEFORE calling an LLM."""
    res = article_result if isinstance(article_result, dict) else {}
    excerpt = str(res.get("excerpt") or "").strip()
    final_url = str(res.get("final_url") or res.get("url") or "").strip()
    title = str(res.get("title") or card_title or "").strip()
    author = str(res.get("author") or card_account or "").strip()

    if res.get("ok") and len(excerpt) >= MIN_DEEP_READ_CHARS:
        trunc_note = "（已折叠中段，保留首尾）" if res.get("truncated") else "（全文）"
        header = (
            f"[已深入阅读推文正文 · 共 {res.get('full_char_count', len(excerpt))} 字 {trunc_note}"
            + (f" · 来源：{final_url}" if final_url else "")
            + "]"
        )
        meta_line = f"标题：{title}" + (f" ｜ 作者/公众号：{author}" if author else "")
        rules = (
            "阅读要求：必须基于以下已读正文深入思考，提炼核心论点、技术机制、"
            "实测证据与局限性后再独立判断；严禁只复读卡片摘要，严禁编造原文未提及的细节。"
        )
        return "\n".join([header, meta_line, rules, "---", excerpt])

    if res.get("blocked_by_verification"):
        return (
            "[推文正文读取受阻：命中验证门禁]\n"
            f"标题：{title or '（未知）'}" + (f" ｜ 公众号：{author}" if author else "") + "\n"
            "已触发平台验证门禁，严禁绕过验证或猜测正文；请诚实说明并请对方提供正文文本或截图。"
        )

    return (
        "[推文正文尚未读取]\n"
        f"卡片标题：{title or '（未知）'}"
        + (f" ｜ 卡片摘要：{card_digest}" if card_digest else "")
        + (f" ｜ 公众号：{author}" if author else "")
        + "\n当前未拿到完整正文；严禁仅凭卡片摘要脑补正文细节或风险结论，请诚实说明并请对方提供链接、正文或截图。"
    )
