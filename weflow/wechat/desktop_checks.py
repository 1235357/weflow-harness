"""Read-only checks for recorded Linux editor observations. No GUI or network I/O."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Mapping

from .ingress import Message
from .reply_policy import Editor, QuotePlan


def _xid(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0[xX][a-fA-F0-9]{1,8}", value):
        raise ValueError("Invalid X11 window ID")
    return int(value, 16)


def modal_guard(main: str, windows: str, properties: Mapping[int, str]) -> str:
    """Classify a wmctrl -l -G snapshot and associated xprop text.

    'clear' only means this particular guard found no matching modal.
    Unknown data must pause the operation. Never dismiss a popup here.
    """
    root = _xid(main)
    saw_root = False
    unknown = False
    for line in windows.splitlines():
        if not line.strip():
            continue
        fields = line.split(None, 6)
        if len(fields) < 7:
            unknown = True
            continue
        try:
            key = _xid(fields[0])
            width, height = map(int, fields[4:6])
        except ValueError:
            unknown = True
            continue
        if key == root:
            saw_root = True
            continue
        if fields[6].split(None, 1)[-1].lower() != "wechat":
            continue
        if not (260 <= width <= 460 and 160 <= height <= 320):
            continue
        info = properties.get(key, "")
        parent = re.search(r"(?m)^WM_TRANSIENT_FOR[^\n]*?\b(0[xX][0-9a-fA-F]{1,8})\b", info)
        if not parent:
            unknown = True
        elif _xid(parent[1]) == root:
            if "_NET_WM_STATE_MODAL" in info:
                return "blocked"
            unknown = True
    return "clear" if saw_root and not unknown else "unknown"


@dataclass(frozen=True)
class Bubble:
    message: Message
    top: int
    bottom: int


def quote_preflight(plan: QuotePlan, editor: Editor, bubbles: Iterable[Bubble], *,
                    visible_top: int, visible_bottom: int, modal: str) -> str:
    """Reacquire the unique bubble after a scroll or newly arrived message."""
    if plan.mode != "quote" or plan.target is None or modal != "clear":
        return "hold"
    if (editor.window_id != plan.editor.window_id or editor.preview_id is not None
            or not editor.usable(plan.target)):
        return "hold"
    matches = [b for b in bubbles if b.message.message_id == plan.target.message_id]
    if len(matches) != 1 or matches[0].message != plan.target:
        return "hold"
    bubble = matches[0]
    bounds = (visible_bottom, visible_top, bubble.top, bubble.bottom)
    if any(type(x) is not int for x in bounds):
        return "hold"
    overlap = min(visible_bottom, bubble.bottom) - max(visible_top, bubble.top)
    return "check_preview" if overlap >= 12 else "hold"


def preview_stable(plan: QuotePlan, selected: Editor, refreshed: Editor) -> bool:
    """Both independent preview observations must agree before composing."""
    return plan.preview_matches(selected) and plan.preview_matches(refreshed)
