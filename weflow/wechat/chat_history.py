"""Pure-Python recursive parser and stitcher for merged-forward Chat History cards.

Has zero GUI dependencies. Designed for desktop accessibility snapshots where
sender labels may come from OCR and consecutive replies quote earlier senders.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Sequence

CHAT_HISTORY_SCHEMA = "weflow.chat_history.v1"

_CARD_MARKERS = (
    "chat history",
    "chat history for saved groups",
    "聊天记录",
    "群聊的聊天记录",
)

_TRAILING_TS_RE = re.compile(
    r"\s+(?P<ts>(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+)?\d{1,2}:\d{2})\s*$"
)

_MEDIA_MARKERS: tuple[tuple[str, str], ...] = (
    ("animated stickers", "sticker"),
    ("[sticker]", "sticker"),
    ("[动画表情]", "sticker"),
    ("[photo]", "image"),
    ("[image]", "image"),
    ("[picture]", "image"),
    ("[图片]", "image"),
    ("[video]", "video"),
    ("[视频]", "video"),
    ("[file]", "file"),
    ("[文件]", "file"),
    ("[link]", "link"),
    ("[链接]", "link"),
)

_EXACT_MEDIA_LABELS = {
    "image": "image",
    "photo": "image",
    "picture": "image",
    "animated stickers": "sticker",
    "sticker": "sticker",
    "video": "video",
    "file": "file",
}


def is_chat_history_card_text(text: str) -> bool:
    """Return True if ``text`` looks like a merged-forward Chat History card."""
    raw = (text or "").strip()
    if not raw:
        return False
    low = raw.lower()
    if low.startswith("chat history") or raw.startswith("聊天记录"):
        return True
    if "chat history for saved groups" in low or "群聊的聊天记录" in raw:
        return True
    if "的聊天记录" in raw and len(raw) >= 5:
        return True
    return any(marker in low for marker in _CARD_MARKERS) and ("\n" in raw or ":" in raw or "：" in raw)


def _item_key(text: str) -> str:
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()[:16]


def _detect_media_type(body: str) -> str | None:
    stripped = (body or "").strip()
    low = stripped.lower()
    if low in _EXACT_MEDIA_LABELS:
        return _EXACT_MEDIA_LABELS[low]
    for marker, kind in _MEDIA_MARKERS:
        if marker in low:
            return kind
    return None


def _clean_ocr_sender(sender: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\u200b\u200c\u200d\ufeff]+", "", (sender or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned)
    if cleaned.lower() in {"(unknown)", "unknown"}:
        return ""
    return cleaned[:64]


def _normalize_for_match(text: str) -> str:
    return re.sub(r"[\s\u2005\u200b\u200c\u200d\ufeff]+", "", (text or "").lower())


def parse_chat_history_item(raw_text: str, *, sender_hint: str = "") -> dict[str, Any]:
    """Parse one merged-forward Chat History row into structured fields."""
    text = str(raw_text or "").strip()
    timestamp_text = ""
    working = text

    ts_match = _TRAILING_TS_RE.search(working)
    if ts_match:
        timestamp_text = ts_match.group("ts").strip()
        working = working[: ts_match.start()].rstrip()

    quote_sender = ""
    quote_tail = ""
    body = working

    last_colon_match = None
    for m in re.finditer(r"(?<=\s)([^\s:：\n]{1,32}):\s+([^\n]{2,1600})$", working):
        cand_sender = m.group(1).strip()
        if cand_sender.lower() in {"http", "https", "来源", "公众号", "发布日期", "提示", "结论", "说明"}:
            continue
        if cand_sender.startswith(("http", "//")):
            continue
        if working[: m.start()].strip():
            last_colon_match = m
    if last_colon_match is not None:
        quote_sender = last_colon_match.group(1).strip()
        quote_tail = last_colon_match.group(2).strip()
        body = working[: last_colon_match.start()].rstrip()

    media_type = _detect_media_type(body)
    is_nested = is_chat_history_card_text(body)
    truncated = body.rstrip().endswith(("...", "…")) or any(
        tok in body.lower() for tok in ("...more", "…more", "...更多", "…更多")
    )
    return {
        "key": _item_key(text),
        "sender": _clean_ocr_sender(sender_hint),
        "sender_source": "ocr" if _clean_ocr_sender(sender_hint) else "unknown",
        "body": body,
        "quote_sender": quote_sender,
        "quote_tail": quote_tail,
        "timestamp_text": timestamp_text,
        "media_type": media_type,
        "is_nested_history": is_nested,
        "truncated": truncated,
        "raw_text": text,
    }


def stitch_viewport_batches(batches: Sequence[Sequence[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Chronologically merge overlapping viewport item batches and backfill missing senders."""
    stitched: list[dict[str, Any]] = []
    pos_map: dict[str, int] = {}

    for batch in batches:
        for row in batch:
            raw = str(row.get("raw_text") or row.get("text") or "").strip()
            if not raw:
                continue
            key = str(row.get("key") or _item_key(raw))
            sender_hint = _clean_ocr_sender(str(row.get("sender") or row.get("sender_ocr") or ""))
            if key in pos_map:
                existing = stitched[pos_map[key]]
                if not existing.get("sender") and sender_hint:
                    existing["sender"] = sender_hint
                    existing["sender_source"] = "ocr"
                continue
            parsed = parse_chat_history_item(raw, sender_hint=sender_hint)
            parsed["idx"] = len(stitched)
            parsed["key"] = key
            pos_map[key] = len(stitched)
            stitched.append(parsed)
    return stitched


def reconcile_senders_from_quotes(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Repair noisy/missing OCR sender names using unambiguous later quote-back lines."""
    out = [dict(r) for r in records]
    quoted_map: dict[str, set[str]] = {}
    for rec in out:
        qs = _clean_ocr_sender(str(rec.get("quote_sender") or ""))
        qb = _normalize_for_match(str(rec.get("quote_tail") or ""))
        if qs and len(qb) >= 4:
            quoted_map.setdefault(qb, set()).add(qs)

    for rec in out:
        nb = _normalize_for_match(str(rec.get("body") or ""))
        if len(nb) < 4:
            continue
        exact = quoted_map.get(nb)
        if exact and len(exact) == 1:
            winner = next(iter(exact))
            cur_sender = str(rec.get("sender") or "")
            cur_norm = _normalize_for_match(cur_sender)
            win_norm = _normalize_for_match(winner)
            if cur_norm and win_norm and len(cur_norm) > len(win_norm) and cur_norm.endswith(win_norm):
                continue
            if cur_sender != winner:
                rec["sender_ocr_raw"] = cur_sender
                rec["sender"] = winner
                rec["sender_source"] = "quote_reconciled"
            continue
        matches: set[str] = set()
        for qb, senders in quoted_map.items():
            if len(qb) >= 10 and (nb.startswith(qb) or qb.startswith(nb)):
                matches.update(senders)
        if len(matches) == 1:
            winner = next(iter(matches))
            cur_sender = str(rec.get("sender") or "")
            cur_norm = _normalize_for_match(cur_sender)
            win_norm = _normalize_for_match(winner)
            if cur_norm and win_norm and len(cur_norm) > len(win_norm) and cur_norm.endswith(win_norm):
                continue
            if cur_sender != winner:
                rec["sender_ocr_raw"] = cur_sender
                rec["sender"] = winner
                rec["sender_source"] = "quote_reconciled"
    return out


def build_recursive_history_tree(
    title: str,
    items: Sequence[dict[str, Any]],
    *,
    depth: int = 0,
    max_depth: int = 5,
    cycle_detected: bool = False,
    truncated_gap_count: int = 0,
    children_by_key: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble a schema-versioned recursive Chat History tree."""
    children_by_key = children_by_key or {}
    enriched_items: list[dict[str, Any]] = []
    nested_count = 0
    reconciled_count = 0
    media_count = 0
    for rec in items:
        row = dict(rec)
        if row.get("sender_source") == "quote_reconciled":
            reconciled_count += 1
        if row.get("media_type"):
            media_count += 1
        if row.get("is_nested_history"):
            nested_count += 1
            child = children_by_key.get(str(row.get("key") or ""))
            if child is not None:
                row["nested_history"] = child
        enriched_items.append(row)

    return {
        "schema": CHAT_HISTORY_SCHEMA,
        "title": str(title or "").strip(),
        "depth": int(depth),
        "max_depth": int(max_depth),
        "cycle_detected": bool(cycle_detected),
        "truncation_gap_count": int(truncated_gap_count),
        "stats": {
            "total_items": len(enriched_items),
            "senders_known": sum(1 for r in enriched_items if r.get("sender")),
            "senders_quote_reconciled": reconciled_count,
            "nested_cards": nested_count,
            "media_items": media_count,
            "truncated_items": sum(1 for r in enriched_items if r.get("truncated")),
        },
        "items": enriched_items,
    }


def parse_raw_viewport_batches(
    title: str,
    batches: Sequence[Sequence[dict[str, Any]]],
    *,
    max_depth: int = 5,
) -> dict[str, Any]:
    """Convenience entrypoint: stitch -> reconcile -> build recursive tree."""
    stitched = stitch_viewport_batches(batches)
    reconciled = reconcile_senders_from_quotes(stitched)
    return build_recursive_history_tree(title, reconciled, depth=0, max_depth=max_depth)
