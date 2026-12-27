# Should the assistant join this conversation?

“Which cut was reviewed?” The team has opted into occasional help. The first classifier times out. A second classifier approves a reply. Now change just the first result to an explicit refusal. **The decision is final and the second classifier stays idle.**

[ReplyPolicy](../weflow/wechat/reply_policy.py) consumes a verified [ingress message and its receipt](INGRESS.md). It returns a recommendation and can check a proposed quote against a visible snapshot. It has no model client, desktop driver or sender.

## Replay a timeout and a refusal

Run this Python 3.10+ example from the repository root. Both classifiers are local functions.

```python
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from weflow.wechat.ingress import Ingress, Message, Room
from weflow.wechat.reply_policy import Editor, ReplyPolicy, Response

def unavailable(text):
    raise TimeoutError()

def approve(text):
    return Response(200, {"join": True})

scope = ("demo", "blue")
room = Room(*scope, "assistant", internal=True)
topics = {scope: ["storyboard"]}
question = Message(*scope, "first", "member", "Which cut was reviewed?")

with TemporaryDirectory() as tmp:
    inbox = Ingress(Path(tmp) / "messages.sqlite3", [room])
    policy = ReplyPolicy(inbox, autonomous=topics, primary=unavailable, fallback=approve)
    result = policy.evaluate(question, inbox.ingest(question))
    assert result.join and result.attempts == ("timeout", "approved")
    editor = Editor(*scope, "sample-window", ready=True, menu_open=False,
                    owner_active=False, draft_present=False)
    plan = policy.plan_quote(result, [question], editor)
    assert plan.mode == "quote"
    assert plan.preview_matches(replace(editor, preview_id="first"))

    decline = lambda text: Response(200, {"join": False})
    policy = ReplyPolicy(inbox, autonomous=topics, primary=decline, fallback=approve)
    another = replace(question, message_id="second")
    result = policy.evaluate(another, inbox.ingest(another))
    assert not result.join and result.attempts == ("declined",)
    assert not inbox.pending(*scope)
```

The second question uses a fresh ID. Reusing the first would exercise duplicate suppression. Neither question addressed the assistant directly, so the inbox holds no pending work.

## Which turns reach a classifier?

1. Pair each `Message` with its receipt from `ingest` or the corresponding entry in `observe(...).receipts`. Call `evaluate` once for that observation. Exact replays, historical baselines, system notices, echoes, other recipients and forwarded context stay silent. Pass `forwarded=True` for forwarded material. An explicit assistant address bypasses classification.
2. Only an internal room listed in `autonomous` can offer an unaddressed question or a matching topic to a classifier. The adapter must supply the current speaker’s text and resolve recipients independently. A worker address follows the separate ingress route. The assistant never acquires a worker’s privileges.
3. A classifier receives at most the first 500 characters. Its adapter must enforce its deadline and return `Response(status, body)`. For status 200 the body must be an object or JSON object with a boolean `join`. Only `TimeoutError`, `ConnectionError` or HTTP 5xx permits one fallback. A malformed response, HTTP 4xx, an unexpected exception or a refusal ends the decision.

The inbox records addressed work independently of this policy. A silent decision does not remove a pending row. An autonomous recommendation creates no row. Consumers must still verify project access, handle forwarded material as context and deduplicate any downstream action. Reusing the original receipt object can evaluate it again.

## When should the reply quote the question?

For group text, the first segment can quote a spontaneous reply’s source, an explicit quote request, a URL or a message followed by another turn. Supply the count of later turns in `intervening_count`. Further segments and media placeholders use plain text.

The adapter must verify the active window, room, input and ownership. An existing preview, menu, draft, takeover or uncertain editor blocks the plan. For a requested quote, the target must match the exact visible message. Check `preview_matches` against a **fresh observation** before inserting text. A missing or mismatched preview means stop. This policy never presses Escape, dismisses a dialog or retries a send. [An error after submission needs a receipt lookup](DEPLOYMENT-STORY.md#one-error-two-different-moments).

The private Linux implementation also handles native controls, shortened message previews, room-specific conversation rules and model selection. This public version requires exact structured identities and blocks ambiguous quotes. Its [offline tests](../tests/test_reply_policy.py) use synthetic observations. Run `python -m pytest -q tests/test_ingress.py tests/test_reply_policy.py` to check both layers.
