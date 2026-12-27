# Is the assistant reading its own reply?

The assistant posts “The reviewed cut uses the original soundtrack.” A chat reader sees the same words again, followed by a citation. A reviewer also quotes that answer and asks “Can we shorten the opening?” Only the second message needs attention.

[EchoIngress](../weflow/wechat/echo.py) extends [Ingress](INGRESS.md) with an optional text heuristic and a bounded search through earlier snapshots. It accepts structured observations from a trusted adapter. It never opens the chat, scrolls, calls a model or sends a message.

## Replay a restart

Run this Python 3.10+ example at the repository root. Each page lists messages from oldest to newest. Supply the newest **page** first.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from weflow.wechat.echo import EchoIngress
from weflow.wechat.ingress import Message, Room

scope = ("demo", "blue")
rooms = [Room(*scope, "assistant")]
body = "The reviewed cut uses the original soundtrack."

def bubble(mid, text):
    return Message(*scope, mid, "member", text, "assistant")

old = bubble("original", "Which cut did you review?")
echo = bubble("copy", body + "\nQuote Member's message: Which cut did you review?")
reply = bubble("edit", "Can we shorten the opening?\nQuote Assistant's message: " + body)

with TemporaryDirectory() as tmp:
    path = Path(tmp) / "sample.sqlite3"
    inbox = EchoIngress(path, rooms)
    inbox.observe(*scope, [old])
    inbox.record_outbound(*scope, "draft", body, "sent")

    reopened = EchoIngress(path, rooms)
    result = reopened.catch_up(*scope, [[reply], [old, echo]])
    assert result.anchor_id == "original"
    assert result.receipts[0].decision == "outbound_echo_candidate"
    assert [event.message for event in reopened.pending(*scope)] == [reply]
```

The sample labels both visible bubbles with the same synthetic sender to isolate what the **text alone** can establish. A match is a reason to withhold a possible loop. It cannot establish authorship or delivery.

## How the match works

Mirror the sender’s trusted observations with `record_outbound(account_id, room_id, request_id, text, status)`, including sends that bypass the normal reply queue. Keep the original request ID and exact body across updates. A matching replay cannot renew an expired observation.

- The Linux gateway’s outbound comparison considers the latest 200 eligible records in a two-hour window. The public version also binds the account. Only `sending` and `sent` qualify. A queued draft or preview cannot suppress a message.
- Both paths remove a trailing English or Chinese quote citation, strip a trailing `...More` or `…更多`, remove whitespace and lowercase the text. A different opening survives when someone quotes the assistant.
- A single character never matches. Shorter bodies require equality. If both normalized bodies have at least 24 characters, compare their first 28 characters or the entire shorter body if shorter than 28. This can catch a clipped bubble. **Two people can also write different sentences with that same opening.**

Use plain `Ingress` if trusted sender IDs alone are sufficient. With `EchoIngress`, the heuristic runs inside the transaction for new callbacks, live snapshots and recovered history. A suspected echo leaves a silent receipt even after the time window expires. The local store retains identifiers, timestamps, status and digests of the exact body and normalized comparisons. Protect this metadata. The separate [reply policy](REPLY-POLICY.md) cannot turn a withheld candidate into work.

## Which history comes back?

Call `catch_up` **before** accepting an unanchored screen as a new baseline. Like the Linux reader, it checks the current page and up to six older pages. It stops on a known ID or a repeated page, merges overlapping pages and considers only messages below the last known ID. It keeps the newest 30 candidates by default, including any that will be silenced. `omitted` counts older candidates outside that limit. A positive count signals a gap.

With no anchor, only the newest page becomes a baseline. An empty page provides no more history. A `manual_active` callback can pause recovery before a page read or the final write. The caller must verify the active room and supply coherent pages. This implementation rejects mixed rooms, conflicting overlaps and pages above 500 rows. An adapter error leaves the inbox unchanged. These safeguards cannot detect an omitted page or recover messages the adapter never saw.

[Run the regression tests](../tests/test_echo_port.py) with `python -m pytest -q tests/test_echo_port.py`.
