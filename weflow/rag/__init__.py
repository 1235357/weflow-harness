"""WeFlow-Harness v5.0 — 4-Tier Fail-Closed RBAC Hybrid RAG & Hard Guardrail Engine."""
from .engine import (
    ALLOWED_DOMAINS_BY_ROLE,
    PROVENANCE_RANK,
    HybridRAGStore,
    ProvenanceLockError,
    validate_hard_guardrails,
    verify_numeric_faithfulness,
)

__all__ = [
    "ALLOWED_DOMAINS_BY_ROLE",
    "PROVENANCE_RANK",
    "HybridRAGStore",
    "ProvenanceLockError",
    "validate_hard_guardrails",
    "verify_numeric_faithfulness",
]
