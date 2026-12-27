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

- The local service considers up to 200 requests in the same account and room over two hours. A partial send may already be on screen, so `sending`, `partial` and `sent` qualify. In [batch recovery](RECONNECT.md), only an explicit later `sent` reply can retire a question.
- The parser separates English and Chinese citations, removes whitespace, selected invisible characters and a final `...More` or `…更多`. It lowercases the visible words. A single character cannot match. A reply shorter than 12 normalized characters that quotes the assistant also stays eligible.
- New observations record digests for the full text, an optional mention prefix and likely split bubbles. Explicitly clipped text can match a prefix of at least ten characters. When quoting the assistant, the clipped-prefix test requires 80. Only the first 28 characters contribute to a prefix match. The service also compares similarly sized bodies of at least 24 characters using up to 28 opening characters. **Different sentences can share that opening.**

An adapter can use [snapshot_guard](../weflow/wechat/linux_snapshot.py) with a recorded Linux accessibility frame before checking the actual message ID. It rejects a visible search overlay, a wrong header or an unverified preview. [check_draft](../weflow/wechat/reconnect.py) offers a second check after a draft has been composed. These two calls are optional. Neither moves a pointer or sends a message.

Use plain `Ingress` if trusted sender IDs alone are sufficient. With `EchoIngress`, the heuristic runs inside the transaction for new callbacks, live snapshots and recovered history. A suspected echo leaves a silent receipt even after the time window expires. The local store retains identifiers, timestamps, status and digests of the exact body and normalized comparisons. Protect this metadata. The separate [reply policy](REPLY-POLICY.md) cannot turn a withheld candidate into work.

## Which history comes back?

Call `catch_up` **before** accepting an unanchored screen as a new baseline. Like the Linux reader, it checks the current page and up to six older pages. It stops on a known ID or a repeated page, merges overlapping pages and considers only messages below the last known ID. It keeps the newest 30 candidates by default, including any that will be silenced. `omitted` counts older candidates outside that limit. A positive count signals a gap.

With no anchor, only the newest page becomes a baseline. An empty page provides no more history. A `manual_active` callback can pause recovery before a page read or the final write. The caller must verify the active room and supply coherent pages. This implementation rejects mixed rooms, conflicting overlaps and pages above 500 rows. An adapter error leaves the inbox unchanged. These safeguards cannot detect an omitted page or recover messages the adapter never saw.

[Run the regression tests](../tests/test_echo_port.py) with `python -m pytest -q tests/test_echo_port.py`.
