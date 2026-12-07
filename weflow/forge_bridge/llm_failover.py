"""3-Tier Mutual-Backup Failover LLM Router with Zero-Restart Hot-Switch & Circuit Breaker.

Mirrors the live .18 / .141 production topology:
- Tier 1 (Primary): Campus-tunneled `nvidia/Qwen3.8-Flash-Next-FP4-Local` (262K ctx, xhigh, strict CA)
- Tier 2 (LAN 1M MoE): `.141` RTX A5000 Strata `Qwen4-35B-A3B` (1,048,576 native 1M ctx, 20 GiB pinned-RAM FP16 KV streaming, 135.4 tok/s decode, 2801 tok/s 81K prefill, MTP + Vision, zero EasyConnect dependency)
- Tier 3 (Local .18): Local `Qwen3.8-27B` (:8763, 32K) & `Qwen3-Coder-30B` (:8762, 32K)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import time
from typing import Callable


class RoutingMode(str, Enum):
    FLASH_PRIMARY = "flash_primary"
    LOCAL_PRIMARY = "local_primary"
    LOCAL_ONLY = "local_only"


@dataclass(frozen=True)
class ModelTier:
    alias: str
    base_url: str
    model_id: str
    context_window: int
    provider: str  # campus_gateway | lan_a5000 | local
    ca_bundle: str = ""
    extra_body: dict = field(default_factory=dict)


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 1, cooldown_s: float = 45.0):
        self.failure_threshold = max(1, failure_threshold)
        self.cooldown_s = max(1.0, cooldown_s)
        self._failures: dict[str, int] = {}
        self._open_until: dict[str, float] = {}

    def is_open(self, key: str, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        return t < self._open_until.get(key, 0.0)

    def record_failure(self, key: str, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        cnt = self._failures.get(key, 0) + 1
        self._failures[key] = cnt
        if cnt >= self.failure_threshold:
            self._open_until[key] = t + self.cooldown_s

    def record_success(self, key: str) -> None:
        self._failures[key] = 0
        self._open_until.pop(key, None)


class FailoverRouter:
    """Zero-restart hot-switchable 3-tier mutual-backup router."""

    def __init__(
        self,
        tiers: list[ModelTier],
        *,
        mode: RoutingMode = RoutingMode.FLASH_PRIMARY,
        breaker: CircuitBreaker | None = None,
    ):
        self.tiers = list(tiers)
        self.mode = mode
        self.breaker = breaker or CircuitBreaker()

    def set_mode(self, mode: RoutingMode) -> None:
        self.mode = mode

    def ordered_candidates(self) -> list[ModelTier]:
        if self.mode == RoutingMode.LOCAL_ONLY:
            return [t for t in self.tiers if t.provider != "campus_gateway"]
        if self.mode == RoutingMode.LOCAL_PRIMARY:
            non_campus = [t for t in self.tiers if t.provider != "campus_gateway"]
            campus = [t for t in self.tiers if t.provider == "campus_gateway"]
            return [non_campus[0], *campus, *non_campus[1:]] if (non_campus and campus) else list(self.tiers)
        return list(self.tiers)

    def invoke(
        self,
        prompt_tokens: int,
        caller: Callable[[ModelTier], str],
    ) -> dict:
        attempts: list[dict] = []
        ordered = self.ordered_candidates()
        for idx, tier in enumerate(ordered):
            if prompt_tokens > tier.context_window:
                attempts.append({"alias": tier.alias, "skipped": "context_overflow"})
                continue
            if self.breaker.is_open(tier.alias):
                attempts.append({"alias": tier.alias, "skipped": "circuit_open"})
                continue
            try:
                out = caller(tier)
                self.breaker.record_success(tier.alias)
                return {
                    "ok": True,
                    "reply": out,
                    "resolved_alias": tier.alias,
                    "fallback_used": idx > 0 or bool(attempts),
                    "mode": self.mode.value,
                    "attempts": attempts,
                }
            except Exception as exc:
                self.breaker.record_failure(tier.alias)
                attempts.append({"alias": tier.alias, "error": f"{type(exc).__name__}: {exc}"})
        raise RuntimeError(f"All LLM tiers failed: {attempts}")
