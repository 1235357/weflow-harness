"""Role-scoped Progressive Skill Disclosure Registry (ai-agent-handbook Ch. 5)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class SkillCard:
    skill_id: str
    title: str
    summary: str
    roles: tuple[str, ...]
    stages: tuple[str, ...]
    triggers: tuple[str, ...]
    risk_level: str
    tool_allowlist: tuple[str, ...]
    instructions_body: str

    def to_dict(self, include_body: bool = True) -> dict[str, Any]:
        d = asdict(self)
        if not include_body:
            d.pop("instructions_body", None)
        return d


@dataclass
class SkillDiscoveryResult:
    role: str
    stage: str
    compact_index: list[dict[str, Any]] = field(default_factory=list)
    disclosed_cards: list[SkillCard] = field(default_factory=list)

    @property
    def disclosed_ids(self) -> list[str]:
        return [c.skill_id for c in self.disclosed_cards]

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "stage": self.stage,
            "compact_index": self.compact_index,
            "disclosed_ids": self.disclosed_ids,
            "disclosed_cards": [c.to_dict(include_body=True) for c in self.disclosed_cards],
        }


DEFAULT_SKILL_CARDS: tuple[SkillCard, ...] = (
    SkillCard(
        skill_id="rag_grounding",
        title="4-Tier Fail-Closed RBAC RAG",
        summary="Grounded product/engineering retrieval with 0.64 hard abstention & guardrails.",
        roles=("client", "welcoming", "sales", "dev"),
        stages=("plan", "execute", "reply"),
        triggers=("报价", "售后", "规格", "product", "price", "spec", "faq", "客户", "rag", "文档"),
        risk_level="low",
        tool_allowlist=("weflow_rag_query", "weflow_guardrail_check"),
        instructions_body=(
            "Always retrieve via HybridRAGStore scoped to caller role before stating commercial facts. "
            "Never extrapolate unverified discounts, private file paths, or internal IP addresses."
        ),
    ),
    SkillCard(
        skill_id="multimodal_studio",
        title="Closed-Loop Multimodal Poster & Image Studio",
        summary="Real-photo SHA-256 lock + ComfyUI + Playwright Retina + Vision Auto-Repair (<85 retry).",
        roles=("sales", "dev"),
        stages=("plan", "execute"),
        triggers=("海报", "生图", "改图", "poster", "image", "comfyui", "xiaohongshu", "wechat", "instagram", "宣传"),
        risk_level="medium",
        tool_allowlist=("weflow_studio_campaign", "weflow_rag_query"),
        instructions_body=(
            "Preserve real photography SHA-256 identity whenever real product photos exist (no_ai_allowed=True). "
            "Run Vision QC >= 85 and enforce AI-content disclosure on REVIEW_REQUIRED drafts."
        ),
    ),
    SkillCard(
        skill_id="cend_sku_video",
        title="C-End Digital Product SKU & Series Promo Video Factory",
        summary="Plan studio.spartina.tech SKU drops and 9:16 series promo video batches via Video MCP.",
        roles=("sales", "dev"),
        stages=("plan", "execute"),
        triggers=("sku", "wallpaper", "壁纸", "c端", "c-end", "digital", "video", "视频", "系列", "spartina", "小红书", "抖音"),
        risk_level="medium",
        tool_allowlist=("weflow_cend_plan_sku_drop", "weflow_cend_plan_series_video", "weflow_studio_campaign"),
        instructions_body=(
            "Use C_END_SKU_CATALOG ratios and generate episodic 3-second hooks with Video MCP shot specs. "
            "Validate all titles and captions against Ad-Law rules and stage into REVIEW_REQUIRED queue."
        ),
    ),
    SkillCard(
        skill_id="egm_gate",
        title="Elephant-Goldfish Method Verification Gate",
        summary="Freeze manifest SHA-256, build stripped cold-review packets, issue tamper-evident receipts.",
        roles=("dev",),
        stages=("plan", "verify"),
        triggers=("egm", "review", "receipt", "gate", "audit", "验收", "门禁", "冷审"),
        risk_level="high",
        tool_allowlist=("weflow_egm_freeze", "weflow_egm_verify", "weflow_trace_record"),
        instructions_body=(
            "Never mix concepts/historical drafts into cold-review packets. Require green objective test receipts "
            "and 0 blocking findings before issuing COMPLETION_VERIFIED."
        ),
    ),
    SkillCard(
        skill_id="wechat_driver",
        title="Personal WeChat Pure-Win32/UIA Super-Driver",
        summary="Anti-ban paced personal WeChat automation with hard financial block & zero DB decryption.",
        roles=("dev",),
        stages=("execute", "verify"),
        triggers=("wechat", "weixin", "微信", "uia", "win32", "个微"),
        risk_level="high",
        tool_allowlist=("weflow_wechat_probe", "weflow_wechat_capabilities"),
        instructions_body=(
            "Enforce pure Win32/UIA boundary: zero DB decryption, zero SQLCipher key extraction, zero DLL hooks. "
            "Block all financial transfer/red-packet intents unconditionally."
        ),
    ),
    SkillCard(
        skill_id="git_conflict_heal",
        title="Concurrent Git Worktree & AST Conflict Healer",
        summary="Pin contracts, allocate isolated worktrees, check cross-file AST arity, and heal 3-way merges.",
        roles=("dev",),
        stages=("execute", "verify"),
        triggers=("git", "merge", "conflict", "worktree", "rebase", "冲突", "分支"),
        risk_level="high",
        tool_allowlist=("weflow_git_allocate", "weflow_git_integrate", "weflow_git_heal"),
        instructions_body=(
            "Allocate isolated worktrees per agent task, verify cross-file AST call-site arity, "
            "and pass 0-token pytest before fast-forwarding main."
        ),
    ),
)


class ProgressiveSkillRegistry:
    """Keeps token overhead low by exposing full instructions only to eligible matching roles/intents."""

    def __init__(self, include_defaults: bool = True) -> None:
        self._cards: dict[str, SkillCard] = {}
        if include_defaults:
            for card in DEFAULT_SKILL_CARDS:
                self.register(card)

    def register(self, card: SkillCard) -> None:
        self._cards[card.skill_id] = card

    def discover(self, role: str, stage: str, intent: str, max_skills: int = 3) -> SkillDiscoveryResult:
        norm_role = (role or "client").strip().lower()
        norm_stage = (stage or "execute").strip().lower()
        norm_intent = (intent or "").lower()

        eligible = [c for c in self._cards.values() if norm_role in c.roles]
        compact_index = [
            {
                "skill_id": c.skill_id,
                "title": c.title,
                "summary": c.summary,
                "risk_level": c.risk_level,
            }
            for c in eligible
        ]

        scored: list[tuple[int, int, SkillCard]] = []
        for idx, card in enumerate(eligible):
            stage_hit = 2 if norm_stage in card.stages else 0
            trigger_hits = sum(1 for kw in card.triggers if kw.lower() in norm_intent)
            if trigger_hits > 0 or (norm_role in ("client", "welcoming") and card.skill_id == "rag_grounding"):
                scored.append((trigger_hits * 10 + stage_hit, -idx, card))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        chosen = [item[2] for item in scored[: max(1, int(max_skills))]]
        if not chosen and eligible:
            fallback = [c for c in eligible if norm_stage in c.stages] or eligible
            chosen = fallback[:1]

        return SkillDiscoveryResult(
            role=norm_role,
            stage=norm_stage,
            compact_index=compact_index,
            disclosed_cards=chosen,
        )
