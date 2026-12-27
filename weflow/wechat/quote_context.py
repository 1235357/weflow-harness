"""Quote-envelope parsing, implicit assistant targeting, multiline preview bounds, and desktop key safety.

Pure Python 3.10+ standard library module. Contains no GUI automation or network I/O.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
import re
from typing import Any

FORBIDDEN_DESKTOP_KEYS: frozenset[str] = frozenset({"Escape"})

_FORBIDDEN_KEY_TOKENS: frozenset[str] = frozenset({"escape", "esc", "xk_escape", "vk_escape"})


def split_quote_envelope(text: str) -> tuple[str, str, str]:
    raw = str(text or "").strip()
    if not raw:
        return ("", "", "")
    m_pre_en = re.match(
        r"^\s*(?:\(Quote\s+(?P<s1>[^\r\n]{1,64}?)(?:'s|’s|'|’)?\s+message[^\S\r\n]*[:：]\s*(?P<q1>[^\r\n\)]+?)\)|（Quote\s+(?P<s2>[^\r\n]{1,64}?)(?:'s|’s|'|’)?\s+message[^\S\r\n]*[:：]\s*(?P<q2>[^\r\n）]+?)）)\s*(?P<body>.+)$",
        raw,
        re.DOTALL,
    )
    if m_pre_en:
        sender = (m_pre_en.group("s1") or m_pre_en.group("s2") or "").strip()
        qtext = (m_pre_en.group("q1") or m_pre_en.group("q2") or "").strip()
        return (m_pre_en.group("body").strip(), sender, qtext)
    m_pre_zh = re.match(
        r"^\s*(?:\(引用\s*(?P<s1>[^\r\n]{1,64}?)\s*(?:的消息)?[^\S\r\n]*[:：]\s*(?P<q1>[^\r\n\)]+?)\)|（引用\s*(?P<s2>[^\r\n]{1,64}?)\s*(?:的消息)?[^\S\r\n]*[:：]\s*(?P<q2>[^\r\n）]+?)）)\s*(?P<body>.+)$",
        raw,
        re.DOTALL,
    )
    if m_pre_zh:
        sender = (m_pre_zh.group("s1") or m_pre_zh.group("s2") or "").strip()
        qtext = (m_pre_zh.group("q1") or m_pre_zh.group("q2") or "").strip()
        return (m_pre_zh.group("body").strip(), sender, qtext)
    m_suf_en = re.search(
        r"(?:^|\n)[ \t]*[\(（]?Quote\s+(?P<sender>[^\r\n]{1,64}?)(?:'s|’s|'|’)?\s+message[^\S\r\n]*[:：]\s*(?P<qtext>.*?)[\)）]?\s*$",
        raw,
        re.DOTALL,
    )
    if m_suf_en:
        return (raw[: m_suf_en.start()].strip(), m_suf_en.group("sender").strip(), m_suf_en.group("qtext").strip())
    m_suf_zh = re.search(
        r"(?:^|\n)[ \t]*[\(（]?引用\s*(?P<sender>[^\r\n]{1,64}?)\s*(?:的消息)?[^\S\r\n]*[:：]\s*(?P<qtext>.*?)[\)）]?\s*$",
        raw,
        re.DOTALL,
    )
    if m_suf_zh:
        return (raw[: m_suf_zh.start()].strip(), m_suf_zh.group("sender").strip(), m_suf_zh.group("qtext").strip())
    return (raw, "", "")


_PREFIXED_PAREN_QUOTE_EN_RE = re.compile(
    r"^\s*(?:"
    r"\(Quote\s+(?P<s1>[^\r\n]{1,64}?)(?:'s|’s|'|’)?\s+message[^\S\r\n]*[:：]\s*(?P<q1>[^)]+?)\)"
    r"|（Quote\s+(?P<s2>[^\r\n]{1,64}?)(?:'s|’s|'|’)?\s+message[^\S\r\n]*[:：]\s*(?P<q2>[^）]+?)）"
    r")\s*(?P<body>.+)$",
    re.DOTALL | re.IGNORECASE,
)
_PREFIXED_PAREN_QUOTE_ZH_RE = re.compile(
    r"^\s*(?:"
    r"\(引用\s*(?P<s1>[^\r\n]{1,64}?)\s*(?:的消息)?[^\S\r\n]*[:：]\s*(?P<q1>[^)]+?)\)"
    r"|（引用\s*(?P<s2>[^\r\n]{1,64}?)\s*(?:的消息)?[^\S\r\n]*[:：]\s*(?P<q2>[^）]+?)）"
    r")\s*(?P<body>.+)$",
    re.DOTALL,
)


def parse_prefixed_paren_quote(text: str) -> tuple[str, str, str]:
    """Parse single- or multi-line parenthesized quote prefixes without swallowing trailing body."""
    raw = str(text or "").strip()
    if not raw:
        return ("", "", "")
    for pat in (_PREFIXED_PAREN_QUOTE_EN_RE, _PREFIXED_PAREN_QUOTE_ZH_RE):
        match = pat.match(raw)
        if match is not None:
            sender = (match.group("s1") or match.group("s2") or "").strip()
            qtext = (match.group("q1") or match.group("q2") or "").strip()
            body = (match.group("body") or "").strip()
            if sender and body:
                return (body, sender, qtext)
    return (raw, "", "")


def _normalize_actor_name(name: str) -> str:
    cleaned = str(name or "").strip().lstrip("@\u2005").strip()
    return re.sub(r"\s+", " ", cleaned).casefold()


def is_implicit_quote_to_assistant(text: str, assistant_names: Iterable[str] | str) -> bool:
    """Return True when `text` has a non-empty body quoting one of `assistant_names`."""
    body, quoted_sender, _quoted_text = split_quote_envelope(text)
    if not body or not quoted_sender:
        return False
    if isinstance(assistant_names, str):
        candidates: Iterable[str] = (assistant_names,)
    else:
        candidates = assistant_names or ()
    allowed = {_normalize_actor_name(name) for name in candidates}
    allowed.discard("")
    if not allowed:
        return False
    return _normalize_actor_name(quoted_sender) in allowed


@dataclass(frozen=True)
class QuotePreviewBoundsResult:
    """Result of validating a desktop multiline quote preview box against input shift bounds."""

    ok: bool
    visible_px: int
    input_shift_px: int
    effective_top: int
    reason: str

    def __bool__(self) -> bool:
        return self.ok

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _is_strict_int(value: object) -> bool:
    return type(value) is int


def _extract_preview_rect(
    preview_box: tuple[int, ...] | list[int] | Mapping[str, Any] | None,
) -> tuple[int, int, bool] | None:
    """Extract `(top, bottom, width_valid)` from a 4-tuple, 2-tuple, or mapping rect."""
    if preview_box is None:
        return None
    if isinstance(preview_box, Mapping):
        if "top" in preview_box and "bottom" in preview_box:
            top, bottom = preview_box["top"], preview_box["bottom"]
            if not (_is_strict_int(top) and _is_strict_int(bottom)):
                return None
            width_ok = True
            if "left" in preview_box or "right" in preview_box:
                left, right = preview_box.get("left"), preview_box.get("right")
                if not (_is_strict_int(left) and _is_strict_int(right)) or right <= left:
                    width_ok = False
            return (top, bottom, width_ok)
        if "y" in preview_box and "height" in preview_box:
            y, height = preview_box["y"], preview_box["height"]
            if not (_is_strict_int(y) and _is_strict_int(height)):
                return None
            width_ok = True
            if "width" in preview_box:
                width = preview_box["width"]
                if not _is_strict_int(width) or width <= 0:
                    width_ok = False
            return (y, y + height, width_ok)
        return None
    if isinstance(preview_box, (tuple, list)):
        if len(preview_box) == 4:
            left, top, right, bottom = preview_box
            if not all(_is_strict_int(v) for v in (left, top, right, bottom)):
                return None
            return (top, bottom, right > left)
        if len(preview_box) == 2:
            top, bottom = preview_box
            if not (_is_strict_int(top) and _is_strict_int(bottom)):
                return None
            return (top, bottom, True)
    return None


def check_multiline_quote_preview_bounds(
    base_input_top: int,
    current_input_top: int,
    preview_box: tuple[int, ...] | list[int] | Mapping[str, Any] | None,
    min_visible_px: int = 12,
) -> QuotePreviewBoundsResult:
    """Verify a quote preview stays inside the composer bounds with >= `min_visible_px` visible.

    Multiline quotes can push `current_input_top` up (expanding the composer into the chat viewport)
    or push the text editor top down relative to `base_input_top`. Fail closed on malformed
    coordinates, collapsed boxes, or previews detached above `min(base_input_top, current_input_top)`.
    """
    if not (
        _is_strict_int(base_input_top)
        and _is_strict_int(current_input_top)
        and _is_strict_int(min_visible_px)
    ):
        return QuotePreviewBoundsResult(False, 0, 0, 0, "invalid_coordinates")
    if base_input_top < 0 or current_input_top < 0 or min_visible_px < 1:
        return QuotePreviewBoundsResult(False, 0, 0, 0, "invalid_coordinates")

    effective_top = min(base_input_top, current_input_top)
    shift_px = current_input_top - base_input_top
    parsed = _extract_preview_rect(preview_box)
    if parsed is None:
        return QuotePreviewBoundsResult(False, 0, shift_px, effective_top, "missing_or_invalid_preview_box")
    top, bottom, width_ok = parsed
    if not width_ok or top < 0 or bottom <= top:
        return QuotePreviewBoundsResult(False, 0, shift_px, effective_top, "invalid_preview_geometry")
    if bottom <= effective_top:
        return QuotePreviewBoundsResult(False, 0, shift_px, effective_top, "preview_above_composer_bounds")

    visible_px = bottom - max(top, effective_top)
    if visible_px < min_visible_px:
        return QuotePreviewBoundsResult(False, visible_px, shift_px, effective_top, "preview_clipped_below_minimum")
    return QuotePreviewBoundsResult(True, visible_px, shift_px, effective_top, "ok")


def assert_safe_desktop_keys(keys: Iterable[str] | str) -> tuple[str, ...]:
    """Fail closed if any desktop keystroke or chord includes a forbidden key such as `Escape`."""
    raw_items = (keys,) if isinstance(keys, str) else tuple(keys)
    validated: list[str] = []
    forbidden_lower = {k.strip().casefold() for k in FORBIDDEN_DESKTOP_KEYS} | _FORBIDDEN_KEY_TOKENS
    for key in raw_items:
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Desktop key must be a non-empty string")
        cleaned = key.strip()
        parts = [part.strip().casefold() for part in re.split(r"[+\s]+", cleaned) if part.strip()]
        if not parts:
            raise ValueError("Desktop key must be a non-empty string")
        for part in parts:
            if part in forbidden_lower:
                raise ValueError(
                    f"Forbidden desktop key {cleaned!r}: Escape can trigger unexpected desktop logout/close modals"
                )
        validated.append(cleaned)
    return tuple(validated)


__all__ = [
    "FORBIDDEN_DESKTOP_KEYS",
    "QuotePreviewBoundsResult",
    "assert_safe_desktop_keys",
    "check_multiline_quote_preview_bounds",
    "is_implicit_quote_to_assistant",
    "split_quote_envelope",
]
