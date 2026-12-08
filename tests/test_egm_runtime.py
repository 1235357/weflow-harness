"""Unit tests for weflow.egm runtime gate, cold packet isolation, receipts, and CLI."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import pytest

from weflow.cli import main as cli_main
from weflow.egm import (
    COMPLETION_RECEIPT_REL,
    READINESS_RECEIPT_REL,
    EGMGateError,
    build_cold_review_packet,
    freeze_manifest,
    issue_completion_receipt,
    issue_readiness_receipt,
    validate_completion,
    validate_readiness,
    verify_receipt,
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, obj: dict) -> bytes:
    raw = json.dumps(obj, indent=2, sort_keys=False).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return raw


def _make_review(
    *,
    report_id: str,
    task_id: str,
    role: str,
    target_digest: str,
    session_id: str,
    main_session_id: str,
    provided_inputs: list[str],
    verdict: str = "no_blockers",
    findings: list[dict] | None = None,
) -> dict:
    return {
        "schema_version": 1,
        "report_id": report_id,
        "task_id": task_id,
        "role": role,
        "target_digest": target_digest,
        "session_id": session_id,
        "main_session_id": main_session_id,
        "context": "cold",
        "provenance": "operator_attested",
        "provided_inputs": list(provided_inputs),
        "read_inputs": list(provided_inputs),
        "access_gaps": [],
        "interpretation": f"Cold {role} inspection completed.",
        "limits": "Inspected only frozen inputs listed above.",
        "verdict": verdict,
        "findings": findings or [],
    }


def _build_valid_bundle(root: Path, *, with_completion: bool = True) -> dict:
    task_id = "egm-runtime-smoke"
    main_session_id = "main-sess-01"
    root.mkdir(parents=True, exist_ok=True)
    (root / "concepts.md").write_text("# Concepts\nInternal reasoning notes.\n", encoding="utf-8")
    (root / "design.md").write_text("# Design\nModule behavior and test contract.\n", encoding="utf-8")
    (root / "impl").mkdir(parents=True, exist_ok=True)
    (root / "impl" / "mod.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "tests" / "test_mod.py").write_text("def test_add():\n    assert 1 + 2 == 3\n", encoding="utf-8")

    task = {
        "schema_version": 1,
        "task_id": task_id,
        "main_session_id": main_session_id,
        "mode": "implementation",
        "protocol_id": "egm-proto-v1",
        "scope": "Verify EGM runtime",
        "authority": {
            "level": "operator_attested",
            "reference": "phase-h-test",
            "allowed_actions": ["edit_test_bundle"],
            "prohibited_actions": [],
        },
        "design_inputs": [],
        "implementation_files": ["impl/mod.py"],
        "test_files": ["tests/test_mod.py"],
        "config_files": [],
        "acceptance": [
            {
                "id": "AC-01",
                "pass_condition": "add returns sum",
                "fail_condition": "add fails",
                "test_ids": ["tests.test_mod.TestMod.test_add"],
            }
        ],
        "stop_conditions": ["Any blocker"],
    }
    _write_json(root / "task.json", task)
    adoption = {
        "schema_version": 1,
        "level": "operator_attested",
        "status": "complete",
        "main_session_id": main_session_id,
        "catalog_sha256": _sha256_bytes(b"catalog"),
        "sources": [
            {
                "id": "src-01",
                "sha256": _sha256_bytes(b"source"),
                "segments": ["s1"],
                "read_segments": ["s1"],
                "gaps": [],
            }
        ],
        "limits": "All required segments read.",
    }
    _write_json(root / "adoption.json", adoption)

    design_manifest = freeze_manifest(root, "design")
    design_packet = build_cold_review_packet(root, "design")
    assert "concepts.md" not in design_packet["provided_inputs"]

    for idx, role in enumerate(("comprehension", "criticism", "readiness"), start=1):
        rev = _make_review(
            report_id=f"rev-{role}",
            task_id=task_id,
            role=role,
            target_digest=design_manifest["digest"],
            session_id=f"cold-design-{idx}",
            main_session_id=main_session_id,
            provided_inputs=design_packet["provided_inputs"],
        )
        _write_json(root / "reviews" / f"{role}.json", rev)

    _write_json(
        root / "design-ledger.json",
        {
            "schema_version": 1,
            "task_id": task_id,
            "scope": "design",
            "target_digest": design_manifest["digest"],
            "decisions": [],
            "conflicts": [],
        },
    )

    if not with_completion:
        return {"design_manifest": design_manifest}

    impl_manifest = freeze_manifest(root, "implementation")
    impl_packet = build_cold_review_packet(root, "implementation")
    assert "concepts.md" not in impl_packet["provided_inputs"]

    result_bytes = _write_json(
        root / "runs" / "local" / "result.json",
        {
            "schema_version": 1,
            "task_id": task_id,
            "tests_run": 1,
            "discovery_errors": [],
            "tests": [{"id": "tests.test_mod.TestMod.test_add", "status": "passed"}],
        },
    )
    _write_json(
        root / "runs" / "local" / "receipt.json",
        {
            "schema_version": 1,
            "task_id": task_id,
            "implementation_digest": impl_manifest["digest"],
            "before_digest": impl_manifest["digest"],
            "after_digest": impl_manifest["digest"],
            "result_sha256": _sha256_bytes(result_bytes),
            "classification": "passed",
            "exit_code": 0,
            "timed_out": False,
            "output_limited": False,
        },
    )

    finding = {
        "id": "F-01",
        "severity": "low",
        "blocking": False,
        "location": "impl/mod.py:1",
        "evidence": "Single integer signature tested.",
        "consequence": "Advisory note only.",
        "required_action": "Document boundary.",
        "uncertainty": "low",
    }
    _write_json(
        root / "reviews" / "code.json",
        _make_review(
            report_id="rev-code",
            task_id=task_id,
            role="code",
            target_digest=impl_manifest["digest"],
            session_id="cold-code-1",
            main_session_id=main_session_id,
            provided_inputs=impl_packet["provided_inputs"],
            verdict="concerns",
            findings=[finding],
        ),
    )
    _write_json(
        root / "code-ledger.json",
        {
            "schema_version": 1,
            "task_id": task_id,
            "scope": "code",
            "target_digest": impl_manifest["digest"],
            "decisions": [
                {
                    "finding_id": "rev-code:F-01",
                    "disposition": "risk_accepted",
                    "rationale": "Scope strictly tests integer inputs.",
                    "evidence_paths": ["impl/mod.py", "tests/test_mod.py"],
                    "owner": "owner",
                    "authority_reference": "phase-h-test",
                }
            ],
            "conflicts": [],
        },
    )
    return {"design_manifest": design_manifest, "impl_manifest": impl_manifest}


def test_readiness_and_completion_gates_and_receipts(tmp_path: Path) -> None:
    root = tmp_path / "egm_ok"
    _build_valid_bundle(root)

    r_rep = validate_readiness(root)
    assert r_rep["passed"] is True
    r_rcpt = issue_readiness_receipt(root)
    assert r_rcpt["status"] == "READY_FOR_EXECUTION"
    assert (root / READINESS_RECEIPT_REL).exists()
    assert verify_receipt(root, "readiness")["receipt_sha256"] == r_rcpt["receipt_sha256"]

    c_rep = validate_completion(root)
    assert c_rep["passed"] is True
    c_rcpt = issue_completion_receipt(root)
    assert c_rcpt["status"] == "COMPLETION_VERIFIED"
    assert (root / COMPLETION_RECEIPT_REL).exists()
    assert verify_receipt(root, "completion")["receipt_sha256"] == c_rcpt["receipt_sha256"]


def test_negative_concepts_leak_into_review(tmp_path: Path) -> None:
    root = tmp_path / "egm_leak"
    _build_valid_bundle(root)
    code_rev = json.loads((root / "reviews" / "code.json").read_text(encoding="utf-8"))
    code_rev["provided_inputs"] = sorted([*code_rev["provided_inputs"], "concepts.md"])
    code_rev["read_inputs"] = list(code_rev["provided_inputs"])
    _write_json(root / "reviews" / "code.json", code_rev)

    rep = validate_completion(root)
    assert rep["passed"] is False
    assert any("concepts.md" in c["detail"] for c in rep["checks"] if not c["passed"])


def test_negative_stale_manifest_after_file_tamper(tmp_path: Path) -> None:
    root = tmp_path / "egm_tamper"
    _build_valid_bundle(root)
    (root / "impl" / "mod.py").write_text("def add(a: int, b: int) -> int:\n    return a - b\n", encoding="utf-8")

    rep = validate_completion(root)
    assert rep["passed"] is False
    assert any(c["code"] == "stale_manifest" for c in rep["checks"] if not c["passed"])


def test_negative_stale_test_receipt(tmp_path: Path) -> None:
    root = tmp_path / "egm_stale_tests"
    _build_valid_bundle(root)
    rcpt = json.loads((root / "runs" / "local" / "receipt.json").read_text(encoding="utf-8"))
    rcpt["after_digest"] = "0" * 64
    _write_json(root / "runs" / "local" / "receipt.json", rcpt)

    rep = validate_completion(root)
    assert rep["passed"] is False
    assert any(c["code"] == "stale_tests" for c in rep["checks"] if not c["passed"])


def test_negative_blocking_finding_open(tmp_path: Path) -> None:
    root = tmp_path / "egm_blocking"
    _build_valid_bundle(root)
    code_rev = json.loads((root / "reviews" / "code.json").read_text(encoding="utf-8"))
    code_rev["verdict"] = "blocked"
    code_rev["findings"][0]["blocking"] = True
    _write_json(root / "reviews" / "code.json", code_rev)

    rep = validate_completion(root)
    assert rep["passed"] is False
    assert any(c["code"] == "blocking_review" for c in rep["checks"] if not c["passed"])


def test_negative_unresolved_ledger_decision(tmp_path: Path) -> None:
    root = tmp_path / "egm_unresolved"
    _build_valid_bundle(root)
    ledger = json.loads((root / "code-ledger.json").read_text(encoding="utf-8"))
    ledger["decisions"][0]["disposition"] = "accepted_for_fix"
    _write_json(root / "code-ledger.json", ledger)

    rep = validate_completion(root)
    assert rep["passed"] is False
    assert any("unresolved" in c["detail"] for c in rep["checks"] if not c["passed"])


def test_negative_tampered_receipt_fails_verification(tmp_path: Path) -> None:
    root = tmp_path / "egm_tampered_rcpt"
    _build_valid_bundle(root)
    issue_completion_receipt(root)
    rcpt = json.loads((root / COMPLETION_RECEIPT_REL).read_text(encoding="utf-8"))
    rcpt["receipt_sha256"] = "f" * 64
    _write_json(root / COMPLETION_RECEIPT_REL, rcpt)

    with pytest.raises(EGMGateError) as exc:
        verify_receipt(root, "completion")
    assert exc.value.code == "tampered_receipt"


def test_negative_symlink_path_escape(tmp_path: Path) -> None:
    root = tmp_path / "egm_symlink"
    outside = tmp_path / "outside.py"
    outside.write_text("print('outside')\n", encoding="utf-8")
    _build_valid_bundle(root, with_completion=False)
    target = root / "impl" / "mod.py"
    target.unlink()
    try:
        os.symlink(outside, target)
    except OSError:
        pytest.skip("Symlinks require elevated privileges on this Windows host")

    with pytest.raises(EGMGateError) as exc:
        freeze_manifest(root, "implementation")
    assert exc.value.code == "unsafe_path"


def test_cli_egm_commands_smoke(tmp_path: Path, capsys) -> None:
    root = tmp_path / "egm_cli"
    _build_valid_bundle(root)

    assert cli_main(["egm-freeze", "--root", str(root), "--kind", "design"]) == 0
    freeze_out = json.loads(capsys.readouterr().out)
    assert freeze_out["ok"] is True

    assert cli_main(["egm-packet", "--root", str(root), "--stage", "implementation"]) == 0
    pkt_out = json.loads(capsys.readouterr().out)
    assert pkt_out["ok"] is True
    assert "concepts.md" not in pkt_out["packet"]["provided_inputs"]

    assert cli_main(["egm-verify", "--root", str(root), "--stage", "completion", "--issue-receipt"]) == 0
    ver_out = json.loads(capsys.readouterr().out)
    assert ver_out["passed"] is True
    assert ver_out["receipt"]["status"] == "COMPLETION_VERIFIED"
