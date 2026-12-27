# Accept structured messages from a Linux chat adapter

A reviewer asks for the last verified cut. The reader restarts, sees the question again and also sees “Include the review date.” Which message needs work?

[Ingress](../weflow/wechat/ingress.py) stores group text in a local SQLite inbox. Its input begins **after a trusted adapter has verified the account, room, sender and channel message ID**. It does not log in, read a desktop, verify a provider signature, run a worker or send a reply. It uses the Python standard library.

## Run a restart in a temporary directory

Use Python 3.10 or later from the repository root.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from weflow.wechat.ingress import Ingress, Message, Room

room = Room("demo", "blue", "assistant", internal=True, worker_id="editor")
scope = (room.account_id, room.room_id)
question = Message(*scope, "original", "reviewer", "Find the last verified cut.", "assistant")
change = Message(*scope, "update", "reviewer", "Include the review date.", "assistant")

with TemporaryDirectory() as tmp:
    path = Path(tmp) / "inbox.sqlite3"
    inbox = Ingress(path, [room])
    receipt = inbox.ingest(question)
    restarted = Ingress(path, [room])
    view = restarted.observe(*scope, [question, change])
    assert view.anchor_id == "original"
    assert view.receipts[0].duplicate
    assert view.receipts[0].event_id == receipt.event_id
    assert [e.message for e in restarted.pending(*scope)] == [question, change]
    assert restarted.quote_target(*scope, [question, change], message_id="original") == question
```

Both questions remain pending. The reader recognized the first one without adding a second copy. It cannot know whether another program handled it.

## Connect a trusted source

Create an `Ingress` with a persistent database in a private directory and a list of `Room` objects from local configuration. Keep these rules separate from the incoming payload. Replace the instance when access changes. Stop consumers with stale configuration.

- **Callback.** Convert a verified group text event to `Message(account_id, room_id, message_id, sender_id, text, addressee_id)`. Call `ingest(message)`. Acknowledge the upstream event only after the transaction succeeds. Treat a conflict as an investigation, never as a new message.
- **Screen snapshot.** Pass the complete active room in oldest-first order to `observe(account_id, room_id, visible)`. Every row needs a stable room-unique message ID. An ordinary desktop fingerprint or display name cannot provide that guarantee. Do not manufacture IDs from coordinates or text.
- **Handoff.** Read `pending(account_id, room_id)` and use each `event_id` as the downstream idempotency key. Recheck the sender’s project and tool permissions. Call `ack(account_id, room_id, event_id)` only after durable acceptance. A read does not reserve the event. If acceptance is unclear, look up the original ID before acting again.
- **Quote.** Call `quote_target` with a fresh room snapshot and an exact ID, exact text, or both. It returns one visible message. Missing, duplicate and conflicting matches raise `ValueError`. Confirm that the sending adapter actually applied the quote separately.

Use callbacks as the primary source when available. An unanchored snapshot marks **all visible history** as baseline. Those IDs stay silent even if a delayed callback arrives. Keep independent feeds in separate stores if their ordering cannot be guaranteed. A missing anchor can leave a gap.

## Which private components does this cover?

| Private component | Public behavior and limits |
| --- | --- |
| Event store | A transaction binds the account, room and message ID to the sender, kind, exact text and addressee. An exact replay returns the original receipt. Body changes conflict even after acknowledgement. There is no time-based guess for missing IDs. |
| Linux message poller | The last visible ID already in the inbox anchors the new tail. This implementation requires an anchor on every snapshot. The desktop poller also tracks changes between live scans. |
| Native quote picker | The public selector requires an exact match and rejects a mixed-room snapshot. It skips native window geometry, shortened previews, menu actions and keyboard input. |
| Conversation policy | Self-echoes, absent addressees and messages for other people stay silent. A configured worker can be addressed only in an internal room. An external room can still address its assistant. Routing confers no execution privileges. |
| System notice filter | Mark a verified banner with `kind="notice"`. Its sender can be `None`. Chinese and English invitation, recall, rename and privacy phrases also suppress text before routing. This conservative fallback may suppress a human discussing those phrases. |

SQLite keeps IDs, decisions and payload digests after acknowledgement. Only pending events retain the sender, addressee and text columns. Clearing columns does not securely erase old pages or backups. Protect the database and apply a retention policy that covers the replay period.

Run [the offline tests](../tests/test_ingress.py) with `python -m pytest -q tests/test_ingress.py`. For the next step, [follow a task through review and a lost reply](TEAM-ARCHITECTURE.md). The examples run independently.
