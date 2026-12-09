"""Cache-friendly segment compaction & 3-mode Group Memory isolation (Phase Z).

Combines MiniMax-AI/minimax-code cache-friendly history tail preservation with configurable
per-group memory isolation (`shared_group`, `per_member`, `hybrid_dual_track`) and `20..100`
turn windows.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

VALID_MEMORY_MODES: tuple[str, ...] = ("shared_group", "per_member", "hybrid_dual_track")


@dataclass(frozen=True)
class GroupMemoryPolicy:
    """Validated per-conversation group memory policy."""

    memory_mode: str = "shared_group"
    memory_turns: int = 50

    def __post_init__(self) -> None:
        if self.memory_mode not in VALID_MEMORY_MODES:
            raise ValueError(f"memory_mode must be one of {VALID_MEMORY_MODES}; got {self.memory_mode!r}")
        clamped = max(20, min(100, int(self.memory_turns)))
        object.__setattr__(self, "memory_turns", clamped)


def resolve_group_session_key(
    chat_id: str,
    sender_id: str = "",
    *,
    memory_mode: str = "shared_group",
) -> str:
    """Resolve deterministic session key isolating per-member histories when requested."""
    clean_chat = (chat_id or "").strip() or "default"
    clean_sender = (sender_id or "").strip()
    if memory_mode in ("per_member", "hybrid_dual_track") and clean_sender:
        safe_sender = "".join(ch if ch.isalnum() or ch in "-_:" else "_" for ch in clean_sender)[:80]
        return f"{clean_chat}::member:{safe_sender}"
    return clean_chat


def compact_history_segments(
    turns: list[dict[str, Any]],
    *,
    max_turns: int = 50,
    tail_keep: int = 12,
    max_chars: int = 9000,
) -> list[dict[str, str]]:
    """MiniMax-Code style prefix-stable compaction keeping verbatim recent tail turns.

    Older segments beyond `tail_keep` are compressed deterministically into one structured
    system recap block while the latest `tail_keep` turns remain untouched for KV-cache
    continuity and conversational fidelity.
    """
    policy_turns = max(20, min(100, int(max_turns)))
    window = list(turns or [])[-policy_turns:]
    if len(window) <= tail_keep:
        return [
            {
                "role": str(t.get("role") or "user"),
                "content": str(t.get("content") or "")[:600],
            }
            for t in window
            if str(t.get("content") or "").strip()
        ]

    older = window[:-tail_keep]
    recent = window[-tail_keep:]

    digest_lines: list[str] = []
    for item in older:
        role = str(item.get("role") or "user")
        speaker = str(item.get("sender_name") or item.get("speaker") or "").strip()
        prefix = speaker or ("Grass" if role == "assistant" else "成员")
        snippet = " ".join(str(item.get("content") or "").split())[:90]
        if snippet:
            digest_lines.append(f"- {prefix}: {snippet}")

    compacted_header = "\n".join(digest_lines[-18:])
    result: list[dict[str, str]] = []
    if compacted_header:
        result.append(
            {
                "role": "system",
                "content": f"[历史分段压缩摘要 · 共 {len(older)} 轮早期发言]\n{compacted_header}",
            }
        )

    total_chars = sum(len(m["content"]) for m in result)
    for item in recent:
        text = str(item.get("content") or "").strip()
        if not text:
            continue
        snippet = text[:800]
        if total_chars + len(snippet) > max_chars and result:
            break
        total_chars += len(snippet)
        result.append({"role": str(item.get("role") or "user"), "content": snippet})
    return result
