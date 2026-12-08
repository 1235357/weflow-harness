"""Cold-reviewer packet builder that derives paths from frozen manifests without concepts.md."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .gate import (
    EGMGateError,
    SCHEMA_VERSION,
    _require,
    cold_review_input_paths,
    validate_current_manifest,
    validate_root,
)


def build_cold_review_packet(root: Path | str, stage: str) -> dict[str, Any]:
    """Build a deterministic cold-reviewer input packet for ``design`` or ``implementation``."""
    if stage not in ("design", "implementation"):
        raise EGMGateError("invalid_stage", f"Unsupported cold review packet stage: {stage!r}")
    resolved = validate_root(root)
    manifest = validate_current_manifest(resolved, stage)
    provided = cold_review_input_paths(manifest)
    _require(
        "concepts.md" not in set(provided),
        "concepts.md must never enter cold review packets",
        "concepts_leak",
    )
    allowed = set(provided)
    file_digests = {
        entry["path"]: entry["sha256"]
        for entry in manifest["files"]
        if entry["path"] in allowed
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "task_id": manifest["task_id"],
        "stage": stage,
        "target_digest": manifest["digest"],
        "provided_inputs": provided,
        "excluded_inputs": ["concepts.md"],
        "file_digests": file_digests,
    }
