# From a chat request to a verifiable video revision

“Can you show me the last cut we reviewed? I want to shorten the opening.”

The latest file in the gallery might already include a different edit. **A fresh render cannot settle which cut the reviewer meant.** The team needs to reopen the reviewed version from the original conversation and attach the change request to it.

The [public replay](../examples/team_workflow.py) uses a fictional catalog in which **v3 is the newest cut and v2 is the latest with a review reference**. It simulates the handoff in SQLite. A real team would still need to check the reference and open the file.

## What the private workflow aims to verify

| Direction | What the team checks |
| --- | --- |
| Chat → Grass | Grass keeps the conversation, sender and original message together. It checks project access before looking up the clip. A forwarded comment supplies context. It cannot authorize work. |
| Grass → Forge | A read-only request asks for the existing result. Forge tracks the project, task and execution attempt. WeFlow supplies reusable rules for [identifying events](../weflow/models.py), [checking senders](../weflow/pipeline/eval_gate.py) and [scoping searches](../weflow/rag/engine.py). |
| Forge → video system | Match the source job, shots, asset and revision in the original production system. Compare the export’s checksum with the checksum recorded at review. Check that the intended viewer can play the file. |
| Forge → Grass → original chat | Report the verified revision, its source and the decision still needed. Recheck the destination before sharing a preview. A link can change and gives no evidence that anyone watched the clip. |

Suppose the review record names v2, but the preview now serves v3. Withhold the link and report the mismatch. Once v2 checks out, the reviewer can say, “Keep the soundtrack and shorten only the opening of v2.”

Record the feedback against v2. The optional submission path requires a verified sender, the original event and a named reviewer’s approval of the project, brief and expected files. Its draft worker handles text. A video edit needs a separate production integration. Preserve v2, link the next revision to the accepted task and verify the new export independently. Public release needs separate approval.

## Recover a lost acknowledgement

From a checkout of `main`, run these examples with Python 3.10 or later.

```sh
python -I -B -S examples/team_workflow.py
python -I -B -S examples/receipt_replay.py
python -I -B -S examples/quoted_reply.py
python -I -B -S examples/reconnect.py
```

1. **Did the worker accept the brief?** In the team replay, follow `internal.events` from `ack_blocked` through `lookup_missing` to `verified`. A worker record already exists. After reopening SQLite, the router recovers the worker’s `task_id` with the original `dispatch_id`. A missing response is a reason to look up that request. Resubmitting could start a second job.
2. **Did the reply leave the queue?** The [dispatcher](../weflow/orchestration/agent_report_dispatcher.py) reports `delivered: true` for a queued draft. A receipt for the wrong room leaves the case at `awaiting_receipt`. The [receipt replay](../examples/receipt_replay.py) checks the reply’s `request_id`, destination, text and send mode. `send_recorded` describes the sender’s observation. Recipient confirmation remains separate.
3. **Can the sender drop a quote and retry?** An adapter can accept the reply before raising `TypeError`. The [quote replay](../examples/quoted_reply.py) shows how retrying enters the adapter twice. Grass checks quote support first and looks up the original attempt on that error.
4. **What if the desk restarts between writes?** The message ledger can remember an entire batch while the case ledger is empty. The [reconnect replay](RECONNECT.md) follows two separate writes and shows why the adapter needs the original input to finish the job.

In the team replay, compare `catalog` with `internal.summary`, then open `follow_up`. The request for the review date points back to the original case through `parent_id`. Its state is `pending_approval`. The previous send receipt covers only the first reply.

The private console lets an operator check an uncertain notice by request ID without resending it. When the operator changes rooms, the report view ignores a late response for the previous selection.

## What survives a restart or a change of room?

After a restart, the Linux reader recovers messages below the last visible message it recognizes. With no match it takes a new baseline. Missing history can therefore leave the intended revision unclear.

A room may permit unsolicited replies while withholding project tools. In personal and external collaboration rooms, mentioning Forge does not trigger the internal shortcut.

Grass excludes isolated turns and turns lacking enterprise access or permission for reuse from team summaries. It filters before limiting the query, so excluded turns cannot crowd out eligible ones. The updater backs up notes, removes stale entries and duplicates, then updates notes by topic. Forge can turn eligible observations into a proposal for review. Forwarded remarks cannot authorize a policy change.

The public [context ledger](../weflow/memory/context_ledger.py) illustrates eligibility and prompt compaction. The [Linux installation](../DEPLOY.md) offers local search and an [inbox](../deploy/inbox.py) for one user. Verifying a real cut still requires the production records, playback and a reviewer’s decision.
