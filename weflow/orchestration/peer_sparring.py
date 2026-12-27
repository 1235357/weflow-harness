"""Pure-Python peer-sparring helpers: leading @mention formatting, topic rotation,
follow-up spacing/turn caps, signal distillation, and benchmark metrics.

Pure Python 3.10+ standard library only. Contains no desktop automation, network I/O,
or private host/room identifiers.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
import time
from typing import Any, Mapping, Sequence


def format_leading_peer_mention(text: str, peer: str = "peer") -> str:
    """Strip any mid-paragraph/duplicate @peer tokens and place @{peer}\\u2005 strictly at index 0."""
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    clean_peer = str(peer or "").strip().lstrip("@")
    if not raw.strip():
        return ""
    if not clean_peer:
        return raw.strip()

    escaped = re.escape(clean_peer)
    mention_re = re.compile(
        rf"@{escaped}(?:[\u2005 \t]*[:：,，]?[\u2005 \t]*|(?=[\n\r]|$))"
    )
    cleaned_paragraphs: list[str] = []
    for para in raw.split("\n\n"):
        cleaned_lines: list[str] = []
        for line in para.split("\n"):
            stripped_line = mention_re.sub(" ", line)
            stripped_line = re.sub(r"[ \t\u2005]{2,}", " ", stripped_line).strip()
            stripped_line = re.sub(r"^[,，:：、;；]+\s*", "", stripped_line)
            if stripped_line:
                cleaned_lines.append(stripped_line)
        joined = "\n".join(cleaned_lines).strip()
        if joined:
            cleaned_paragraphs.append(joined)

    body = "\n\n".join(cleaned_paragraphs).strip()
    if not body:
        return ""
    return f"@{clean_peer}\u2005{body}"


def select_next_sparring_topic(
    topics: Sequence[Mapping[str, Any]],
    recent_topic_ids: Sequence[str],
    *,
    no_repeat_window: int = 4,
) -> dict[str, Any]:
    """Rotate round-robin across topics without repeating the last `no_repeat_window` topic IDs."""
    items = [dict(t) for t in topics if isinstance(t, Mapping) and str(t.get("topic_id") or "").strip()]
    if not items:
        raise ValueError("topics must be non-empty")
    recent = [str(tid).strip() for tid in recent_topic_ids if str(tid).strip()]
    if not recent:
        return items[0]

    window = max(0, min(int(no_repeat_window), max(0, len(items) - 1)))
    blocked = set(recent[-window:]) if window > 0 else set()
    id_to_idx = {str(item["topic_id"]): idx for idx, item in enumerate(items)}
    last_idx = id_to_idx.get(recent[-1], -1)
    n = len(items)
    for offset in range(1, n + 1):
        cand = items[(last_idx + offset) % n]
        if str(cand["topic_id"]) not in blocked:
            return cand
    return items[(last_idx + 1) % n]


def compute_next_slot_cst(slots_cst: Sequence[str], *, now_ts: float | None = None) -> str:
    """Return the next upcoming HH:MM CST slot string relative to `now_ts`."""
    parsed: list[tuple[int, int, str]] = []
    for raw in slots_cst:
        s = str(raw or "").strip()
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", s)
        if not m:
            continue
        hh, mm = int(m.group(1)), int(m.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            parsed.append((hh, mm, f"{hh:02d}:{mm:02d}"))
    if not parsed:
        return ""
    parsed.sort()
    tz_cst = timezone(timedelta(hours=8))
    now_dt = datetime.fromtimestamp(time.time() if now_ts is None else float(now_ts), tz=tz_cst)
    now_mins = now_dt.hour * 60 + now_dt.minute
    for hh, mm, label in parsed:
        if hh * 60 + mm > now_mins:
            return label
    return parsed[0][2]


def should_skip_sparring_for_recent_activity(
    last_activity_ts: float | None,
    *,
    now_ts: float,
    active_window_s: float = 1200.0,
    force_ignore_recent: bool = False,
) -> tuple[bool, str]:
    """Return `(should_skip, reason)` when room activity occurred within `active_window_s`."""
    if force_ignore_recent or last_activity_ts is None:
        return False, ""
    age_s = float(now_ts) - float(last_activity_ts)
    if 0.0 <= age_s < float(active_window_s):
        return True, f"recent_activity_{int(age_s)}s_ago"
    return False, ""


def evaluate_sparring_followup_turn(
    *,
    turns_used: int,
    last_turn_ts: float | None,
    now_ts: float,
    max_turns: int = 3,
    min_spacing_s: float = 60.0,
) -> tuple[bool, str]:
    """Enforce max turns per sparring session and minimum spacing between follow-up replies."""
    used = max(0, int(turns_used))
    cap = max(1, int(max_turns))
    if used >= cap:
        return False, f"sparring_turn_cap_reached:{used}/{cap}"
    if last_turn_ts is not None:
        elapsed = float(now_ts) - float(last_turn_ts)
        if elapsed < float(min_spacing_s):
            remaining = max(1, int(round(float(min_spacing_s) - elapsed)))
            return False, f"sparring_followup_spacing:{remaining}s_remaining"
    return True, "allowed"


def extract_peer_sparring_signal(topic_title: str, peer_reply_text: str) -> str:
    """Distill a compact, single-line sanitized RSI takeaway from a peer agent reply."""
    clean_topic = re.sub(r"\s+", " ", str(topic_title or "").strip())[:60]
    body = re.sub(r"\s+", " ", str(peer_reply_text or "").strip())
    if not body:
        return ""
    parts = [p.strip() for p in re.split(r"(?<=[。！？.!?])\s*", body) if p.strip()]
    snippet = ""
    for part in parts:
        if not snippet:
            snippet = part
        elif len(snippet) + len(part) <= 150:
            snippet = f"{snippet} {part}"
        else:
            break
    if not snippet:
        snippet = body
    if len(snippet) > 160:
        snippet = snippet[:157].rstrip() + "..."
    return f"[{clean_topic}] {snippet}" if clean_topic else snippet


def compute_sparring_metrics(
    sessions: Sequence[Mapping[str, Any]],
    *,
    today_prefix: str = "",
) -> dict[str, Any]:
    """Compute aggregate peer-sparring KPIs over session rows."""
    today_sent = 0
    today_skipped = 0
    today_replied = 0
    total_sent = 0
    total_replied = 0
    compliant_sent = 0
    latencies: list[float] = []
    extracted_signals_count = 0

    tz_cst = timezone(timedelta(hours=8))
    for row in sessions:
        if not isinstance(row, Mapping):
            continue
        status = str(row.get("status") or "").strip().lower()
        replied = bool(row.get("peer_replied"))
        signal = str(row.get("extracted_signal") or "").strip()
        if signal:
            extracted_signals_count += 1

        ts_val = row.get("sent_at") or row.get("scheduled_for") or row.get("created_at")
        is_today = False
        if today_prefix and ts_val is not None:
            try:
                day_str = datetime.fromtimestamp(float(ts_val), tz=tz_cst).strftime("%Y-%m-%d")
                is_today = day_str == today_prefix
            except (TypeError, ValueError, OSError):
                is_today = False

        if status == "sent":
            total_sent += 1
            if int(row.get("mention_index", -1)) == 0:
                compliant_sent += 1
            if is_today:
                today_sent += 1
            if replied:
                total_replied += 1
                if is_today:
                    today_replied += 1
                lat = row.get("peer_reply_latency_s")
                if lat is not None:
                    try:
                        f_lat = float(lat)
                        if f_lat >= 0.0:
                            latencies.append(f_lat)
                    except (TypeError, ValueError):
                        pass
        elif status.startswith("skipped"):
            if is_today:
                today_skipped += 1

    reply_rate = round(total_replied / total_sent, 4) if total_sent > 0 else 0.0
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None
    compliance_pct = round(100.0 * compliant_sent / total_sent, 1) if total_sent > 0 else 100.0
    return {
        "today_sent": today_sent,
        "today_skipped": today_skipped,
        "today_replied": today_replied,
        "total_sent": total_sent,
        "total_replied": total_replied,
        "reply_rate": reply_rate,
        "avg_reply_latency_s": avg_latency,
        "leading_mention_compliance_pct": compliance_pct,
        "extracted_signals_count": extracted_signals_count,
    }


__all__ = [
    "compute_next_slot_cst",
    "compute_sparring_metrics",
    "evaluate_sparring_followup_turn",
    "extract_peer_sparring_signal",
    "format_leading_peer_mention",
    "select_next_sparring_topic",
    "should_skip_sparring_for_recent_activity",
]
