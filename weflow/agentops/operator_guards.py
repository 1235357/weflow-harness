"""Deterministic operational guards ported from live deployment audits.

1. Pre-send paste-readback check (`verify_paste_readback`): halts desktop UI
   send before clicking when normalized input-box readback diverges from the
   intended text, preserving any unsent human draft in place.
2. Positive-evidence service readiness (`evaluate_positive_readiness`):
   distinguishes unreachable probes, process health (`healthy != ready`),
   busy workers, stale evidence, and verified idle readiness (`ready=True`).
3. Prune-before-merge scoped memory hygiene (`consolidate_scoped_memories`):
   prunes and deduplicates stale auto-generated summaries while preserving
   human-authored entries and excluding isolated/client rooms from RSI digests.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping


@dataclass(frozen=True)
class PasteReadbackDecision:
    allow_send_click: bool
    preserve_composer: bool
    code: str
    normalized_expected: str
    normalized_observed: str


def normalize_composer_text(text: str) -> str:
    """Normalize CRLF/CR line endings and trailing per-line spaces without hiding edits."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.rstrip(" \t") for ln in cleaned.split("\n")]
    return "\n".join(lines).strip()


def verify_paste_readback(intended_text: str, observed_readback: str | None) -> PasteReadbackDecision:
    """Require normalized composer readback to match intended text before clicking Send."""
    expected = normalize_composer_text(intended_text)
    if not expected:
        return PasteReadbackDecision(
            allow_send_click=False,
            preserve_composer=True,
            code="empty_intended_payload",
            normalized_expected="",
            normalized_observed=normalize_composer_text(observed_readback or ""),
        )
    if observed_readback is None:
        return PasteReadbackDecision(
            allow_send_click=False,
            preserve_composer=True,
            code="readback_unobserved_preserved_for_inspection",
            normalized_expected=expected,
            normalized_observed="",
        )
    observed = normalize_composer_text(observed_readback)
    if observed != expected:
        return PasteReadbackDecision(
            allow_send_click=False,
            preserve_composer=True,
            code="paste_readback_mismatch_preserved_for_inspection",
            normalized_expected=expected,
            normalized_observed=observed,
        )
    return PasteReadbackDecision(
        allow_send_click=True,
        preserve_composer=False,
        code="readback_verified",
        normalized_expected=expected,
        normalized_observed=observed,
    )


@dataclass(frozen=True)
class PositiveReadinessVerdict:
    state: str
    dispatch_ready: bool
    reason: str


def evaluate_positive_readiness(
    probe_payload: Mapping[str, Any] | None,
    *,
    http_status: int | None,
    age_seconds: float = 0.0,
    max_age_seconds: float = 120.0,
) -> PositiveReadinessVerdict:
    """Require explicit positive readiness (`ready=True` and not busy) rather than HTTP 200 or `healthy`."""
    if http_status is None or probe_payload is None:
        return PositiveReadinessVerdict(
            state="probe_unreachable",
            dispatch_ready=False,
            reason="connection_refused_or_no_http_response",
        )
    if http_status != 200:
        return PositiveReadinessVerdict(
            state="http_error",
            dispatch_ready=False,
            reason=f"http_{http_status}",
        )
    if age_seconds > max_age_seconds:
        return PositiveReadinessVerdict(
            state="stale_evidence",
            dispatch_ready=False,
            reason="probe_exceeded_freshness_window",
        )
    ready_val = probe_payload.get("ready")
    busy_val = probe_payload.get("busy")
    status_val = str(probe_payload.get("status", "")).strip().lower()

    if ready_val is True:
        if busy_val is True:
            return PositiveReadinessVerdict(
                state="busy",
                dispatch_ready=False,
                reason="worker_reported_busy",
            )
        return PositiveReadinessVerdict(
            state="online",
            dispatch_ready=True,
            reason="positive_ready_verified",
        )
    if ready_val is False:
        return PositiveReadinessVerdict(
            state="not_ready",
            dispatch_ready=False,
            reason="worker_reported_not_ready",
        )
    if status_val in {"ready", "online"} and busy_val is not True:
        return PositiveReadinessVerdict(
            state="online",
            dispatch_ready=True,
            reason="explicit_ready_status",
        )
    return PositiveReadinessVerdict(
        state="unverified",
        dispatch_ready=False,
        reason="process_healthy_without_ready_signal",
    )


ELIGIBLE_RSI_SCOPES = frozenset({"internal_full", "tech_exchange"})


@dataclass(frozen=True)
class MemoryRecord:
    namespace: str
    key: str
    text: str
    scope: str
    source: str  # "human" | "auto"
    rsi_eligible: bool = True
    isolated: bool = False


@dataclass(frozen=True)
class MemoryConsolidationResult:
    retained: tuple[MemoryRecord, ...]
    pruned_stale_auto: int
    deduped_auto: int
    dropped_ineligible: int


def consolidate_scoped_memories(
    existing: Iterable[MemoryRecord],
    fresh_candidates: Iterable[MemoryRecord] = (),
    *,
    stale_auto_keys: frozenset[str] = frozenset(),
) -> MemoryConsolidationResult:
    """Prune and dedupe stale auto summaries first, protect human entries, and drop isolated rooms."""
    human_by_slot: dict[tuple[str, str], MemoryRecord] = {}
    auto_by_slot: dict[tuple[str, str], MemoryRecord] = {}
    seen_auto_text: set[tuple[str, str]] = set()
    pruned_stale = 0
    deduped = 0
    dropped_ineligible = 0

    def _eligible(rec: MemoryRecord) -> bool:
        return (
            not rec.isolated
            and rec.rsi_eligible
            and rec.scope in ELIGIBLE_RSI_SCOPES
            and bool(rec.text.strip())
        )

    for rec in existing:
        slot = (rec.namespace, rec.key)
        if rec.source == "human":
            if not rec.isolated and rec.scope in ELIGIBLE_RSI_SCOPES:
                human_by_slot[slot] = rec
            else:
                dropped_ineligible += 1
            continue
        if not _eligible(rec):
            dropped_ineligible += 1
            continue
        if rec.key in stale_auto_keys:
            pruned_stale += 1
            continue
        sig = (rec.namespace, " ".join(rec.text.split()).lower())
        if sig in seen_auto_text or slot in auto_by_slot:
            deduped += 1
            continue
        seen_auto_text.add(sig)
        auto_by_slot[slot] = rec

    for cand in fresh_candidates:
        if not _eligible(cand):
            dropped_ineligible += 1
            continue
        slot = (cand.namespace, cand.key)
        if slot in human_by_slot:
            # Never overwrite a human-curated memory key with an automated summary
            continue
        sig = (cand.namespace, " ".join(cand.text.split()).lower())
        if sig in seen_auto_text and slot not in auto_by_slot:
            deduped += 1
            continue
        seen_auto_text.add(sig)
        auto_by_slot[slot] = cand

    merged = list(human_by_slot.values()) + [
        rec for slot, rec in auto_by_slot.items() if slot not in human_by_slot
    ]
    return MemoryConsolidationResult(
        retained=tuple(merged),
        pruned_stale_auto=pruned_stale,
        deduped_auto=deduped,
        dropped_ineligible=dropped_ineligible,
    )
