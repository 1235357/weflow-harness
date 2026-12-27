# Should Grass send the same reply again?

The team asked for the last verified video cut. The worker found v2, a reviewer
approved the reply, and the connection dropped. The sender might have stopped
before it touched the editor. It might also have sent the message and lost the
acknowledgement. Only the first case permits an automatic retry.

The [SQLite outbox](../weflow/orchestration/outbox.py) carries over the Grass
report queue, its retry schedule and the read-only check for a blocked paste.
The public port has no default recipients, mentions, account, background job or
network transport. Its source label defaults to `local`. The caller supplies
the room, any fallback rooms and a dispatch callback.

## Reproduce the interruption

From the repository root, run this example with Python 3.10 or later. It uses a
temporary file and an in-memory callback. No message leaves the process.

```python
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from weflow.orchestration.outbox import ProactiveOutboxStore

def disconnected(row):
    raise TimeoutError("the sender stopped responding")

with TemporaryDirectory() as folder:
    path = Path(folder) / "queue.db"
    with closing(ProactiveOutboxStore(path, clock=lambda: 1000)) as queue:
        item = queue.enqueue(chat="blue", body="Demo cut v2. Reference: sample-02.",
                             idempotency_key="blue-cut-update")
        oid = item["outbox_id"]
        print(queue.drain_due(disconnected)["failed"])  # 1
        original = queue.get_item(oid)["request_id"]
    with closing(ProactiveOutboxStore(path, clock=lambda: 9000)) as queue:
        held = queue.requeue_failed(oid)
        print(held["status"], held["request_id"] == original)  # failed True
        print(queue.drain_due(disconnected)["drained"])  # 0
```

Change only the callback body to
`return {"delivery": {"status": "deferred", "error": "gateway_503"}}`.
The first drain now reports zero failures. The item stays pending, and the
second drain can claim it after the delay. The code relies on the adapter
knowing that the first attempt stopped before sending.

## What the queue does

| Evidence at the time of the call | Decision |
| --- | --- |
| The readiness probe says no or raises an exception. | Skip the whole batch before claiming an item. The attempt count and due time stay unchanged. |
| The adapter reports a known pre-send block because an operator has control, the input contains a draft or a window guard fired. | Restore the previous attempt count, schedule the next check and stop this batch. |
| A temporary failure explicitly establishes that no send started. | Spend one attempt and apply backoff. Once the budget runs out, mark the item `failed`. |
| Policy suppresses a report, the request conflicts or the destination is disallowed. | Stop automatic retries. The host must check policy again before any manual retry. |
| The callback raises, returns no usable result, reports a partial send, or loses its acknowledgement. | Keep the attempt ID and mark the failure for manual review. An incomplete send takes precedence over a draft pause. |
| The process stops after claiming a row and before committing the outcome. | On reopen, move `sending` to `failed` with a restart marker. Preserve the same attempt ID. |
| A trusted callback confirms a completed send. | Store `sent`, destination, time and the counts the adapter supplies. A read by a person requires separate evidence. |

The default budget is eight attempts. Backoff starts at 30 seconds, then 60,
180, 300, 600, 1,200 and 1,800. Larger budgets use at most 3,600 seconds per
delay. A caller schedules each `drain_due` call. A paused item can wait beyond
the usual retry window because the pause restores its budget.

**Use one store owner per database.** Opening the store treats every
`sending` row as interrupted. A second live owner could misclassify ongoing
work. The queue commits the attempt before invoking the callback. This leaves
a recoverable record if the process dies, even when the remote outcome is
unknown.

## Investigate a held attempt

1. Read `get_item(outbox_id)`. Match its `request_id` against the original
   sender's record. Check the room, exact body, send mode and any chunk counts.
   The worker task ID identifies work. The transport attempt ID identifies
   a specific send.
2. For `dispatch_uncertain_manual_check` or
   `process_restarted_while_sending_manual_check`, preserve the evidence.
   `cancel` and `requeue_failed` leave the row intact. Re-enqueuing the same
   key returns it. A new key could duplicate a real send.
3. Record the investigation with the operator. The library has no automatic
   resolution for an ambiguous send. If the evidence is missing, leave the
   outcome unknown. For an ordinary confirmed pre-send failure, an authorized
   operator can correct the cause and call `requeue_failed`.

Use a unique idempotency key for each intended message, scoped by project and
room. The store returns the first non-cancelled row for a repeated key without
comparing the new body. A cancelled key can be reused. Protect the database
as private application data because it holds the complete messages.

## Preserve a draft

`matches_blocked_paste(path, chat, draft)` reads a separate gateway history
in SQLite read-only mode. It checks the last relevant record in the same
room, skipping in-flight rows, simulations and known holds that left the
editor untouched. A match requires a recent blocked paste, a draft of at least
16 characters and the first chunk of the recorded text. The comparison allows
platform line endings and mention spacing. Only a reported paste readback
mismatch enables the additional whitespace and unprefixed-text checks.

An edited draft, a later completed send or a missing history leaves the check
false. A match is evidence for inspection. The public code never clears an
editor, changes a draft or grants permission to send.

## How this fits the team replay

The [team workflow](../weflow/orchestration/team_workflow.py) keeps its own
`team_queue` in the same transaction as review. Its local replay does not
drain this separate outbox. The [dispatcher](../weflow/orchestration/agent_report_dispatcher.py)
can return `delivered=True` for a queued draft. Passing that summary straight
to the outbox would incorrectly count a send. The low-level callback contract
trusts a bare `delivered=True` from the adapter.

For a single unmodified message, the public helper `receipt_result(row, receipt)`
checks a trusted [receipt](../weflow/orchestration/receipts.py) against
`row["attempt_request_id"]`, the primary room and the exact body. A mismatched
room, changed text, preview or missing confirmation goes to review. A host
that connects the systems must authorize each destination, preserve the
mapping between the workflow request and transport attempt, authenticate the
receipt, and account for every chunk of any split message. The port supplies
no real account or automatic bridge.

Run the [offline checks](../tests/test_outbox_port.py) with
`python -m pytest -q tests/test_outbox_port.py`.
