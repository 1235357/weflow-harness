"""Context Engineering primitives modeled on aliyun/ai-agent-handbook Ch. 5."""
from __future__ import annotations

from .compiler import CompiledContext, DynamicContextCompiler, estimate_tokens
from .scratchpad import OffloadedArtifact, ScratchpadOffloader
from .segment_compactor import (
    VALID_MEMORY_MODES,
    GroupMemoryPolicy,
    compact_history_segments,
    resolve_group_session_key,
)
from .skills import DEFAULT_SKILL_CARDS, ProgressiveSkillRegistry, SkillCard, SkillDiscoveryResult

__all__ = [
    "CompiledContext",
    "DEFAULT_SKILL_CARDS",
    "DynamicContextCompiler",
    "GroupMemoryPolicy",
    "OffloadedArtifact",
    "ProgressiveSkillRegistry",
    "ScratchpadOffloader",
    "SkillCard",
    "SkillDiscoveryResult",
    "VALID_MEMORY_MODES",
    "compact_history_segments",
    "estimate_tokens",
    "resolve_group_session_key",
]
