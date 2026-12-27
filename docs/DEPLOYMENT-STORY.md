# Did the team get the reply?

[WeFlow Harness](../README.md) · [Run the replay](../examples/receipt_replay.py) · [Read the tests](../tests/test_receipt_replay.py)

A teammate asks whether a report is ready. The assistant prepares the answer and hands it to a queue. The connection drops. A second send could put the same reply in the room twice. What would you check before trying again?

**Grass is a private deployment of the WeFlow Harness approach.** I designed the workflow around the decision a person has to make after an interruption. I worked with coding agents on the implementation and the checks. This example brings that decision into the public repository with invented rooms and receipts. It runs locally without a messaging account, model, or private service.

## Follow one reply

From the repository root, use Python 3.10 or later.

```sh
python examples/receipt_replay.py
```

Read the `chat` section first. The example gives the [report dispatcher](../weflow/orchestration/agent_report_dispatcher.py) a rule that permits only the blue room. A request from the green room stops before the assistant drafts a reply. The same request in the blue room reaches a simulated sender. That sender saves the dispatcher's identifier alongside a short transport identifier, `r1`.

```mermaid
flowchart TD
    A["Is the report ready?"] --> B{"Room allowed?"}
    B -->|Green| C["Stop before drafting"]
    B -->|Blue| D["Queue one reply · r1"]
    D --> E{"Receipt for this ID, room and text?"}
    E -->|No| F["Leave r1 unresolved"]
    E -->|Yes| G{"Real send recorded?"}
    G -->|Unknown or preview| F
    G -->|Sent| H["Send recorded · readership unknown"]
```

Here is the surprising part. The dispatcher returns `delivered: true` as soon as the sender reports `queued`. At that point the entire queue is a Python list with one entry. No message has left the machine.

## Change one detail

The replay keeps that single entry fixed and gives the example's `assess` function six possible observations. Compare the last row with each of the others. The text in the original is “The report is ready.”

| What changed | Status | Decision | What it tells us |
| --- | --- | --- | --- |
| Acknowledgement lost | `unknown` | `unconfirmed` | Check the original attempt before retrying. |
| Request became `r2` | `sent` | `mismatch` | This receipt belongs to a different attempt. |
| Room became green | `sent` | `mismatch` | The destination changed. |
| Body says “pending” | `sent` | `mismatch` | The reply changed. |
| Preview flag is on | `sent` | `simulation` | A rehearsal produced this receipt. |
| Everything matches | `sent` | `send_recorded` | The simulated sender recorded this reply. |

The comparison lives in [the example](../examples/receipt_replay.py). It assumes a trusted source and typed inputs. For a real integration, authenticate the sender of the receipt, save the original attempt durably and check the destination and body against that record after a restart. To claim that someone read the answer, you would also need evidence from the recipient.

## The same question for a scheduled post

The `publication` section runs a separate experiment against the public [distribution registry](../weflow/distribution/growth_registry.py). It creates a temporary SQLite database and marks a test account's platform ready for the demo project. With approval supplied and quota available, the registry creates one local job.

| What the caller supplies | What SQLite records |
| --- | --- |
| A request to schedule | `SCHEDULED` |
| A timeout with no remote post ID | `AMBIGUOUS_MANUAL_CHECK` |
| A made-up post ID for the same job | `PUBLISHED` |

The last value comes entirely from the ID we supplied. The registry never asks a platform whether the post exists. In a real handoff, verify the post on the destination account before recording that ID. If the evidence is missing, keep the original job available for review.

To run the checks with pytest installed, use `python -m pytest -q tests/test_receipt_replay.py`. The tests block network connections during the replay and compare the decisions with the observed results. The temporary database is removed when the example finishes.
