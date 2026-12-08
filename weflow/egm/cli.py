"""CLI helpers for Elephant-Goldfish Method (EGM) freeze, packet, and gate checks."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .gate import (
    EGMGateError,
    freeze_manifest,
    validate_completion,
    validate_readiness,
)
from .packet import build_cold_review_packet
from .receipts import issue_completion_receipt, issue_readiness_receipt


def run_egm_freeze(root: str | Path, kind: str) -> tuple[int, dict[str, Any]]:
    """Freeze a ``design`` or ``implementation`` manifest and return ``(exit_code, payload)``."""
    try:
        manifest = freeze_manifest(root, kind)
        return 0, {"ok": True, "manifest": manifest}
    except EGMGateError as exc:
        return 1, {"ok": False, "error": exc.code, "detail": exc.message}


def run_egm_packet(root: str | Path, stage: str) -> tuple[int, dict[str, Any]]:
    """Build a sanitized cold-review input packet (never including ``concepts.md``)."""
    try:
        packet = build_cold_review_packet(root, stage)
        return 0, {"ok": True, "packet": packet}
    except EGMGateError as exc:
        return 1, {"ok": False, "error": exc.code, "detail": exc.message}


def run_egm_verify(
    root: str | Path,
    stage: str,
    *,
    issue_receipt: bool = False,
) -> tuple[int, dict[str, Any]]:
    """Validate ``readiness`` or ``completion`` gate and optionally write a signed receipt."""
    if stage not in ("readiness", "completion"):
        return 1, {"ok": False, "passed": False, "error": "invalid_stage", "detail": f"Unknown stage: {stage!r}"}
    try:
        report = validate_readiness(root) if stage == "readiness" else validate_completion(root)
    except EGMGateError as exc:
        return 1, {"ok": False, "passed": False, "error": exc.code, "detail": exc.message}

    if not report.get("passed"):
        return 1, {"ok": False, **report}

    if issue_receipt:
        try:
            receipt = (
                issue_readiness_receipt(root)
                if stage == "readiness"
                else issue_completion_receipt(root)
            )
            return 0, {"ok": True, **report, "receipt": receipt}
        except EGMGateError as exc:
            return 1, {"ok": False, "passed": False, "error": exc.code, "detail": exc.message}

    return 0, {"ok": True, **report}
