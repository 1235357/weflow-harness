"""Read-only Linux accessibility snapshot helpers. No account or desktop access."""
from __future__ import annotations

import re


def main_frame_nodes(nodes: list[dict]) -> list[dict]:
    """Exclude subtrees belonging to standalone popped-out chat frames (frame name != 'Weixin')."""
    out: list[dict] = []
    in_foreign_frame = False
    for n in nodes:
        if n.get("depth") == 0:
            role = n.get("role")
            name = (n.get("name") or "").strip()
            in_foreign_frame = (role == "frame" and bool(name) and name != "Weixin")
        top_frame = (n.get("top_frame") or "").strip()
        if in_foreign_frame or (top_frame and top_frame != "Weixin"):
            continue
        out.append(n)
    return out


def norm(text: str) -> str:
    return re.sub(r"[\s\-_—–]+", "", (text or "").lower())


def chat_name_candidates(chat: str, aliases=()) -> list[str]:
    """Return the stable canonical name plus explicit, exact display aliases."""
    names = []
    for value in (chat, *aliases):
        value = (value or "").strip()
        if value and value not in names:
            names.append(value)
    return names


def chat_title_matches(name: str, chat: str) -> bool:
    value, wanted = norm(name), norm(chat)
    if not value.startswith(wanted):
        return False
    rest = value[len(wanted):]
    return rest == "" or bool(re.fullmatch(r"\(\d+\)|\d+", rest))


def _right_side(node: dict, frame_x: float, min_offset: float = 280) -> bool:
    return node.get("x", 0) >= frame_x + min_offset and node.get("w", 0) > 0


def find_any_header_label(nodes: list[dict], *, frame_x: float,
                          frame_y: float = 166) -> str | None:
    """Return the first non-empty visible right-pane header label, if any."""
    for n in main_frame_nodes(nodes):
        if n.get("role") != "label" or not _right_side(n, frame_x):
            continue
        if n.get("h", 0) <= 0 or n.get("y", 0) <= 0:
            continue
        if not (frame_y + 20 <= n.get("y", 0) <= frame_y + 120):
            continue
        name = (n.get("name") or "").strip()
        if name:
            return name
    return None


def has_search_overlay(nodes: list[dict], *, frame_x: float = 0.0) -> bool:
    """Return True if WeChat's search dropdown overlay appears open in the AT-SPI tree."""
    for n in main_frame_nodes(nodes):
        if n.get("role") != "list item" or n.get("w", 0) < 260 or n.get("h", 0) <= 0:
            continue
        if n.get("x", 0) < frame_x + 20:
            continue
        first = (n.get("name") or "").replace("\r\n", "\n").split("\n", 1)[0].strip()
        if norm(first) in {"groupchats", "群聊", "tophits", "最常使用", "contacts", "联系人",
                           "chathistory", "聊天记录", "internetsearchresults", "搜一搜"}:
            return True
    return False


def find_chat_title(nodes: list[dict], chat: str, *, frame_x: float,
                    frame_y: float = 166, aliases=()) -> str | None:
    candidates = chat_name_candidates(chat, aliases)
    for n in main_frame_nodes(nodes):
        if n.get("role") != "label" or not _right_side(n, frame_x):
            continue
        if n.get("h", 0) <= 0 or n.get("y", 0) <= 0:
            continue
        # The header is the first exact label within 120 px of the window top.
        if not (frame_y + 20 <= n.get("y", 0) <= frame_y + 120):
            continue
        if any(chat_title_matches(n.get("name", ""), wanted) for wanted in candidates):
            return n["name"]
    return None


def _node_is_visible(node: dict) -> bool:
    return (
        node.get("w", 0) > 0
        and node.get("h", 0) > 0
        and node.get("visible") is not False
        and node.get("showing") is not False
    )


def _quote_norm(text: str) -> str:
    return re.sub(r"[\s\u200b\u200c\u200d\ufeff\-_—–]+", "", (text or "").lower())


_QUOTE_DELETE_BUTTON_NAMES = frozenset({
    "delete quote",
    "remove quote",
    "cancel quote",
    "删除引用",
    "取消引用",
    "关闭引用",
})


def _preview_snippet_matches(preview_text: str, expected_snippet: str) -> bool:
    exp = _quote_norm(expected_snippet)
    if not exp:
        return True
    cleaned = re.sub(r"(?:\.\.\.|…)+\s*$", "", (preview_text or "").strip())
    raw_prev = _quote_norm(cleaned)
    if not raw_prev:
        return True
    candidates = [raw_prev]
    for sep in (":", "："):
        if sep in cleaned:
            tail = _quote_norm(cleaned.split(sep, 1)[1])
            if tail:
                candidates.append(tail)
    for cand in candidates:
        if cand == exp:
            return True
        if len(cand) >= 4 and (cand in exp or exp in cand):
            return True
        probe_len = min(len(exp), 12)
        if probe_len >= 4 and exp[:probe_len] in cand:
            return True
    return False


def detect_quote_preview(
    nodes: list[dict],
    *,
    frame_x: float = 0,
    frame_y: float = 0,
    input_y: float | None = None,
    input_h: float | None = None,
    send_y: float | None = None,
    expected_snippet: str = "",
) -> dict | None:
    """Verify a visible quote preview bar appeared near/inside the composer area."""
    scoped = main_frame_nodes(nodes)
    candidates: list[tuple[int, dict]] = []
    for idx, n in enumerate(scoped):
        if n.get("role") != "push button":
            continue
        if not _node_is_visible(n) or not _right_side(n, frame_x, 280):
            continue
        label = (n.get("name") or "").strip().lower()
        if label not in _QUOTE_DELETE_BUTTON_NAMES:
            continue
        y = n.get("y", 0)
        if y < frame_y + 90:
            continue
        if input_y is not None:
            composer_bottom = input_y + (input_h if (input_h or 0) > 0 else 0)
            lower_y = max(frame_y + 90, input_y - 320)
            upper_y = max(input_y + 200, composer_bottom + 160)
            if send_y is not None:
                upper_y = max(upper_y, send_y + 40)
            if not (lower_y <= y <= upper_y):
                continue
        elif y < frame_y + 120:
            continue
        candidates.append((idx, n))

    if not candidates:
        return None
    idx, btn = max(candidates, key=lambda pair: pair[1].get("y", 0))

    # Extract preview text from the button's own subtree labels first, then adjacent labels.
    preview_parts: list[str] = []
    btn_depth = btn.get("depth")
    if isinstance(btn_depth, int):
        for child in scoped[idx + 1:]:
            c_depth = child.get("depth")
            if isinstance(c_depth, int) and c_depth <= btn_depth:
                break
            if child.get("role") in {"label", "text"}:
                txt = (child.get("name") or "").strip()
                if txt and txt.lower() not in _QUOTE_DELETE_BUTTON_NAMES:
                    preview_parts.append(txt)
    if not preview_parts:
        by = btn.get("y", 0)
        bh = btn.get("h", 0)
        bx = btn.get("x", 0)
        bw = btn.get("w", 0)
        for other in scoped:
            if other is btn or other.get("role") != "label" or not _node_is_visible(other):
                continue
            if not _right_side(other, frame_x, 280):
                continue
            if abs((other.get("y", 0) + other.get("h", 0) / 2) - (by + bh / 2)) > max(30, bh):
                continue
            if other.get("x", 0) > bx + bw + 60:
                continue
            txt = (other.get("name") or "").strip()
            if txt and txt.lower() not in _QUOTE_DELETE_BUTTON_NAMES | {"send", "发送"}:
                preview_parts.append(txt)

    preview_text = " ".join(preview_parts).strip()
    snippet_verified = False
    if (expected_snippet or "").strip() and preview_text:
        if not _preview_snippet_matches(preview_text, expected_snippet):
            return None
        snippet_verified = True
    return {
        **btn,
        "preview_text": preview_text,
        "snippet_verified": snippet_verified,
    }


def snapshot_guard(nodes, room, *, frame_x, frame_y, expected_snippet, input_y,
                   input_h, send_y, aliases=()):
    """Classify a recorded frame. A match still requires a stable target ID and editor."""
    if not norm(room) or not _quote_norm(expected_snippet):
        return "unknown"
    visible = [node for node in nodes if _node_is_visible(node)]
    if has_search_overlay(visible, frame_x=frame_x):
        return "search_overlay"
    head = find_any_header_label(visible, frame_x=frame_x, frame_y=frame_y)
    if head is None:
        return "missing_header"
    names = chat_name_candidates(room, aliases)
    # A bare digit can be part of a different room's name. Do not strip it.
    if not any(norm(head) == norm(name)
               or re.fullmatch(re.escape(norm(name)) + r"\(\d+\)", norm(head)) for name in names):
        return "wrong_room"
    delete_buttons = [n for n in main_frame_nodes(visible)
                      if n.get("role") == "push button" and _right_side(n, frame_x)
                      and (n.get("name") or "").strip().lower() in _QUOTE_DELETE_BUTTON_NAMES]
    if len(delete_buttons) > 1:
        return "ambiguous_preview"
    preview = detect_quote_preview(visible, frame_x=frame_x, frame_y=frame_y,
                                   input_y=input_y, input_h=input_h, send_y=send_y,
                                   expected_snippet=expected_snippet)
    if not preview or not preview["snippet_verified"]:
        return "unverified_preview"
    # A prefix or an empty preview may pass the low-level geometry heuristic.
    # Require the whole requested snippet before proceeding to the ID check.
    if _quote_norm(expected_snippet) not in _quote_norm(preview["preview_text"]):
        return "unverified_preview"
    return "check_target_id"


def find_mention_popup_items(
    nodes: list[dict],
    *,
    frame_x: float = 0.0,
    frame_y: float = 0.0,
    input_x: float | None = None,
    input_y: float | None = None,
) -> list[dict]:
    """Return visible list-item rows inside a floating `@` mention popup."""
    items: list[dict] = []
    in_popup = False
    for n in nodes:
        if n.get("depth") == 0:
            role = n.get("role")
            name = (n.get("name") or "").strip()
            top_frame = (n.get("top_frame") or "").strip()
            in_popup = (
                role != "frame"
                and not name
                and not top_frame
                and n.get("w", 0) > 0
                and n.get("h", 0) > 0
            )
            continue
        if not in_popup:
            continue
        if n.get("role") != "list item" or not _node_is_visible(n):
            continue
        w = n.get("w", 0)
        h = n.get("h", 0)
        x = n.get("x", 0)
        y = n.get("y", 0)
        if w < 60 or h < 16 or h > 80:
            continue
        if frame_x > 0 and x < frame_x + 120:
            continue
        if input_x is not None and x < input_x - 200:
            continue
        if input_y is not None and not (frame_y - 40 <= y <= input_y + 120):
            continue
        first_line = (n.get("name") or "").replace("\r\n", "\n").split("\n", 1)[0].strip()
        if not first_line:
            continue
        items.append(n)
    unique = {(n.get("x"), n.get("y"), n.get("w"), n.get("h")): n for n in items}
    return sorted(unique.values(), key=lambda n: (n.get("y", 0), n.get("x", 0)))


def find_mention_popup_match(
    nodes: list[dict],
    target_name: str,
    *,
    frame_x: float = 0.0,
    frame_y: float = 0.0,
    input_x: float | None = None,
    input_y: float | None = None,
) -> tuple[dict | None, str, list[str]]:
    """Fail-closed exact member match inside a floating `@` mention popup."""
    wanted = (target_name or "").strip().lstrip("@").strip()
    if not wanted:
        return None, "mention_target_empty", []
    items = find_mention_popup_items(
        nodes,
        frame_x=frame_x,
        frame_y=frame_y,
        input_x=input_x,
        input_y=input_y,
    )
    if not items:
        return None, "mention_popup_not_found", []
    candidates: list[str] = []
    exact_hits: list[dict] = []
    casefold_hits: list[dict] = []
    wanted_cf = wanted.casefold()
    for item in items:
        label = (item.get("name") or "").replace("\r\n", "\n").split("\n", 1)[0].strip()
        candidates.append(label)
        if label == wanted:
            exact_hits.append(item)
        elif label.casefold() == wanted_cf:
            casefold_hits.append(item)
    pool = exact_hits if exact_hits else casefold_hits
    if len(pool) == 1:
        return pool[0], "ok", candidates
    if len(pool) > 1:
        return None, "mention_popup_ambiguous", candidates
    return None, "mention_popup_target_mismatch", candidates
