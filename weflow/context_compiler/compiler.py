"""Dynamic Context Compiler with KV-cache prefix stability & budget control."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import math
from typing import Any

from .scratchpad import OffloadedArtifact, ScratchpadOffloader
from .skills import ProgressiveSkillRegistry, SkillCard


def estimate_tokens(text: str) -> int:
    """Deterministic CJK+Latin token estimator without external tokenizer dependencies."""
    if not text:
        return 0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other = len(text) - cjk
    return max(1, math.ceil(cjk * 1.15 + other / 3.5))


@dataclass
class CompiledContext:
    role: str
    stage: str
    token_budget: int
    est_tokens: int
    prefix_hash: str
    messages: list[dict[str, str]]
    manifest: dict[str, Any]
    disclosed_skills: list[str] = field(default_factory=list)
    offloaded_artifacts: list[OffloadedArtifact] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "stage": self.stage,
            "token_budget": self.token_budget,
            "est_tokens": self.est_tokens,
            "prefix_hash": self.prefix_hash,
            "messages": self.messages,
            "manifest": self.manifest,
            "disclosed_skills": self.disclosed_skills,
            "offloaded_artifacts": [a.to_dict() for a in self.offloaded_artifacts],
        }


class DynamicContextCompiler:
    """Compiles immutable prefix -> progressive skills -> workspace/RAG facts -> budgeted history."""

    def __init__(
        self,
        scratchpad: ScratchpadOffloader,
        skill_registry: ProgressiveSkillRegistry | None = None,
    ) -> None:
        self.scratchpad = scratchpad
        self.skill_registry = skill_registry or ProgressiveSkillRegistry()

    def _fit_or_offload(
        self,
        label: str,
        text: str,
        max_chars: int,
        offloaded: list[OffloadedArtifact],
    ) -> str:
        raw = text.strip()
        if len(raw) <= max_chars and len(raw) <= self.scratchpad.threshold_chars:
            return raw
        art = self.scratchpad.offload(label, raw)
        offloaded.append(art)
        tail_budget = max(80, min(max_chars - len(art.pointer_text) - 16, 400))
        if len(raw) > tail_budget and max_chars > len(art.pointer_text) + 40:
            return f"{art.pointer_text}\n[recent_tail] {raw[-tail_budget:]}"
        return art.pointer_text[:max_chars]

    def compile(
        self,
        *,
        role: str,
        stage: str,
        token_budget: int,
        system_rules: str,
        workspace_facts: str,
        history: list[dict[str, str]],
        intent: str,
        rag_evidence: str | None = None,
        max_skills: int = 3,
    ) -> CompiledContext:
        budget = max(256, int(token_budget))
        offloaded: list[OffloadedArtifact] = []

        # 1. Immutable System Prefix (KV-cache friendly: deterministic header + rules + role)
        immutable_prefix = f"[WeFlow Harness Runtime | role={role} | stage={stage}]\n{system_rules.strip()}"
        prefix_hash = hashlib.sha256(immutable_prefix.encode("utf-8")).hexdigest()[:16]

        # 2. Progressive Skill Disclosure
        discovery = self.skill_registry.discover(role=role, stage=stage, intent=intent, max_skills=max_skills)
        skill_lines = [f"- {c['skill_id']}: {c['summary']}" for c in discovery.compact_index]
        disclosed_blocks = [
            f"[{c.skill_id} | risk={c.risk_level} | tools={','.join(c.tool_allowlist)}]\n{c.instructions_body}"
            for c in discovery.disclosed_cards
        ]
        skills_text = (
            "[Available Skills Index]\n"
            + "\n".join(skill_lines)
            + "\n\n[Loaded Skill Contracts]\n"
            + "\n\n".join(disclosed_blocks)
        )

        # 3. Budget allocation across prefix, skills, workspace/RAG, and history
        fixed_tokens = estimate_tokens(immutable_prefix) + estimate_tokens(skills_text) + 32
        remaining_tokens = max(96, budget - fixed_tokens)
        env_char_cap = max(220, int(remaining_tokens * 1.1))

        facts_text = ""
        if workspace_facts.strip():
            facts_text = "[Workspace Facts]\n" + self._fit_or_offload(
                "workspace_facts", workspace_facts, env_char_cap, offloaded
            )
        if rag_evidence and rag_evidence.strip():
            rag_part = "[RAG Grounded Evidence]\n" + self._fit_or_offload(
                "rag_evidence", rag_evidence, env_char_cap, offloaded
            )
            facts_text = f"{facts_text}\n\n{rag_part}".strip()

        messages: list[dict[str, str]] = [
            {"role": "system", "content": immutable_prefix},
            {"role": "system", "content": skills_text},
        ]
        if facts_text:
            messages.append({"role": "system", "content": facts_text})

        # 4. Compact/offload history from oldest -> newest so latest turns fit within token_budget
        norm_history: list[dict[str, str]] = []
        per_msg_char_cap = max(240, int(budget * 0.9))
        for idx, msg in enumerate(history):
            m_role = str(msg.get("role", "user")).strip() or "user"
            m_content = str(msg.get("content", ""))
            fitted = self._fit_or_offload(f"history_{idx}_{m_role}", m_content, per_msg_char_cap, offloaded)
            norm_history.append({"role": m_role, "content": fitted})

        def total_tokens(msgs: list[dict[str, str]]) -> int:
            return sum(estimate_tokens(m["content"]) + 4 for m in msgs)

        kept_history = list(norm_history)
        dropped_history: list[dict[str, str]] = []
        while kept_history and total_tokens(messages + kept_history) > budget:
            if len(kept_history) == 1 and estimate_tokens(kept_history[0]["content"]) > 40:
                only = kept_history[0]
                shorter_cap = max(80, int((budget - total_tokens(messages)) * 2))
                kept_history[0] = {
                    "role": only["role"],
                    "content": self._fit_or_offload("latest_turn_compact", only["content"], shorter_cap, offloaded),
                }
                break
            dropped_history.append(kept_history.pop(0))

        if dropped_history:
            summary_blob = "\n".join(f"[{m['role']}] {m['content']}" for m in dropped_history)
            art = self.scratchpad.offload("compacted_history", summary_blob)
            offloaded.append(art)
            compacted_note = {"role": "system", "content": f"[Compacted Earlier History]\n{art.pointer_text}"}
            if total_tokens(messages + [compacted_note] + kept_history) <= budget:
                messages.append(compacted_note)

        # Final hard trim guard if fixed_tokens itself was close to tiny caller budget
        if len(messages) > 2 and total_tokens(messages + kept_history) > budget:
            for i in range(len(messages) - 1, 0, -1):
                if total_tokens(messages + kept_history) <= budget:
                    break
                if len(messages[i]["content"]) > 180:
                    messages[i] = {
                        "role": messages[i]["role"],
                        "content": self._fit_or_offload(f"sys_trim_{i}", messages[i]["content"], 160, offloaded),
                    }

        final_messages = messages + kept_history
        final_tokens = total_tokens(final_messages)
        section_tokens = {
            "immutable_prefix": estimate_tokens(immutable_prefix),
            "skills": estimate_tokens(skills_text),
            "workspace_and_rag": estimate_tokens(facts_text),
            "history": sum(estimate_tokens(m["content"]) for m in kept_history),
        }

        return CompiledContext(
            role=role,
            stage=stage,
            token_budget=budget,
            est_tokens=final_tokens,
            prefix_hash=prefix_hash,
            messages=final_messages,
            manifest={
                "prefix_hash": prefix_hash,
                "section_tokens": section_tokens,
                "history_kept": len(kept_history),
                "history_offloaded": len(dropped_history),
                "offloaded_count": len(offloaded),
            },
            disclosed_skills=discovery.disclosed_ids,
            offloaded_artifacts=offloaded,
        )
