"""DeepSeek Harness (`dsh-superagent`) 2-Layer Eval Pipeline: Fast-Path Gate + Slow-Path Assessment.

Implements:
1. Fast-Path Deterministic Gate: reads ONLY structured platform metadata (sender_kind,
   sender_id, scope_id, addressed_directly) — NEVER reads untrusted body text for privilege checks.
2. Slow-Path Assessment (only for INFERRED_CANDIDATE):
   - Step 1: Card Fast-Filter (bounded header/snippet card; rejects irrelevant chatter cheaply)
   - Step 2: Full Judgement verifying the 3 mandatory preconditions:
     (a) concrete project request, (b) established target state, (c) no unresolved product/design trade-off
3. 3 Operating Modes: OBSERVE (default shadow log) | AUTO (create ticket) | OFF (skip assessment).
4. Policy-versioned Mandate re-verification on wake-up of closed tickets.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..models import EvalMode, GateVerdict, Mandate, PolicySnapshot, Trigger


@dataclass(frozen=True)
class AssessmentResult:
    admitted_to_ticket: bool
    shadow_would_admit: bool
    matched_rule: str
    reason: str
    card_passed: bool = False
    preconditions_passed: bool = False
    approved_scope: str = ""


class FastPathGate:
    """Zero-LLM deterministic admission gate based solely on PolicySnapshot + Trigger metadata."""

    @staticmethod
    def evaluate(trigger: Trigger, policy: PolicySnapshot) -> tuple[GateVerdict, str]:
        if trigger.sender_kind == "bot":
            if trigger.sender_id in policy.allowed_bots:
                return GateVerdict.INFERRED_CANDIDATE, "allowed_bot_candidate"
            return GateVerdict.REJECTED, "unlisted_bot"

        in_list = trigger.sender_id in policy.allowed_humans
        # Top-left quadrant of DeepSeek 2x2 matrix: listed human + direct @/DM -> ALWAYS EXPLICIT_REQUEST
        if in_list and trigger.addressed_directly:
            return GateVerdict.EXPLICIT_REQUEST, "listed_human_direct"

        scope_table = policy.scope_admission.get(trigger.scope_id) or policy.scope_admission.get("*") or {}
        if in_list and not trigger.addressed_directly:
            key = "listed_unmentioned"
        elif not in_list and trigger.addressed_directly:
            key = "unlisted_direct"
        else:
            key = "unlisted_unmentioned"

        verdict = scope_table.get(key, GateVerdict.REJECTED)
        return verdict, f"scope_table:{key}"


class EvalPipeline:
    """Combines FastPathGate + 2-Stage Assessment + Observe/Auto/Off + Mandate Re-Verification."""

    def __init__(
        self,
        *,
        card_fast_filter: Callable[[dict, tuple[str, ...]], str | None] | None = None,
        full_judgement: Callable[[Trigger, str], tuple[bool, str, str]] | None = None,
        card_preview_chars: int = 160,
    ):
        self._card_filter = card_fast_filter or self._default_card_filter
        self._full_judge = full_judgement or self._default_full_judgement
        self.card_preview_chars = card_preview_chars
        self.shadow_observations: list[dict] = []

    @staticmethod
    def _default_card_filter(card: dict, rules: tuple[str, ...]) -> str | None:
        preview = str(card.get("preview", "")).lower()
        for rule in rules:
            tokens = [t.strip().lower() for t in rule.replace("：", ":").split(":")[-1].split(",") if t.strip()]
            if any(tok in preview for tok in tokens):
                return rule
        return None

    @staticmethod
    def _default_full_judgement(trigger: Trigger, matched_rule: str) -> tuple[bool, str, str]:
        txt = trigger.body_text.strip()
        # Reject purely speculative or open-ended design trade-offs
        if any(w in txt for w in ("要不要考虑", "看着不太协调", "整体风格重新设计", "maybe redesign")):
            return False, "unresolved_design_tradeoff", ""
        if len(txt) < 6:
            return False, "insufficient_target_state", ""
        return True, "three_preconditions_met", txt[:120]

    def build_candidate_card(self, trigger: Trigger) -> dict:
        """Deterministic header+snippet card (never invokes LLM to summarize)."""
        return {
            "trigger_id": trigger.trigger_id,
            "source": trigger.source,
            "scope_id": trigger.scope_id,
            "thread_key": trigger.thread_key,
            "sender_id": trigger.sender_id,
            "preview": trigger.body_text[: self.card_preview_chars],
        }

    def evaluate(self, trigger: Trigger, policy: PolicySnapshot) -> tuple[GateVerdict, AssessmentResult, Mandate | None]:
        verdict, gate_reason = FastPathGate.evaluate(trigger, policy)
        if verdict == GateVerdict.REJECTED:
            return verdict, AssessmentResult(False, False, "", f"gate_rejected:{gate_reason}"), None

        if verdict == GateVerdict.EXPLICIT_REQUEST:
            mandate = Mandate(
                policy_version=policy.version,
                admission_level=GateVerdict.EXPLICIT_REQUEST,
                trigger_sender_id=trigger.sender_id,
                scope_id=trigger.scope_id,
                matched_rule="explicit_request",
                approved_scope_summary=trigger.body_text[:140],
                silent_speculative=False,
            )
            return verdict, AssessmentResult(True, True, "explicit_request", gate_reason, True, True, mandate.approved_scope_summary), mandate

        # INFERRED_CANDIDATE path governed by EvalMode
        if policy.eval_mode == EvalMode.OFF:
            return verdict, AssessmentResult(False, False, "", "eval_mode_off"), None

        card = self.build_candidate_card(trigger)
        matched_rule = self._card_filter(card, policy.proactive_rules)
        if not matched_rule:
            return verdict, AssessmentResult(False, False, "", "card_fast_filter_rejected", False, False), None

        passed, judge_reason, scope_summary = self._full_judge(trigger, matched_rule)
        if not passed:
            return verdict, AssessmentResult(False, False, matched_rule, f"full_judgement_rejected:{judge_reason}", True, False), None

        if policy.eval_mode == EvalMode.OBSERVE:
            self.shadow_observations.append({
                "trigger_id": trigger.trigger_id,
                "scope_id": trigger.scope_id,
                "matched_rule": matched_rule,
                "proposed_scope": scope_summary,
                "policy_version": policy.version,
            })
            return verdict, AssessmentResult(False, True, matched_rule, "observe_mode_shadow_logged", True, True, scope_summary), None

        # EvalMode.AUTO
        silent = matched_rule in policy.silent_speculative_rules
        mandate = Mandate(
            policy_version=policy.version,
            admission_level=GateVerdict.INFERRED_CANDIDATE,
            trigger_sender_id=trigger.sender_id,
            scope_id=trigger.scope_id,
            matched_rule=matched_rule,
            approved_scope_summary=scope_summary,
            silent_speculative=silent,
        )
        return verdict, AssessmentResult(True, True, matched_rule, "auto_admitted", True, True, scope_summary), mandate

    @staticmethod
    def reverify_mandate_for_wakeup(mandate: Mandate, current_policy: PolicySnapshot) -> tuple[bool, str]:
        """Re-check a closed Ticket's immutable Mandate against the latest PolicySnapshot before waking."""
        if mandate.trigger_sender_id not in current_policy.allowed_humans:
            return False, "sender_removed_from_allowed_humans"
        if mandate.admission_level == GateVerdict.INFERRED_CANDIDATE:
            if current_policy.eval_mode != EvalMode.AUTO:
                return False, f"eval_mode_changed:{current_policy.eval_mode.value}"
            if mandate.matched_rule not in current_policy.proactive_rules:
                return False, "proactive_rule_disabled"
        return True, "mandate_valid"
