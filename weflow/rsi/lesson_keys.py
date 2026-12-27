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


def plan_empty_key_backfill(
    rows: list[tuple[str, str, str]],
    existing_keys_by_ns: dict[str, set[str]],
) -> tuple[list[tuple[str, str]], list[str]]:
    """Plan idempotent RSI lesson key backfills, pruning duplicates before key assignment.

    Each row is `(memory_id, namespace, text)` ordered newest-first. Returns `(updates, deletes)`
    where `updates` are `(memory_id, new_key)` pairs and `deletes` are duplicate `memory_id`s.
    """
    seen_by_ns: dict[str, set[str]] = {
        str(ns): set(keys) for ns, keys in (existing_keys_by_ns or {}).items()
    }
    updates: list[tuple[str, str]] = []
    deletes: list[str] = []
    for mid, ns, raw_text in rows:
        txt = str(raw_text or "")
        match = re.match(r"^\s*\[([A-Za-z0-9_ -]{1,48})\]", txt)
        parsed_cat = match.group(1) if match else "other"
        digest = hashlib.sha256(txt.encode("utf-8")).hexdigest()
        new_key = build_rsi_lesson_memory_key(parsed_cat, digest)
        ns_keys = seen_by_ns.setdefault(str(ns or ""), set())
        if new_key in ns_keys:
            deletes.append(str(mid))
            continue
        updates.append((str(mid), new_key))
        ns_keys.add(new_key)
    return updates, deletes


__all__ = [
    "build_rsi_lesson_key_from_text",
    "build_rsi_lesson_memory_key",
    "lesson_content_sha256",
    "parse_rsi_lesson_memory_key",
    "plan_empty_key_backfill",
]
