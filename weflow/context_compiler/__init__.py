"""Context Engineering primitives modeled on aliyun/ai-agent-handbook Ch. 5."""
from __future__ import annotations

from .compiler import CompiledContext, DynamicContextCompiler, estimate_tokens
from .scratchpad import OffloadedArtifact, ScratchpadOffloader
from .skills import DEFAULT_SKILL_CARDS, ProgressiveSkillRegistry, SkillCard, SkillDiscoveryResult

__all__ = [
    "CompiledContext",
    "DEFAULT_SKILL_CARDS",
    "DynamicContextCompiler",
    "OffloadedArtifact",
    "ProgressiveSkillRegistry",
    "ScratchpadOffloader",
    "SkillCard",
    "SkillDiscoveryResult",
    "estimate_tokens",
]
