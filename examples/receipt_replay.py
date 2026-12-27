"""Run from a source checkout with Python 3.10+. Synthetic data, no network."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from weflow.distribution.growth_registry import GrowthDistributionRegistry
from weflow.orchestration.agent_report_dispatcher import AgentReportDispatcher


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


def chat_replay() -> dict:
    """Use the real dispatcher with a local permission rule and an in-memory queue."""
    queue = []
    drafts = []

    def draft(*, target_chat, title, directive):
        drafts.append(target_chat)
        return {"ok": True, "body": "The report is ready."}

    def enqueue(*, chat, text, client_request_id):
        # The simulated transport issues its own short ID for the example.
        queue.append((client_request_id, Attempt(f"r{len(queue) + 1}", chat, text)))
        return {"status": "queued"}

    dispatcher = AgentReportDispatcher(draft, enqueue, acl_checker=lambda room: room == "blue")
    denied = dispatcher.dispatch(chat_id="green", directive="Is the report ready?")
    accepted = dispatcher.dispatch(chat_id="blue", directive="Is the report ready?",
                                   schedule_id="weekly", scheduled_for=100)
    [(dispatcher_id, original)] = queue
    if dispatcher_id != accepted["request_id"]:
        raise ValueError("Queue entry belongs to another dispatch")

    # Alternative observations of the same attempt. No case invokes the sender again.
    sent = Receipt(original, "sent")
    cases = {
        "timeout": Receipt(original, "unknown"),
        "other_request": replace(sent, attempt=replace(original, request_id="r2")),
        "other_room": replace(sent, attempt=replace(original, room="green")),
        "edited_body": replace(sent, attempt=replace(original, body="The report is pending.")),
        "preview": replace(sent, dry_run=True),
        "match": sent,
    }
    return {
        "denied": denied["reason"],
        "drafted_for": drafts,
        "queue_entries": len(queue),
        "dispatcher_delivered": accepted["delivered"],
        "attempt": asdict(original),
        "observations": {
            name: {**asdict(receipt), "decision": assess(original, receipt)}
            for name, receipt in cases.items()
        },
    }


def publication_replay() -> dict:
    """A separate example of a public post job, independent of the chat queue."""
    with TemporaryDirectory(prefix="weflow-receipts-") as tmp:
        registry = GrowthDistributionRegistry(Path(tmp) / "jobs.sqlite3")
        # Mark the fixture ready in this temporary database only.
        registry.set_readiness("demo", "25", "PRODUCTION_READY")
        job = registry.schedule_or_fail_closed("demo", "25", "demo-account", approved=True)
        missing = registry.reconcile_ambiguous_timeout("demo", job["job_id"])
        supplied = registry.reconcile_ambiguous_timeout(
            "demo", job["job_id"], remote_post_id="synthetic-post"
        )
        return {"scheduled": job["status"], "no_post_id": missing["status"],
                "supplied_post_id": supplied["status"]}


def replay() -> dict:
    return {"chat": chat_replay(), "publication": publication_replay()}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
