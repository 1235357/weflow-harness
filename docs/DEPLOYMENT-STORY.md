# Did the team get the reply?

[WeFlow Harness](../README.md) · [Recover a saved answer](#saved-answer) · [Run the chat replay](../examples/receipt_replay.py) · [English and Chinese walkthrough](INTERVIEW.zh-CN.md#inbox) · [Read the tests](../tests/test_receipt_replay.py)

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
    E -->|Yes| G{"Simulated sender reports sent?"}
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

## One error, two different moments

A teammate asks for the pickup time. You want the answer to appear under the original question, so you give the sender a quote. Python raises `TypeError`. Is it safe to drop the quote and call the sender again?

An older sender rejects the extra argument before its code runs. A newer sender accepts the request, records it and then trips over a missing response body. Both paths raise the same error. Only one has already taken the request.

Run the [small reproduction](../examples/quoted_reply.py) from a checkout of `main`. It uses two Python functions and a list. There is no network client.

```sh
python3 -I -S examples/quoted_reply.py
```

| Adapter | What the caller does | Entries in the adapter | Lookups |
| --- | --- | --- | --- |
| Older | Drop the quote and retry on error | 1 | 0 |
| Older | Check the arguments first | 1 | 0 |
| Newer | Drop the quote and retry on error | 2 | 0 |
| Newer | Check first, then look up the failed attempt | 1 | 1 |

Look at `current_naive.entries`. The first entry has the quote. The second has lost it. Both carry the same ID. In `current_checked_unknown`, the caller checks the original ID and leaves the result open. A matching send record in `current_checked_sent` changes the outcome without another attempt.

This example recreates a failure found while testing Grass with a fake sender. Two entries tell us the program entered the adapter twice. The experiment cannot tell us how many messages a real person received.

<a id="saved-answer"></a>

## The notice changed while the customer was offline

[Switch between the saved reply and a fresh search](https://1235357.github.io/weflow-harness/pickup.html) or run `python3 -I -B -S examples/pickup_replay.py` from `main`. The page displays the five-step example’s four outcomes after the edit. The build runs the example locally with synthetic data.

Suppose a customer asks about parcel pickup. The notice says Thursday. The server saves that answer under `desk-1`, but the connection drops before the customer sees it. A minute later the depot moves pickup to Friday.

The person taking over the case has two good reasons to ask about pickup. **What answer did the system prepare earlier?** Look up `desk-1`. **When should the customer come in now?** Submit the question under a fresh ID. A new search alone would hide the reason the customer might show up on Thursday.

In the [Linux service](../deploy/host.py), `submit` posts to `/v1/inbox`. The [inbox](../deploy/inbox.py) records the request ID, a digest of the exact question and a `pending` state in SQLite before the search begins. The result includes the answer and its citations. The lookup route, `GET /v1/inbox/desk-1`, reads that record without invoking the search function. The ordinary `ask` command uses a separate route and creates no inbox receipt.

| Action | What comes back | New searches |
| --- | --- | ---: |
| Submit `desk-1` with `pickup` while the notice says Thursday | `200 ready` · Thursday | 1 |
| Replace the notice at the same path with Friday, then look up `desk-1` | `200 ready` · Thursday | 0 |
| Submit `desk-1` with `pickup` again | The same answer and citations | 0 |
| Try to reuse `desk-1` for `hours` | `409 conflict` | 0 |
| Submit `desk-2` with `pickup` | `200 ready` · Friday | 1 |

<details>
<summary>Run the five steps in a temporary directory</summary>

Run this block from the repository root in a Unix shell with Python 3.10+ and SQLite FTS5. The code calls the same search and receipt functions as the service. It creates an isolated index and inbox, reopens the inbox after the edit and counts every call to the search function. It needs no running server, token, model or messaging account.

```sh
python3 -I -B -S - <<'PY'
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path.cwd()))
from deploy.host import answer, ingest, make_proxy, question
from deploy.inbox import Inbox

with TemporaryDirectory() as folder:
    root = Path(folder)
    notice = root / "pickup.txt"
    calls = []

    def update(day):
        text = f"Parcel pickup starts on {day}."
        notice.write_text(text, encoding="utf8")
        ingest(root, notice, text)

    def search(text):
        calls.append(text)
        return answer(make_proxy(root), question(text))

    update("Thursday")
    original = {"request_id": "desk-1", "question": "pickup"}
    first = Inbox(root).submit(original, search)
    update("Friday")
    box = Inbox(root)
    saved = box.lookup("desk-1")
    repeat = box.submit(original, search)
    conflict = box.submit({**original, "question": "hours"}, search)
    fresh = box.submit({**original, "request_id": "desk-2"}, search)
    assert saved == repeat == first
    assert "Thursday" in first[1]["answer"] and "Friday" in fresh[1]["answer"]
    assert conflict[0] == 409 and calls == ["pickup", "pickup"]
    for code, row in (first, saved, repeat, conflict, fresh):
        print(row["request_id"], code, row["state"], row.get("answer", ""))
    print("Search calls", len(calls))
PY
```

The output ends with `Search calls 2`. Open [the integration test](../tests/test_durable_inbox.py) to see the corresponding HTTP checks. It uses a temporary home, a loopback listener and a service restart. With pytest installed, run `python3 -m pytest -q tests/test_durable_inbox.py`.

</details>

A timeout also leaves room for a less convenient outcome. The worker might stop after it claims the ID and before it saves an answer. The next lookup can still say `202 pending` after a restart. A caught failure can leave `502 unconfirmed`. Neither state starts another search. Within the single account, check the original operation before deciding whether new work is appropriate. A missing ID returns `404 unknown`. An answer withheld for lack of evidence has its own state, `withheld`.

The recovery window starts when the request is created. Once 24 hours have elapsed, the next inbox lookup or submission clears expired reply data and retains the ID and question digest. A lookup then returns `410 expired`. A late repeat of the same question under that ID cannot silently create a new answer.

This is the same design choice behind the chat example, with different evidence. The local inbox can tell me what answer the server saved. The chat replay asks whether a sender recorded a specific message to a specific room. A saved answer alone leaves that question open.

## The same question for a scheduled post

The `publication` section runs a separate experiment against the public [distribution registry](../weflow/distribution/growth_registry.py). It creates a temporary SQLite database and marks a test account's platform ready for the demo project. With approval supplied and quota available, the registry creates one local job.

| What the caller supplies | What SQLite records |
| --- | --- |
| A request to schedule | `SCHEDULED` |
| A timeout with no remote post ID | `AMBIGUOUS_MANUAL_CHECK` |
| A made-up post ID for the same job | `PUBLISHED` |

The last value comes entirely from the ID we supplied. The registry never asks a platform whether the post exists. In a real handoff, verify the post on the destination account before recording that ID. If the evidence is missing, keep the original job available for review.

To run the checks with pytest installed, use `python -m pytest -q tests/test_receipt_replay.py`. The tests block network connections during the replay and compare the decisions with the observed results. The temporary database is removed when the example finishes.
