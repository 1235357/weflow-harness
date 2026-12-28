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
    max_turns: int | None = 3,
    min_spacing_s: float = 60.0,
) -> tuple[bool, str]:
    """Enforce max turns per sparring session and minimum spacing between follow-up replies.

    `max_turns <= 0` (or `None`) allows unlimited follow-up turns;
    `min_spacing_s <= 0.0` disables follow-up spacing cooldown.
    """
    used = max(0, int(turns_used))
    if max_turns is not None and int(max_turns) > 0:
        cap = int(max_turns)
        if used >= cap:
            return False, f"sparring_turn_cap_reached:{used}/{cap}"
    if float(min_spacing_s) > 0.0 and last_turn_ts is not None:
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


def epoch_to_iso_utc(ts: Any) -> str | None:
    """Convert a Unix epoch timestamp (int/float) into an ISO-8601 UTC string, or None."""
    if ts is None or isinstance(ts, bool):
        return None
    try:
        val = float(ts)
    except (TypeError, ValueError):
        return None
    if val <= 0.0:
        return None
    try:
        return datetime.fromtimestamp(val, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, OSError, ValueError):
        return None


def compute_mention_mode_stats(
    sessions: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Compute honest A/B reply stats split by `leading_prefix` vs `native_picker`."""
    buckets: dict[str, dict[str, Any]] = {
        "leading_prefix": {"sent": 0, "replied": 0, "latencies": []},
        "native_picker": {"sent": 0, "replied": 0, "latencies": []},
    }
    for row in sessions:
        if not isinstance(row, Mapping):
            continue
        if str(row.get("status") or "").strip().lower() != "sent":
            continue
        raw_mode = str(row.get("mention_mode") or "leading_prefix").strip()
        mode = raw_mode if raw_mode in buckets else "leading_prefix"
        bucket = buckets[mode]
        bucket["sent"] += 1
        if bool(row.get("peer_replied")):
            bucket["replied"] += 1
            lat = row.get("peer_reply_latency_s")
            if lat is not None:
                try:
                    f_lat = float(lat)
                    if f_lat >= 0.0:
                        bucket["latencies"].append(f_lat)
                except (TypeError, ValueError):
                    pass

    out: dict[str, dict[str, Any]] = {}
    for mode, data in buckets.items():
        sent = int(data["sent"])
        replied = int(data["replied"])
        lats = data["latencies"]
        out[mode] = {
            "sent": sent,
            "replied": replied,
            "reply_rate": round(replied / sent, 4) if sent > 0 else None,
            "avg_reply_latency_s": round(sum(lats) / len(lats), 2) if lats else None,
        }
    return out


def compute_rsi_gate_metrics_7d(
    sessions: Sequence[Mapping[str, Any]],
    *,
    now_ts: float | None = None,
    window_days: int = 7,
    min_reply_samples: int = 3,
    intel_errors_12h: int | None = None,
    reply_inflight: int | None = None,
    work_admission: str | None = None,
    grounded_honesty_rate_7d: float | None = None,
    ungrounded_claims_7d: int | None = None,
) -> dict[str, Any]:
    """Compute strictly honest 7-day empirical RSI gate metrics (null when sample insufficient)."""
    days = max(1, int(window_days))
    min_samples = max(1, int(min_reply_samples))
    now_val = float(time.time() if now_ts is None else now_ts)
    cutoff = now_val - days * 86400.0

    sample_count = 0
    replied_count = 0
    compliant_count = 0
    native_sent = 0
    native_replied = 0
    leading_sent = 0
    leading_replied = 0

    for row in sessions:
        if not isinstance(row, Mapping):
            continue
        if str(row.get("status") or "").strip().lower() != "sent":
            continue
        ts_val = row.get("sent_at") or row.get("scheduled_for") or row.get("created_at")
        if ts_val is None:
            continue
        try:
            f_ts = float(ts_val)
        except (TypeError, ValueError):
            continue
        if f_ts < cutoff or f_ts > now_val + 60.0:
            continue
        sample_count += 1
        replied = bool(row.get("peer_replied"))
        if replied:
            replied_count += 1
        if int(row.get("mention_index", -1)) == 0:
            compliant_count += 1
        mode = str(row.get("mention_mode") or "leading_prefix").strip()
        if mode == "native_picker":
            native_sent += 1
            if replied:
                native_replied += 1
        else:
            leading_sent += 1
            if replied:
                leading_replied += 1

    reply_rate_7d = (
        round(replied_count / sample_count, 4) if sample_count >= min_samples else None
    )
    compliance_pct = (
        round(100.0 * compliant_count / sample_count, 1) if sample_count > 0 else None
    )

    zero_noise_pass: bool | None
    if intel_errors_12h is None or reply_inflight is None or work_admission is None:
        zero_noise_pass = None
    else:
        zero_noise_pass = bool(
            int(intel_errors_12h) == 0
            and int(reply_inflight) == 0
            and str(work_admission).strip().lower() == "open"
        )

    honesty_rate = None
    if grounded_honesty_rate_7d is not None:
        try:
            honesty_rate = round(max(0.0, min(1.0, float(grounded_honesty_rate_7d))), 4)
        except (TypeError, ValueError):
            honesty_rate = None
    ungrounded = None
    if ungrounded_claims_7d is not None:
        try:
            ungrounded = max(0, int(ungrounded_claims_7d))
        except (TypeError, ValueError):
            ungrounded = None

    return {
        "window_days": days,
        "status": "ready" if sample_count >= min_samples else "insufficient_data",
        "reply_rate_7d": reply_rate_7d,
        "sample_count_7d": sample_count,
        "replied_count_7d": replied_count,
        "native_picker_sent_7d": native_sent,
        "native_picker_replied_7d": native_replied,
        "leading_prefix_sent_7d": leading_sent,
        "leading_prefix_replied_7d": leading_replied,
        "grounded_honesty_rate_7d": honesty_rate,
        "ungrounded_claims_7d": ungrounded,
        "intel_errors_12h": None if intel_errors_12h is None else max(0, int(intel_errors_12h)),
        "reply_inflight": None if reply_inflight is None else max(0, int(reply_inflight)),
        "work_admission": None if work_admission is None else str(work_admission),
        "zero_noise_pass": zero_noise_pass,
        "leading_mention_compliance_pct": compliance_pct,
    }


__all__ = [
    "compute_mention_mode_stats",
    "compute_next_slot_cst",
    "compute_rsi_gate_metrics_7d",
    "compute_sparring_metrics",
    "epoch_to_iso_utc",
    "evaluate_sparring_followup_turn",
    "extract_peer_sparring_signal",
    "format_leading_peer_mention",
    "select_next_sparring_topic",
    "should_skip_sparring_for_recent_activity",
]
