"""Compare typed send observations with the exact queued attempt."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Attempt:
    request_id: str
    room: str
    body: str


@dataclass(frozen=True)
class Receipt:
    attempt: Attempt
    status: str
    dry_run: bool = False


def assess(expected: Attempt, receipt: Receipt) -> str:
    """Illustrative adapter contract for already authenticated, typed receipts."""
    if receipt.attempt != expected:
        return "mismatch"
    if receipt.dry_run or receipt.status == "dry_run":
        return "simulation"
    if receipt.status == "sent":
        return "send_recorded"
    return "unconfirmed"
