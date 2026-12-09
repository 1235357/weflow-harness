"""Shared Tier-A and Tier-B public repository sanitization rules."""
from __future__ import annotations

import re

TIER_A_FORBIDDEN_LITERALS: tuple[str, ...] = (
    "192.168.",
    "10.33.",
    "自适应",
    "雨影",
    "yingda",
    "/data/",
    ".18",
    ".141",
    ".15",
    "锦宏",
    "家",
    "Jinhong",
    "Taoyuan",
)

TIER_B_INFRA_RE = re.compile(
    r"(?<!\d)(?:192\.168\.\d+|10\.33\.\d+|/(?:data|home|opt)/[A-Za-z0-9._-]+|(?i:[a-z]:\\(?:Users|Desktop)\\[^\s\"'<>]+)|(?<![0-9a-zA-Z])\.(?:18|141|15)(?=[:/\s\"',)\x60\u4e00-\u9fff]|$))"
)
TIER_B_CODENAME_RE = re.compile(r"自适应|雨影|锦宏|Jinhong|Taoyuan")
TIER_B_NONCREDIT_AUTHOR_RE = re.compile(r"(?<![a-zA-Z])yingda(?!\s+yu\b)", re.IGNORECASE)
FORBIDDEN_FAMILY_LITERAL = "\u5bb6"


def scan_tier_a(text: str, *, label: str = "drawio") -> list[str]:
    """Return list of Tier-A violation descriptions (must be empty for public .drawio XML)."""
    issues: list[str] = []
    for token in TIER_A_FORBIDDEN_LITERALS:
        if token in text:
            issues.append(f"{label}: contains forbidden Tier-A literal {token!r}")
    for idx, ch in enumerate(text):
        code = ord(ch)
        if not ((32 <= code < 127) or ch in ("\n", "\r", "\t")):
            issues.append(f"{label}: non-ASCII character U+{code:04X} at offset {idx}")
            break
    return issues


def scan_tier_b(text: str, *, label: str = "artifact", forbid_cjk_home: bool = True) -> list[str]:
    """Return list of Tier-B violation descriptions across HTML/SVG/JSON/Markdown."""
    issues: list[str] = []
    for name, pattern in (
        ("infra_token", TIER_B_INFRA_RE),
        ("codename", TIER_B_CODENAME_RE),
        ("noncredit_author", TIER_B_NONCREDIT_AUTHOR_RE),
    ):
        match = pattern.search(text)
        if match:
            issues.append(f"{label}: matched Tier-B {name} ({match.group(0)!r})")
    if forbid_cjk_home and FORBIDDEN_FAMILY_LITERAL in text:
        issues.append(f"{label}: contains literal CJK private token")
    return issues
