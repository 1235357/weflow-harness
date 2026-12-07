"""DeepSeek Harness Channel Guard: 100-word IM cap, structured send purposes & Speculative Silent Execution."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..models import Ticket, TicketState

_WORD_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_./:-]+")


class ChannelViolation(ValueError):
    """Raised when an outbound message violates IM Channel discipline."""


@dataclass(frozen=True)
class OutboundReceipt:
    ticket_id: str
    channel_type: str  # im | async_pr
    purpose: str       # confirm | deliver | blocked_ask | answer
    word_count: int
    text: str
    trigger_id: str = ""


class ChannelGuard:
    """Enforces DeepSeek `dsh-superagent` Channel attention discipline."""

    def __init__(self, im_word_limit: int = 100):
        self.im_word_limit = im_word_limit
        self.sent_receipts: list[OutboundReceipt] = []

    @staticmethod
    def count_words(text: str) -> int:
        return len(_WORD_RE.findall(text or ""))

    def send(
        self,
        ticket: Ticket,
        *,
        channel_type: str,
        purpose: str,
        text: str,
        trigger_id: str = "",
    ) -> OutboundReceipt:
        if purpose not in ("confirm", "deliver", "blocked_ask", "answer"):
            raise ChannelViolation(f"Illegal outbound purpose: {purpose!r} (no intermediate progress spam)")

        # Speculative Silent Execution: suppress confirm receipt until verified deliverable exists
        if purpose == "confirm" and ticket.mandate.silent_speculative:
            raise ChannelViolation("Speculative silent ticket must not send confirm receipt before verification")
        if purpose == "confirm" and ticket.confirm_sent:
            raise ChannelViolation("Ticket already sent confirm receipt (max 1 per ticket)")

        # State gating: deliver allowed only when ticket is READY or CLOSED
        if purpose == "deliver" and ticket.state not in (TicketState.READY, TicketState.CLOSED):
            raise ChannelViolation(f"Cannot deliver while ticket is {ticket.state.value}")

        if purpose == "blocked_ask" and ticket.state != TicketState.BLOCKED:
            raise ChannelViolation("blocked_ask requires ticket.state == BLOCKED")

        if purpose == "answer" and not trigger_id:
            raise ChannelViolation("Direct answer must bind original trigger_id (1 question -> 1 answer)")

        cleaned = (text or "").strip()
        wc = self.count_words(cleaned)
        if channel_type == "im":
            if wc > self.im_word_limit:
                raise ChannelViolation(
                    f"IM message exceeds {self.im_word_limit}-word cap (got {wc} words); rewrite concisely"
                )
            if "；" in cleaned or ";" in cleaned:
                raise ChannelViolation("IM channel forbids semicolon-stuffed compound sentences")

        if purpose == "confirm":
            ticket.confirm_sent = True

        receipt = OutboundReceipt(
            ticket_id=ticket.ticket_id,
            channel_type=channel_type,
            purpose=purpose,
            word_count=wc,
            text=cleaned,
            trigger_id=trigger_id,
        )
        self.sent_receipts.append(receipt)
        return receipt
