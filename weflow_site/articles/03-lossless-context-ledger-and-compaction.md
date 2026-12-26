---
title: Where did the end of the message go?
slug: 03-lossless-context-ledger-and-compaction
chapter: 03
diagram: 03-weflow-harness-decoupling-patterns
panel_slug: ch03
---

# Where did the end of the message go?

The last word in a customer’s update is WED. It settles the delivery date. You can still see it in the chat, yet the assistant asks when the order is due.

There are two copies to check. One is the record the service kept. The other is the shorter text it assembled for the next reply. A word can survive in the first copy and disappear from the second.

[Compare short and long updates →](lab/index.html?stage=memory#stage-switcher)

{{FIGURE:ch03}}

## Which messages may travel together? {#exact-token-privacy-firewall-vs-naive-substring-matching}

A chat record belongs to a conversation. Before reusing it elsewhere, `LosslessContextLedger.record_turn` checks the conversation name and its privacy settings. If a private message reaches the shared enterprise channel, the write raises `PermissionError`. A channel that accepts private records can store one locally and still keep it out of shared search by setting `rsi_eligible` to zero.

That leaves two separate questions. Was the message allowed into this conversation? If it was, how much of that message reached the next step?

## How a longer chat can keep more of the last message {#prefix-stable-compaction-calculation-compiler-segment-compactor}

Consider a short update that grew into a long one. For an example we can count exactly, let the first 696 characters be the letter A, followed by a space and WED. There are 700 characters in all. Put that same update at the end of three conversations. Every earlier message says “ok”.

| Messages in the chat | Characters in the original update | Characters in the last output message | Does WED survive? |
| --- | --- | --- | --- |
| 10 | 700 | 600 | No |
| 12 | 700 | 600 | No |
| 13 | 700 | 700 | Yes |

Why would **one extra message** bring the date back? The [history helper](https://github.com/1235357/weflow-harness/blob/5b03f0b438bd702c2f965b6027f7a21e1042c9ee/weflow/context_compiler/segment_compactor.py#L57-L100) takes a shortcut when it has at most 12 messages under the default settings. It keeps the first 600 characters of each nonempty message. WED begins at character 698.

At 13 messages, the helper summarizes the oldest one and handles the last 12 in a different loop. That loop can keep up to 800 characters per message while space remains. The other messages are short enough to leave room for all 700 characters. Both loops leave the input alone.

This small example measures the output of `compact_history_segments`. To trace a real reply, compare that output with the text the caller actually sent. The browser example above illustrates a separate choice about putting long text in storage.

## Why a family catalog can be a work file {#contrastive-pair-personal-family-vs-familiar}

Compare `personal:family` and `family_friendly_catalog`. With no other flags, the first name begins with a private prefix. The second could be the name of a product catalog. It contains the letters “family” but matches neither the exact word nor the prefix `family:`. A simple substring check would hide this work file.

The name `familiar` is also public by default. It lacks the full word “family”, so it would pass even a substring check. The catalog is the example that distinguishes the two rules. An explicit isolation flag still takes precedence.

## What a matching fingerprint tells us {#coursework-synthesis-mscs-kv-caching-and-agent-memory-architecture}

The compiler builds an opening block from the role, stage and system instructions. In `weflow/context_compiler/compiler.py` it stores the first 16 hexadecimal characters of the block’s SHA-256 digest. Add a customer message without changing that opening and the fingerprint stays the same.

Repeated openings can let a model server reuse earlier computation. The fingerprint tells us which opening to compare. To measure reuse, we would also need the server’s cache records and timing data for those requests.

{{NOTES_BRIDGE}}

## What the tests cover {#honest-evidence-and-verification-boundary}

| Aspect | Where to look | What remains open |
| :--- | :--- | :--- |
| Lossless SQLite WAL + JSONL & privacy isolation | `tests/test_v630_context_ledger_and_growth_engine.py` | Multi-gigabyte archive rotation performance across years of traffic |
| Segment compaction (`[20..100]`, `tail_keep`) | `tests/test_v610_multimodal_memory_transport.py` | Measured vLLM prefix cache hit speedup on live GPU clusters |
