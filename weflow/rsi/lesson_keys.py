"""Deterministic RSI lesson memory keys for idempotent lesson storage and deduplication.

Pure Python 3.10+ standard library only.
"""
from __future__ import annotations

import hashlib
import re

_LESSON_KEY_RE = re.compile(r"^rsi_lesson:(?P<category>[a-z0-9_]+):(?P<digest>[a-f0-9]{8,16})$")


def build_rsi_lesson_memory_key(category: str, content_sha256: str) -> str:
    cat = re.sub(r"[^a-z0-9_]+", "_", (category or "other").strip().lower()).strip("_") or "other"
    digest = (content_sha256 or "").strip().lower()[:16]
    if len(digest) < 8:
        raise ValueError("content_sha256 required")
    return f"rsi_lesson:{cat}:{digest}"


def lesson_content_sha256(content: str) -> str:
    """Return canonical UTF-8 SHA-256 hex digest for a lesson body."""
    normalized = str(content or "").replace("\r\n", "\n").strip()
    if not normalized:
        raise ValueError("lesson content must be non-empty")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def build_rsi_lesson_key_from_text(category: str, content: str) -> str:
    """Compute a deterministic RSI lesson key directly from `(category, content)`."""
    return build_rsi_lesson_memory_key(category, lesson_content_sha256(content))


def parse_rsi_lesson_memory_key(key: str) -> tuple[str, str]:
    """Parse `rsi_lesson:<category>:<digest>` into `(category, digest)`."""
    match = _LESSON_KEY_RE.fullmatch(str(key or "").strip())
    if not match:
        raise ValueError(f"Invalid RSI lesson memory key: {key!r}")
    return (match.group("category"), match.group("digest"))


__all__ = [
    "build_rsi_lesson_key_from_text",
    "build_rsi_lesson_memory_key",
    "lesson_content_sha256",
    "parse_rsi_lesson_memory_key",
]
