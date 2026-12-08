"""Workspace-backed content-addressed Scratchpad Offloader (ai-agent-handbook Ch. 5)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class OffloadedArtifact:
    scratch_id: str
    label: str
    path: str
    sha256: str
    char_count: int
    preview: str
    pointer_text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ScratchpadOffloader:
    """Offloads oversized context/tool payloads to SHA-256 workspace files with lossless slices."""

    def __init__(self, root_dir: str | Path, threshold_chars: int = 2400) -> None:
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.threshold_chars = max(128, int(threshold_chars))

    def _artifact_paths(self, scratch_id: str) -> tuple[Path, Path]:
        safe_id = "".join(ch for ch in scratch_id if ch.isalnum() or ch in ("-", "_"))
        if not safe_id or safe_id != scratch_id:
            raise ValueError(f"Invalid scratch_id: {scratch_id!r}")
        return self.root_dir / f"{safe_id}.txt", self.root_dir / f"{safe_id}.meta.json"

    def offload(self, label: str, text: str) -> OffloadedArtifact:
        raw = text if isinstance(text, str) else str(text)
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        scratch_id = f"scr_{digest[:12]}"
        body_path, meta_path = self._artifact_paths(scratch_id)
        if not body_path.exists():
            body_path.write_text(raw, encoding="utf-8")
        head = raw[:160].replace("\n", " ").strip()
        tail = raw[-120:].replace("\n", " ").strip() if len(raw) > 220 else ""
        preview = f"{head} ... {tail}".strip() if tail else head
        pointer = (
            f"[offloaded:{scratch_id} label={label} chars={len(raw)} sha256={digest[:16]} "
            f"read_slice(offset=0,limit=1200)] {preview[:200]}"
        )
        art = OffloadedArtifact(
            scratch_id=scratch_id,
            label=label,
            path=str(body_path),
            sha256=digest,
            char_count=len(raw),
            preview=preview,
            pointer_text=pointer,
        )
        meta_path.write_text(json.dumps(art.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return art

    def read_slice(self, scratch_id: str, offset: int = 0, limit: int = 1200) -> str:
        body_path, _ = self._artifact_paths(scratch_id)
        if not body_path.exists():
            raise FileNotFoundError(f"Scratch artifact not found: {scratch_id}")
        raw = body_path.read_text(encoding="utf-8")
        start = max(0, int(offset))
        end = start + max(1, int(limit))
        return raw[start:end]

    def list_artifacts(self) -> list[OffloadedArtifact]:
        out: list[OffloadedArtifact] = []
        for meta_path in sorted(self.root_dir.glob("*.meta.json")):
            try:
                data = json.loads(meta_path.read_text(encoding="utf-8"))
                out.append(OffloadedArtifact(**data))
            except Exception:
                continue
        return out
