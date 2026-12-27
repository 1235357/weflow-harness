# Six messages, one approval

[Change one reply](https://1235357.github.io/weflow-harness/reconnect.html) · [中文走读](GRASS-FORGE.zh-CN.md#reconnect) · [Source map](RUNTIME-MAP.md) · [Back to WeFlow Harness](../README.md)

Imagine opening a project chat after an outage. The team has left six messages. Two ask “Ready yet?” and two start with “Please confirm”. How many jobs should go to the editor?

Start with the [recorded example](../weflow/orchestration/reconnect_trace.py). The desk has seen an earlier outbound “Ready yet?” in this room. M3 repeats it. M4 contains the same words **and quotes the assistant**. Dropping every repeated phrase would hide a person's follow-up. Passing every copy back to the assistant could keep it talking to itself.

In this run, the desk holds M3 as a possible echo and keeps the short quote in M4. It sets M1 aside because the request is 35 minutes old. M2 is a room notice. That leaves M4, M5 and M6. If a later reply in this room points to M5, only M4 and M6 go to review. Change just that reply's target to M6 and the editor sees M4 and M5.

<picture>
  <source media="(max-width: 760px)" srcset="figures/reconnect-mobile.svg">
  <img src="figures/reconnect.svg" alt="Four runs. A reply to M5 leaves M4 and M6. Answering M6 leaves M4 and M5. A reply in a different room removes neither. External requests open no case.">
</picture>

[Edit in draw.io](figures/reconnect.drawio) · [Excalidraw](figures/reconnect.excalidraw) · [Mobile](figures/reconnect-mobile.svg) · [Render from the results](../scripts/draw_reconnect.py)

## Run all four cases without an account

At the repository root, use Python 3.10 or later with SQLite. No model or cloud account is needed.

```sh
python3 -I -B -S examples/reconnect.py
```

Each run opens a separate temporary directory, writes a sender observation, processes one batch, then creates a second service instance with its clock advanced by one hour. Compare `case_id`, `after_id`, `replayed` and `count`. The last field counts cases in that scenario's database after the retry. In the external scenario both IDs are null. Only the zero count tells you that nothing entered the queue.

The [public page](https://1235357.github.io/weflow-harness/reconnect.html) displays those observations at build time. An installed service generates the same sample at startup and serves it at `/reconnect`. Neither view exposes your operator ledger. The code below uses that ledger.

## Follow a real local transaction

After [installing on Linux](../DEPLOY.md), run this from the checkout. It writes a **synthetic case to your own local database**. Keep the input until the case is confirmed. Pass the same file to retry the same window. Each new run of the whole block creates a new example.

```sh
set -eu
window=$(mktemp)
python3 -I -B -S - > "$window" <<'PY'
import json, time, uuid
now = int(time.time())
prefix = uuid.uuid4().hex
a, b = prefix + "-titles", prefix + "-date"
print(json.dumps({
    "action": "catch_up", "room": "internal", "batch_id": prefix,
    "messages": [
        {"message_id": a, "at": now - 60, "text": "Check the titles."},
        {"message_id": b, "at": now - 30, "text": "Check the review date."}
    ],
    "answers": [
        {"room": "internal", "reply_to": a, "at": now - 10, "status": "sent"}
    ]
}))
PY
printf 'Retry file %s\n' "$window"
python3 -I deploy/host.py team < "$window"
python3 -I deploy/host.py team < "$window"
```

Read the first response from the top. The titles row gets `already_answered`. The date row gets `included`. Its ID becomes `anchor_id`, the original message associated with the combined brief. The second response has `replayed: true` and the same case ID. If someone approved the case between requests, you get its **current** state. A pending case leaves the editor's work untouched.

## What survives a crash?

```mermaid
sequenceDiagram
    participant Adapter
    participant Intake as team-events.db
    participant Cases as team-cases.db
    Adapter->>Intake: Room, batch ID, ordered messages and replies
    Intake->>Intake: Validate, decide, reserve message IDs, save plan
    Intake-->>Adapter: Selected IDs and last included message
    Note over Intake,Cases: A process can stop between these commits
    Adapter->>Cases: Open or find the case using its anchor
    Cases-->>Adapter: Current state and case ID
    Adapter->>Intake: Retry with the unchanged input
    Intake-->>Adapter: Original decisions
    Adapter->>Cases: Same room, sender, anchor and text
    Cases-->>Adapter: Same case
```

[ReconnectInbox.plan_batch](../weflow/wechat/reconnect.py) takes an SQLite write lock before checking prior messages. Its first transaction saves the batch digest, row decisions and the ordinary message identities. A second window that overlaps the first sees those identities as already used. Once a plan exists, a retry reads that plan even if the messages would now be stale.

[TeamService](../weflow/orchestration/team_service.py) reconstructs the body from the caller's identical payload. [TeamWorkflow](../weflow/orchestration/team_workflow.py) opens or finds the case in a separate transaction and compares its room, sender, anchor and text. If the process stops between commits, **resubmit the original batch**. A different batch ID sees the reserved rows and cannot finish that earlier plan. Save pending input on the adapter side. The intake database alone cannot rebuild the brief.

| Change just one thing | Observation | What to investigate |
| --- | --- | --- |
| Reuse the batch ID with an edited message | Conflict. No replacement case. | Recover the original envelope. Send new work under new IDs. |
| Send the same message through a later window | `already_seen` | Check the first batch and its case. |
| Replace a sent record with a partial send | Question stays open. | A partial send can create an echo without settling a question. |
| Move the answer to another room | The original request stays in the brief. | Compare the room before matching a reply ID. |
| Move the requests to the external room | No case. | Check permission before assigning a worker. |

[Tests](../tests/test_reconnect_inbox.py) inject a fault between commits, race twelve identical calls, change room and time, and check that an invalid row rolls back the transaction. The [Ubuntu service check](../.github/workflows/ci.yml) submits one window, changes installed versions, and submits it again.

## Where the evidence ends

The operator sends one batch for one configured room and one fixture sender. Use 1–30 unique messages ordered by integer Unix seconds. Equal timestamps keep input order. Each message and the combined brief can contain up to 4,096 characters, including separators. The HTTP body limit is 32,768 bytes. Use at most 30 reply records. A request more than 1,800 seconds old is withheld on first intake. Future timestamps are rejected.

A matching answer must name an exact message in the same room, have a **later** timestamp and carry status `sent`. The owner supplies these records. This rule cannot prove the reply was helpful, seen or even authentic. An adapter must verify its own source. A [text match](ECHO.md) is weaker still. It can suppress a genuine repetition.

Grass also has deployment-specific ways to correlate quotes, digests and previous activity. Here the operator supplies structured relationships and the service opens a local approval case. A real chat collector, a remote Forge worker and a production reply transport are separate integrations. The guarantee here concerns local case identity for a retried envelope. It says nothing about how many times a remote side effect occurred.
