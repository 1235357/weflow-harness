"""Canonical SHA-256 EGM gate receipt issuance and fail-closed verification."""
from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

from .gate import (
    EGMGateError,
    SCHEMA_VERSION,
    _require,
    atomic_write_bytes,
    canonical_json,
    load_json_strict,
    sha256_bytes,
    validate_completion,
    validate_readiness,
    validate_root,
)

READINESS_RECEIPT_REL = "runs/egm_readiness_receipt.json"
COMPLETION_RECEIPT_REL = "runs/egm_completion_receipt.json"


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _receipt_digest(payload: dict[str, Any]) -> str:
    body = {k: v for k, v in payload.items() if k != "receipt_sha256"}
    return sha256_bytes(canonical_json(body))


def _gate_failure_detail(report: dict[str, Any]) -> str:
    failed = [c for c in report.get("checks", []) if not c.get("passed")]
    if failed:
        return "; ".join(f"{c.get('code')}: {c.get('detail')}" for c in failed)
    return "gate validation failed"


def issue_readiness_receipt(root: Path | str) -> dict[str, Any]:
    """Validate readiness gate and atomically write ``runs/egm_readiness_receipt.json``."""
    resolved = validate_root(root)
    report = validate_readiness(resolved)
    _require(report.get("passed"), f"Readiness gate failed: {_gate_failure_detail(report)}", "readiness_failed")
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "stage": "readiness",
        "status": "READY_FOR_EXECUTION",
        "task_id": report["task_id"],
        "design_digest": report["design_digest"],
        "review_report_ids": list(report["review_report_ids"]),
        "issued_at": _utc_now_iso(),
    }
    payload["receipt_sha256"] = _receipt_digest(payload)
    atomic_write_bytes(resolved, READINESS_RECEIPT_REL, canonical_json(payload) + b"\n")
    return payload


def issue_completion_receipt(root: Path | str) -> dict[str, Any]:
    """Validate completion gate and atomically write ``runs/egm_completion_receipt.json``."""
    resolved = validate_root(root)
    report = validate_completion(resolved)
    _require(report.get("passed"), f"Completion gate failed: {_gate_failure_detail(report)}", "completion_failed")
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "stage": "completion",
        "status": "COMPLETION_VERIFIED",
        "task_id": report["task_id"],
        "design_digest": report["design_digest"],
        "implementation_digest": report["implementation_digest"],
        "test_result_sha256": report["test_result_sha256"],
        "code_review_id": report["code_review_id"],
        "issued_at": _utc_now_iso(),
    }
    payload["receipt_sha256"] = _receipt_digest(payload)
    atomic_write_bytes(resolved, COMPLETION_RECEIPT_REL, canonical_json(payload) + b"\n")
    return payload


def verify_receipt(root: Path | str, stage: str) -> dict[str, Any]:
    """Re-verify the live EGM gate and match the persisted receipt digest and fields."""
    resolved = validate_root(root)
    if stage == "readiness":
        report = validate_readiness(resolved)
        _require(report.get("passed"), f"Readiness gate failed: {_gate_failure_detail(report)}", "readiness_failed")
        obj = load_json_strict(resolved, READINESS_RECEIPT_REL)
        expected_keys = {
            "schema_version",
            "stage",
            "status",
            "task_id",
            "design_digest",
            "review_report_ids",
            "issued_at",
            "receipt_sha256",
        }
        _require(set(obj) == expected_keys, "Invalid readiness receipt schema", "invalid_receipt")
        _require(obj["schema_version"] == SCHEMA_VERSION, "Unsupported receipt schema_version", "invalid_receipt")
        _require(obj["stage"] == "readiness" and obj["status"] == "READY_FOR_EXECUTION", "Readiness receipt status mismatch", "invalid_receipt")
        _require(obj["receipt_sha256"] == _receipt_digest(obj), "Readiness receipt SHA-256 mismatch", "tampered_receipt")
        _require(obj["task_id"] == report["task_id"], "Readiness receipt task_id mismatch", "stale_receipt")
        _require(obj["design_digest"] == report["design_digest"], "Readiness receipt design_digest stale", "stale_receipt")
        _require(list(obj["review_report_ids"]) == list(report["review_report_ids"]), "Readiness receipt review_report_ids stale", "stale_receipt")
        return obj
    if stage == "completion":
        report = validate_completion(resolved)
        _require(report.get("passed"), f"Completion gate failed: {_gate_failure_detail(report)}", "completion_failed")
        obj = load_json_strict(resolved, COMPLETION_RECEIPT_REL)
        expected_keys = {
            "schema_version",
            "stage",
            "status",
            "task_id",
            "design_digest",
            "implementation_digest",
            "test_result_sha256",
            "code_review_id",
            "issued_at",
            "receipt_sha256",
        }
        _require(set(obj) == expected_keys, "Invalid completion receipt schema", "invalid_receipt")
        _require(obj["schema_version"] == SCHEMA_VERSION, "Unsupported receipt schema_version", "invalid_receipt")
        _require(obj["stage"] == "completion" and obj["status"] == "COMPLETION_VERIFIED", "Completion receipt status mismatch", "invalid_receipt")
        _require(obj["receipt_sha256"] == _receipt_digest(obj), "Completion receipt SHA-256 mismatch", "tampered_receipt")
        _require(obj["task_id"] == report["task_id"], "Completion receipt task_id mismatch", "stale_receipt")
        _require(obj["design_digest"] == report["design_digest"], "Completion receipt design_digest stale", "stale_receipt")
        _require(obj["implementation_digest"] == report["implementation_digest"], "Completion receipt implementation_digest stale", "stale_receipt")
        _require(obj["test_result_sha256"] == report["test_result_sha256"], "Completion receipt test_result_sha256 stale", "stale_receipt")
        _require(obj["code_review_id"] == report["code_review_id"], "Completion receipt code_review_id stale", "stale_receipt")
        return obj
    raise EGMGateError("invalid_stage", f"Unsupported EGM receipt stage: {stage!r}")
