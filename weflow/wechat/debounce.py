"""V1.2-M1 — DeepSeek-inspired Deterministic EvalGate & Adaptive Burst Debouncer."""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

_TERMINAL_CHARS = ("?", "？", "。", "!", "！", ".", ";", "；")


@dataclass(frozen=True)
class GateDecision:
    verdict: str  # EXPLICIT_REQUEST | INFERRED_CANDIDATE | REJECTED
    reason: str
    chat: str
    event_id: str


def evaluate_fast_gate(
    *,
    event_id: str,
    chat: str,
    is_echo: bool,
    authorized: bool,
    auth_reason: str,
    triggered: bool,
    observe_untriggered: bool = False,
) -> GateDecision:
    """Deterministic Fast-Path Gate (never reads untrusted body for privilege checks)."""
    if is_echo:
        return GateDecision("REJECTED", "echo_ignored", chat, event_id)
    if not authorized:
        return GateDecision("REJECTED", auth_reason or "unauthorized", chat, event_id)
    if triggered:
        return GateDecision("EXPLICIT_REQUEST", "triggered", chat, event_id)
    if observe_untriggered:
        return GateDecision("INFERRED_CANDIDATE", "observe_only", chat, event_id)
    return GateDecision("REJECTED", "not_triggered", chat, event_id)


def is_dm_debounce_enabled() -> bool:
    return os.environ.get("GRASS_DM_DEBOUNCE_ENABLED", "0").strip().lower() in (
        "1", "true", "yes", "on"
    )


@dataclass
class _BurstBucket:
    key: str
    events: list[dict] = field(default_factory=list)
    timer: threading.Timer | None = None
    first_ts: float = field(default_factory=time.monotonic)


class AdaptiveBurstDebouncer:
    """Thread-safe adaptive fragment coalescer for multi-bubble IM bursts."""

    def __init__(
        self,
        on_flush: Callable[[list[dict]], None],
        *,
        short_window_s: float = 0.5,
        fragment_window_s: float = 2.5,
        max_wait_s: float = 6.0,
        max_fragments: int = 6,
    ):
        self.on_flush = on_flush
        self.short_window_s = max(0.0, float(short_window_s))
        self.fragment_window_s = max(self.short_window_s, float(fragment_window_s))
        self.max_wait_s = max(self.fragment_window_s, float(max_wait_s))
        self.max_fragments = max(1, int(max_fragments))
        self._lock = threading.Lock()
        self._buckets: dict[str, _BurstBucket] = {}

    def _window_for(self, text: str) -> float:
        s = (text or "").strip()
        if not s:
            return self.fragment_window_s
        if s.endswith(_TERMINAL_CHARS) or len(s) >= 40:
            return self.short_window_s
        return self.fragment_window_s

    def submit(self, key: str, event: dict) -> dict:
        flush_now: list[dict] | None = None
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _BurstBucket(key=key)
                self._buckets[key] = bucket
            if bucket.timer is not None:
                bucket.timer.cancel()
                bucket.timer = None
            bucket.events.append(event)
            elapsed = time.monotonic() - bucket.first_ts
            if len(bucket.events) >= self.max_fragments or elapsed >= self.max_wait_s:
                flush_now = list(bucket.events)
                del self._buckets[key]
            else:
                delay = min(self._window_for(event.get("text", "")), max(0.05, self.max_wait_s - elapsed))
                t = threading.Timer(delay, self._timer_fire, args=(key,))
                t.daemon = True
                bucket.timer = t
                t.start()
        if flush_now is not None:
            self.on_flush(flush_now)
            return {"buffered": False, "flushed_count": len(flush_now)}
        return {"buffered": True, "key": key}

    def _timer_fire(self, key: str) -> None:
        events: list[dict] | None = None
        with self._lock:
            bucket = self._buckets.pop(key, None)
            if bucket is not None:
                events = list(bucket.events)
        if events:
            self.on_flush(events)

    def flush_all(self) -> int:
        batches: list[list[dict]] = []
        with self._lock:
            for bucket in list(self._buckets.values()):
                if bucket.timer is not None:
                    bucket.timer.cancel()
                batches.append(list(bucket.events))
            self._buckets.clear()
        for batch in batches:
            self.on_flush(batch)
        return len(batches)

    def pending_count(self) -> int:
        with self._lock:
            return sum(len(b.events) for b in self._buckets.values())


def merge_burst_events(events: list[dict]) -> dict:
    if not events:
        return {}
    if len(events) == 1:
        return dict(events[0])
    last = dict(events[-1])
    texts = [str(e.get("text") or "").strip() for e in events if str(e.get("text") or "").strip()]
    last["text"] = "\n".join(texts)
    last["merged_event_ids"] = [str(e.get("event_id") or "") for e in events if e.get("event_id")]
    return last
