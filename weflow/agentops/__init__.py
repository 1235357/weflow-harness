"""AgentOps Trajectory Tracing, Golden Dataset Flywheel & Controlled Self-Evolution (Handbook Ch. 13, 21, 23)."""
from __future__ import annotations

from .dual_ledger import DualStageLatencyLedger, STAGE_LATENCY_FIELDS, StageLatencyRecord, is_tool_result_ok
from .eval_flywheel import EvalReport, EvolutionGateDecision, GoldenCase, GoldenEvalFlywheel
from .memory_dag import (
    AppendOnlyMemoryDagLedger,
    CanonicalManifestResult,
    PreparedContextBundle,
    PreparedContextItem,
    UNTRUSTED_TRUST_LEVEL,
    apply_canonical_manifest,
    estimate_prompt_tokens,
    is_isolated_scope,
    render_untrusted_context_block,
    sanitize_untrusted_content,
    wrap_untrusted_context,
)
from .operator_guards import (
    ELIGIBLE_RSI_SCOPES,
    MemoryConsolidationResult,
    MemoryRecord,
    PasteReadbackDecision,
    PositiveReadinessVerdict,
    consolidate_scoped_memories,
    evaluate_positive_readiness,
    normalize_composer_text,
    verify_paste_readback,
)
from .tracer import TrajectoryStore, redact_sensitive

__all__ = [
    "AppendOnlyMemoryDagLedger",
    "CanonicalManifestResult",
    "DualStageLatencyLedger",
    "ELIGIBLE_RSI_SCOPES",
    "EvalReport",
    "EvolutionGateDecision",
    "GoldenCase",
    "GoldenEvalFlywheel",
    "MemoryConsolidationResult",
    "MemoryRecord",
    "PasteReadbackDecision",
    "PositiveReadinessVerdict",
    "PreparedContextBundle",
    "PreparedContextItem",
    "STAGE_LATENCY_FIELDS",
    "StageLatencyRecord",
    "TrajectoryStore",
    "UNTRUSTED_TRUST_LEVEL",
    "apply_canonical_manifest",
    "consolidate_scoped_memories",
    "estimate_prompt_tokens",
    "evaluate_positive_readiness",
    "is_isolated_scope",
    "is_tool_result_ok",
    "normalize_composer_text",
    "redact_sensitive",
    "render_untrusted_context_block",
    "sanitize_untrusted_content",
    "verify_paste_readback",
    "wrap_untrusted_context",
]
