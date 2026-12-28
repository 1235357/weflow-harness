"""Deterministic daily group-chat digest stats and honest retention-gap formatter."""
from __future__ import annotations

from typing import Any, Sequence

DEFAULT_GAP_DISCLAIMER = (
    "存在采集或留存缺口，数据可能不完整，不能据此断言群里无人发言。"
)


def _norm_sender(name: str) -> str:
    return (name or "").strip().lower()


def build_group_daily_digest_stats(
    messages: Sequence[dict[str, Any]],
    *,
    bot_names: Sequence[str] = ("Assistant",),
    date_label: str = "",
    expected_continuous: bool = False,
) -> dict[str, Any]:
    """Compute exact deterministic counts for a daily group-chat digest."""
    bot_set = {_norm_sender(b) for b in bot_names if (b or "").strip()}
    total = 0
    member_messages = 0
    bot_replies = 0
    participants: set[str] = set()
    timestamps: list[str] = []

    for msg in messages:
        text = str(msg.get("text") or msg.get("body") or msg.get("content") or "").strip()
        if not text:
            continue
        total += 1
        sender = str(msg.get("sender") or msg.get("speaker") or "").strip()
        is_bot = bool(msg.get("is_bot")) or (bool(sender) and _norm_sender(sender) in bot_set)
        if is_bot:
            bot_replies += 1
        else:
            member_messages += 1
            if sender:
                participants.add(sender)
        ts = str(msg.get("timestamp_text") or msg.get("ts_label") or "").strip()
        if ts:
            timestamps.append(ts)

    archive_start = timestamps[0] if timestamps else None
    archive_end = timestamps[-1] if timestamps else None
    has_retention_gap = not bool(expected_continuous)
    return {
        "date_label": str(date_label or "").strip(),
        "total_records": total,
        "member_messages": member_messages,
        "bot_replies": bot_replies,
        "unique_participants": len(participants),
        "participants": sorted(participants),
        "archive_start": archive_start,
        "archive_end": archive_end,
        "has_retention_gap": has_retention_gap,
        "gap_disclaimer": DEFAULT_GAP_DISCLAIMER if has_retention_gap else "",
    }


def format_group_daily_digest_markdown(
    stats: dict[str, Any],
    highlights: Sequence[str] = (),
    *,
    bot_label: str = "Assistant",
) -> str:
    """Render a compact, factual Chinese group-chat digest without inflated claims."""
    label = str(stats.get("date_label") or "当日").strip()
    total = int(stats.get("total_records") or 0)
    members = int(stats.get("member_messages") or 0)
    bots = int(stats.get("bot_replies") or 0)
    uniq = int(stats.get("unique_participants") or 0)
    start = stats.get("archive_start")
    end = stats.get("archive_end")

    header = f"{label} 群聊日报"
    time_span = f"归档时段：{start}–{end}。" if start and end else "归档时段：暂无时间戳记录。"
    summary = (
        f"消息概况：已记录 {total} 条（成员消息 {members} 条、{bot_label} 回复 {bots} 条），"
        f"参与成员 {uniq} 人。{time_span}"
    )
    if stats.get("has_retention_gap"):
        summary += str(stats.get("gap_disclaimer") or DEFAULT_GAP_DISCLAIMER)

    lines = [header, summary]
    clean_bullets = [str(h).strip() for h in highlights if str(h).strip()]
    for b in clean_bullets[:8]:
        lines.append(f"• {b}")
    return "\n".join(lines)
