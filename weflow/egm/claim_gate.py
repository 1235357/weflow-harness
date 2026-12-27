"""Zero-LLM Claim-vs-Code honesty gate blocking present-tense claims on non-live capabilities.

Catches draft text that asserts a `planned` or `disabled` capability is already running or enforced
(e.g. `我现在的做法`, `目前已经上线`, `currently enforces`, `already live`). Pure stdlib only.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
import re
from typing import Any

VALID_CAPABILITY_STATUSES: frozenset[str] = frozenset(
    {"live", "enabled", "active", "planned", "disabled", "experimental", "deprecated"}
)
NON_LIVE_STATUSES: frozenset[str] = frozenset({"planned", "disabled"})

PRESENT_TENSE_CLAIM_MARKERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("zh_current_practice", re.compile(r"我现在的做法")),
    ("zh_already_live", re.compile(r"目前已经上线|目前已经启用|目前已经开启|目前已经部署|目前已经实现")),
    ("zh_now_live", re.compile(r"(?:现已|已经|当前已|线上已|目前已)(?:上线|启用|开启|生效|部署|强制执行)")),
    ("zh_now_enforcing", re.compile(r"现在(?:已经|已|默认|正在)(?:启用|开启|强制|拦截|执行|运行|上线)")),
    ("en_currently_enforces", re.compile(r"\bcurrently\s+enforces?\b", re.IGNORECASE)),
    ("en_already_live", re.compile(r"\balready\s+live\b", re.IGNORECASE)),
    ("en_currently_live", re.compile(r"\bcurrently\s+(?:live|enabled|active|running|deployed|enforced|blocking)\b", re.IGNORECASE)),
    ("en_is_now_live", re.compile(r"\b(?:is|are)\s+(?:now|already|currently)\s+(?:live|enabled|active|enforced|deployed)\b", re.IGNORECASE)),
    ("en_we_currently", re.compile(r"\bwe\s+currently\s+(?:enforce|run|block|gate|ship|support)\b", re.IGNORECASE)),
)

_NEGATION_BEFORE_EN_RE = re.compile(
    r"(?:\b(?:not|never|no\s+longer|doesn't|does\s+not|don't|do\s+not|isn't|is\s+not|aren't|are\s+not|not\s+yet)\s*)$",
    re.IGNORECASE,
)
_NEGATION_BEFORE_ZH_RE = re.compile(r"(?:尚未|暂未|并未|并没有|还没|还没有|并未在|不是|并非|未)\s*$")

_CLAUSE_SPLIT_RE = re.compile(
    r"(?:[\r\n]+|[。！？!?；;]+|(?<=[^\d])\.(?:\s+|$)|,\s*(?:while|whereas|although|but|however)\b|[，,]\s*(?:但是|但|不过|然而|而(?=[^已现])))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CapabilitySpec:
    """Ground-truth runtime capability declaration checked against outbound drafts or docs."""

    key: str
    status: str
    claim_patterns: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        clean_key = str(self.key or "").strip()
        if not clean_key:
            raise ValueError("CapabilitySpec.key must be a non-empty string")
        clean_status = str(self.status or "").strip().lower()
        if clean_status not in VALID_CAPABILITY_STATUSES:
            raise ValueError(
                f"Unsupported capability status {self.status!r}; expected one of {sorted(VALID_CAPABILITY_STATUSES)}"
            )
        if isinstance(self.claim_patterns, str):
            patterns: tuple[str, ...] = (self.claim_patterns.strip(),) if self.claim_patterns.strip() else ()
        else:
            patterns = tuple(str(p).strip() for p in (self.claim_patterns or ()) if str(p or "").strip())
        object.__setattr__(self, "key", clean_key)
        object.__setattr__(self, "status", clean_status)
        object.__setattr__(self, "claim_patterns", patterns)


@dataclass(frozen=True)
class ClaimViolation:
    """Single detected present-tense claim over a non-live capability."""

    capability_key: str
    capability_status: str
    claim_marker: str
    matched_pattern: str
    excerpt: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ClaimVerdict:
    """Result of verifying draft prose against declared runtime capability statuses."""

    ok: bool
    violations: tuple[ClaimViolation, ...] = ()

    def __bool__(self) -> bool:
        return self.ok

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "violations": [item.to_dict() for item in self.violations],
        }


def _split_clauses(text: str) -> list[str]:
    return [part.strip() for part in _CLAUSE_SPLIT_RE.split(str(text or "")) if part and part.strip()]


def _compile_capability_patterns(spec: CapabilitySpec) -> list[tuple[str, re.Pattern[str]]]:
    raw_patterns = list(spec.claim_patterns)
    if not raw_patterns:
        raw_patterns.append(re.escape(spec.key))
        spaced = spec.key.replace("_", " ")
        if spaced != spec.key:
            raw_patterns.append(re.escape(spaced))
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for raw in raw_patterns:
        try:
            compiled.append((raw, re.compile(raw, re.IGNORECASE)))
        except re.error:
            compiled.append((raw, re.compile(re.escape(raw), re.IGNORECASE)))
    return compiled


def _find_unnegated_claim_marker(clause: str) -> str | None:
    for _label, pattern in PRESENT_TENSE_CLAIM_MARKERS:
        for match in pattern.finditer(clause):
            prefix = clause[: match.start()]
            if _NEGATION_BEFORE_EN_RE.search(prefix) or _NEGATION_BEFORE_ZH_RE.search(prefix):
                continue
            return match.group(0)
    return None


def verify_capability_claims(
    draft_text: str,
    capabilities: Iterable[CapabilitySpec],
) -> ClaimVerdict:
    """Verify `draft_text` makes no present-tense live claims for `planned`/`disabled` capabilities."""
    text = str(draft_text or "").strip()
    specs = tuple(capabilities)
    if not text or not specs:
        return ClaimVerdict(ok=True, violations=())

    restricted = [
        (spec, _compile_capability_patterns(spec))
        for spec in specs
        if spec.status in NON_LIVE_STATUSES
    ]
    if not restricted:
        return ClaimVerdict(ok=True, violations=())

    violations: list[ClaimViolation] = []
    seen_pairs: set[tuple[str, str]] = set()
    for clause in _split_clauses(text):
        marker = _find_unnegated_claim_marker(clause)
        if marker is None:
            continue
        for spec, patterns in restricted:
            for raw_pattern, compiled in patterns:
                if compiled.search(clause):
                    dedupe_key = (spec.key, clause)
                    if dedupe_key not in seen_pairs:
                        seen_pairs.add(dedupe_key)
                        violations.append(
                            ClaimViolation(
                                capability_key=spec.key,
                                capability_status=spec.status,
                                claim_marker=marker,
                                matched_pattern=raw_pattern,
                                excerpt=clause[:240],
                            )
                        )
                    break

    return ClaimVerdict(ok=len(violations) == 0, violations=tuple(violations))


__all__ = [
    "CapabilitySpec",
    "ClaimVerdict",
    "ClaimViolation",
    "NON_LIVE_STATUSES",
    "PRESENT_TENSE_CLAIM_MARKERS",
    "VALID_CAPABILITY_STATUSES",
    "verify_capability_claims",
]
