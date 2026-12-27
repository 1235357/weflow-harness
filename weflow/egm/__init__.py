"""Elephant-Goldfish Method (EGM) verification, cold-packet, and receipt runtime."""
from __future__ import annotations

from .claim_gate import (
    CapabilitySpec,
    ClaimVerdict,
    ClaimViolation,
    NON_LIVE_STATUSES,
    VALID_CAPABILITY_STATUSES,
    verify_capability_claims,
)
from .cli import run_egm_freeze, run_egm_packet, run_egm_verify
from .gate import (
    DESIGN_REVIEW_ROLES,
    EGMGateError,
    RESOLVED_DISPOSITIONS,
    SCHEMA_VERSION,
    build_manifest,
    cold_review_input_paths,
    freeze_manifest,
    load_json_strict,
    validate_completion,
    validate_current_manifest,
    validate_readiness,
    validate_root,
)
from .packet import build_cold_review_packet
from .receipts import (
    COMPLETION_RECEIPT_REL,
    READINESS_RECEIPT_REL,
    issue_completion_receipt,
    issue_readiness_receipt,
    verify_receipt,
)

__all__ = [
    "COMPLETION_RECEIPT_REL",
    "CapabilitySpec",
    "ClaimVerdict",
    "ClaimViolation",
    "DESIGN_REVIEW_ROLES",
    "EGMGateError",
    "NON_LIVE_STATUSES",
    "READINESS_RECEIPT_REL",
    "RESOLVED_DISPOSITIONS",
    "SCHEMA_VERSION",
    "VALID_CAPABILITY_STATUSES",
    "build_cold_review_packet",
    "build_manifest",
    "cold_review_input_paths",
    "freeze_manifest",
    "issue_completion_receipt",
    "issue_readiness_receipt",
    "load_json_strict",
    "run_egm_freeze",
    "run_egm_packet",
    "run_egm_verify",
    "validate_completion",
    "validate_current_manifest",
    "validate_readiness",
    "validate_root",
    "verify_capability_claims",
    "verify_receipt",
]
