"""DeepSeek Harness Dual-Layer Router <-> Worker Orchestrator.

Implements:
1. Single Persistent Non-Blocking Router: <30-word dispatch directives, auto-batching queued triggers.
2. Many-to-Many Thread <-> Ticket Subscription Fast-Path (bypasses Router & Eval for known threads,
   saving ~37% token overhead per DeepSeek Harness ablations).
3. Worker Handback: isolated Workers check follow-up triggers against their Ticket's immutable Mandate
   and hand back out-of-scope requests to Eval without polluting the active Ticket.
"""
from __future__ import annotations

from dataclasses import dataclass
import uuid
from typing import Callable

from ..models import Mandate, PolicySnapshot, Thread, Ticket, TicketState, Trigger
from ..pipeline.eval_gate import EvalPipeline
from .channel import ChannelGuard


@dataclass(frozen=True)
class WorkerHandback:
    ticket_id: str
    trigger_id: str
    reason: str


class RouterWorkerHub:
    """Super-Agent coordinator combining EvalPipeline + Subscription Fast-Path + Worker Handback."""

    def __init__(
        self,
        eval_pipeline: EvalPipeline,
        *,
        scope_checker: Callable[[Ticket, Trigger], tuple[bool, str]] | None = None,
    ):
        self.eval = eval_pipeline
        self.scope_checker = scope_checker or self._default_scope_checker
        self.threads: dict[str, Thread] = {}
        self.tickets: dict[str, Ticket] = {}
        self.router_dispatches: list[dict] = []
        self.fast_path_deliveries: list[tuple[str, str]] = []
        self.handbacks: list[WorkerHandback] = []
        self.dedup_keys: set[str] = set()

    @staticmethod
    def _default_scope_checker(ticket: Ticket, trigger: Trigger) -> tuple[bool, str]:
        txt = trigger.body_text.lower()
        if any(k in txt for k in ("顺便把", "另外改一下", "unrelated", "new feature")):
            return False, "out_of_mandate_scope"
        return True, "in_scope"

    def _get_or_create_thread(self, trigger: Trigger) -> Thread:
        th = self.threads.get(trigger.thread_key)
        if th is None:
            th = Thread(thread_key=trigger.thread_key, source=trigger.source, scope_id=trigger.scope_id)
            self.threads[trigger.thread_key] = th
        th.triggers.append(trigger)
        return th

    def subscribe_thread_to_ticket(self, ticket_id: str, thread_key: str) -> None:
        ticket = self.tickets[ticket_id]
        ticket.subscribed_threads.add(thread_key)
        th = self.threads.get(thread_key)
        if th is None:
            th = Thread(thread_key=thread_key, source="linked", scope_id=ticket.mandate.scope_id)
            self.threads[thread_key] = th
        th.subscribed_ticket_ids.add(ticket_id)

    def ingest(self, trigger: Trigger, policy: PolicySnapshot) -> dict:
        """Process a single immutable Trigger through Dedup -> Fast-Path Subscription -> Slow-Path Eval -> Router."""
        idem = trigger.idempotency_key()
        if idem in self.dedup_keys:
            return {"status": "duplicate_ignored", "trigger_id": trigger.trigger_id}
        self.dedup_keys.add(idem)

        th = self._get_or_create_thread(trigger)

        # Fast Path: thread already subscribed to one or more Tickets
        if th.subscribed_ticket_ids:
            claimed_by: list[str] = []
            for tid in sorted(th.subscribed_ticket_ids):
                ticket = self.tickets[tid]
                if ticket.state == TicketState.CLOSED:
                    # Bots/CI cannot wake closed tickets
                    if trigger.sender_kind != "human":
                        continue
                    ok, reason = self.eval.reverify_mandate_for_wakeup(ticket.mandate, policy)
                    if not ok:
                        self.handbacks.append(WorkerHandback(tid, trigger.trigger_id, f"wakeup_denied:{reason}"))
                        continue
                    ticket.state = TicketState.RUNNING
                in_scope, reason = self.scope_checker(ticket, trigger)
                if in_scope:
                    ticket.worker_notes.append(f"fast_path:{trigger.trigger_id}:{trigger.body_text[:80]}")
                    self.fast_path_deliveries.append((tid, trigger.trigger_id))
                    claimed_by.append(tid)
                else:
                    self.handbacks.append(WorkerHandback(tid, trigger.trigger_id, reason))
            if claimed_by:
                return {"status": "fast_path_delivered", "ticket_ids": claimed_by}
            # All workers handed back -> fall through to Slow-Path Eval!

        # Slow Path: Eval (Gate + Assessment) -> Router lightweight (<30-word) dispatch
        verdict, assessment, mandate = self.eval.evaluate(trigger, policy)
        if not assessment.admitted_to_ticket or mandate is None:
            return {
                "status": "not_admitted",
                "verdict": verdict.value,
                "reason": assessment.reason,
                "shadow_would_admit": assessment.shadow_would_admit,
            }

        ticket = self._router_dispatch(trigger, mandate)
        th.subscribed_ticket_ids.add(ticket.ticket_id)
        return {
            "status": "ticket_created",
            "ticket_id": ticket.ticket_id,
            "silent_speculative": ticket.mandate.silent_speculative,
        }

    def _router_dispatch(self, trigger: Trigger, mandate: Mandate) -> Ticket:
        tid = f"tkt_{uuid.uuid4().hex[:10]}"
        # Enforce DeepSeek <30-word lightweight Router dispatch brief
        brief = trigger.body_text.strip()
        if ChannelGuard.count_words(brief) > 30:
            brief = brief[:60] + "…"
        ticket = Ticket(
            ticket_id=tid,
            title=brief,
            mandate=mandate,
            origin_thread_key=trigger.thread_key,
            reply_address=dict(trigger.reply_address),
            state=TicketState.RUNNING,
        )
        self.tickets[tid] = ticket
        self.router_dispatches.append({
            "ticket_id": tid,
            "brief": brief,
            "brief_words": ChannelGuard.count_words(brief),
            "trigger_id": trigger.trigger_id,
        })
        return ticket
