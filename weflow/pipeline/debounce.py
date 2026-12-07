"""Adaptive DM fragment debouncing, in-flight preemption & Group Reply-DAG compiler."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from ..models import Trigger

_TERMINAL_CHARS = ("?", "？", "。", "!", "！", ".", ";", "；")


@dataclass
class _Bucket:
    events: list[Trigger] = field(default_factory=list)
    timer: threading.Timer | None = None
    first_ts: float = field(default_factory=time.monotonic)
    epoch: int = 0


class AdaptiveBurstDebouncer:
    """Coalesces multi-bubble WeChat/IM bursts with adaptive wait + preemption epoch."""

    def __init__(
        self,
        on_batch: Callable[[str, list[Trigger], int], None],
        *,
        short_window_s: float = 0.4,
        fragment_window_s: float = 2.0,
        max_wait_s: float = 6.0,
        max_fragments: int = 6,
    ):
        self.on_batch = on_batch
        self.short_window_s = max(0.0, short_window_s)
        self.fragment_window_s = max(self.short_window_s, fragment_window_s)
        self.max_wait_s = max(self.fragment_window_s, max_wait_s)
        self.max_fragments = max(1, max_fragments)
        self._lock = threading.Lock()
        self._buckets: dict[str, _Bucket] = {}
        self._epochs: dict[str, int] = {}

    def current_epoch(self, key: str) -> int:
        with self._lock:
            return self._epochs.get(key, 0)

    def _window_for(self, text: str) -> float:
        s = (text or "").strip()
        if s.endswith(_TERMINAL_CHARS) or len(s) >= 40:
            return self.short_window_s
        return self.fragment_window_s

    def submit(self, key: str, trigger: Trigger) -> int:
        """Buffer a trigger and bump preemption epoch so stale in-flight LLM turns can abort."""
        flush_now: tuple[list[Trigger], int] | None = None
        with self._lock:
            epoch = self._epochs.get(key, 0) + 1
            self._epochs[key] = epoch
            b = self._buckets.get(key)
            if b is None:
                b = _Bucket(epoch=epoch)
                self._buckets[key] = b
            b.epoch = epoch
            if b.timer is not None:
                b.timer.cancel()
                b.timer = None
            b.events.append(trigger)
            elapsed = time.monotonic() - b.first_ts
            if len(b.events) >= self.max_fragments or elapsed >= self.max_wait_s:
                flush_now = (list(b.events), epoch)
                del self._buckets[key]
            else:
                delay = min(self._window_for(trigger.body_text), max(0.02, self.max_wait_s - elapsed))
                t = threading.Timer(delay, self._fire, args=(key,))
                t.daemon = True
                b.timer = t
                t.start()
        if flush_now is not None:
            self.on_batch(key, flush_now[0], flush_now[1])
        return epoch

    def _fire(self, key: str) -> None:
        item: tuple[list[Trigger], int] | None = None
        with self._lock:
            b = self._buckets.pop(key, None)
            if b is not None:
                item = (list(b.events), b.epoch)
        if item is not None:
            self.on_batch(key, item[0], item[1])

    def flush_all(self) -> int:
        pending: list[tuple[str, list[Trigger], int]] = []
        with self._lock:
            for k, b in list(self._buckets.items()):
                if b.timer is not None:
                    b.timer.cancel()
                pending.append((k, list(b.events), b.epoch))
            self._buckets.clear()
        for k, evs, ep in pending:
            self.on_batch(k, evs, ep)
        return len(pending)


class ReplyDAGCompiler:
    """Reconstructs causal reply chains + temporal locality background for unthreaded group messages."""

    def __init__(self, ambient_window: int = 4):
        self.ambient_window = max(0, ambient_window)
        self._by_id: dict[str, Trigger] = {}
        self._scope_history: dict[str, list[Trigger]] = {}

    def record(self, trigger: Trigger) -> None:
        self._by_id[trigger.trigger_id] = trigger
        hist = self._scope_history.setdefault(trigger.scope_id, [])
        hist.append(trigger)
        if len(hist) > 200:
            del hist[:-200]

    def compile_context(self, trigger: Trigger) -> dict:
        """Return causal ancestor chain (via parent_trigger_id) + ambient read-only neighbors."""
        chain: list[Trigger] = []
        cur_id = trigger.parent_trigger_id
        seen: set[str] = {trigger.trigger_id}
        while cur_id and cur_id not in seen and cur_id in self._by_id:
            parent = self._by_id[cur_id]
            chain.append(parent)
            seen.add(cur_id)
            cur_id = parent.parent_trigger_id
        chain.reverse()

        ambient: list[Trigger] = []
        if not chain and self.ambient_window > 0:
            hist = self._scope_history.get(trigger.scope_id, [])
            prior = [t for t in hist if t.trigger_id != trigger.trigger_id]
            ambient = prior[-self.ambient_window :]

        return {
            "target": trigger,
            "causal_chain": chain,
            "ambient_background": ambient,
        }
