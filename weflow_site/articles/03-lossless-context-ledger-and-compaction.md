---
title: Never delete history to save context
slug: 03-lossless-context-ledger-and-compaction
chapter: 03
diagram: 03-weflow-harness-decoupling-patterns
panel_slug: ch03
---

# Never delete history to save context

Long-running agent sessions overflow context windows long before tasks end. Destructively overwriting older messages erases debugging provenance and breaks KV-cache prefixes across consecutive model turns. `WeFlow-Harness` resolves both failure modes together: `LosslessContextLedger` (`weflow/memory/context_ledger.py`) persists every turn to SQLite WAL + append-only daily JSONL, while `compact_history_segments` (`weflow/context_compiler/segment_compactor.py`) and `DynamicContextCompiler` (`weflow/context_compiler/compiler.py`) compress older segments on read without mutating history.

**Learning goal.** *Discrimination model:* given a `scope_id`, `channel`, and metadata dictionary, classify `is_private_scope` exact/prefix matches vs harmless substring collisions (`family` vs `familiar`). *Connection model:* given `N` ledger turns and a turn budget clamped to `[20, 100]`, trace how immutable `prefix_hash` (`16`-hex SHA-256) stabilizes KV prefixes while keeping recent `tail_keep` turns verbatim.

{{FIGURE:ch03}}

## Exact-token privacy firewall vs naive substring matching

Privacy leaks rarely fail loudly; they fail either by allowing restricted scopes into shared channels or by breaking ordinary enterprise words through over-broad substring rules:

- `LosslessContextLedger.record_turn()` checks `is_private_scope(scope_id, metadata, enterprise_access=..., isolated=...)`.
- Exact private tokens (`family`, `daily_life`, `family_group`, plus explicit private group identifiers) or explicit prefixes (`private:`, `family:`, `personal:`) set `rsi_eligible = 0`.
- Attempting to write an isolated scope into `grass_enterprise` raises `PermissionError` immediately (`fail-closed`).
- On channels that accept private notes for local user recall, `rsi_eligible = 0` locks those rows out of `query_turns`, `search_turns`, and `synthesize_rsi_cold_read()`.

Look carefully at the **non-substring discipline**: checking `"family" in scope` would falsely quarantine `"familiar"` or `"family_friendly_catalog"`. Requiring exact equality after `strip().lower()` or prefix matching with a trailing delimiter (`"private:"`, `"family:"`, `"personal:"`) closes both leaks and false positives.

## Prefix-stable compaction calculation (`compiler` + `segment_compactor`)

`WeFlow-Harness` keeps two separate responsibilities explicit so developers do not misattribute KV hashing to the turn slicer:

1. **System Prefix Hashing (`weflow/context_compiler/compiler.py:93-94`)**: `DynamicContextCompiler.compile()` hashes `[WeFlow Harness Runtime | role=<role> | stage=<stage>]\n<system_rules>` with SHA-256 and stores `prefix_hash = sha256[:16]`. Because `<system_rules>` is deterministic across turns in the same stage, the leading KV-cache blocks stay warm.
2. **Sliding Window Compaction (`weflow/context_compiler/segment_compactor.py:44-101`)**: `compact_history_segments(turns, max_turns=50, tail_keep=12, max_chars=9000)` clamps `max_turns` strictly into `[20, 100]`. Older turns beyond `tail_keep` summarize into a single `[system]` recap header (`max 18 lines, 90 chars each`), while the latest `tail_keep` turns stay verbatim (`<= 800 chars` each).

Worked trace with `20` recorded turns (`max_turns=20`, `tail_keep=4`):

```text
Input turns [0..19]   -> clamp(max_turns=20) = 20
Older segment [0..15] -> 16 older turns summarized -> 1 compact [system] recap entry
Tail segment [16..19] -> 4 recent turns preserved verbatim -> 4 user/assistant entries
Compiled output       -> total 5 messages (1 recap + 4 verbatim) + 16-hex prefix_hash
Original SQLite WAL   -> ALL 20 raw turns intact + append-only daily JSONL untouched
```

And if a session has `10` turns with `tail_keep=12` (`len <= tail_keep`), zero compaction triggers: all `10` non-empty turns pass through directly with no synthetic recap header.

## Contrastive pair (`学习观` Ch.32–33): `personal:family` vs `familiar`

- **Positive Privacy Hit (`scope_id="personal:family"`, `channel="grass_enterprise"`):** Matches `PRIVATE_PREFIXES` (`"personal:"`); `is_private_scope` returns `True`, writing to `grass_enterprise` raises `PermissionError`, and writing on `forge_chat` sets `rsi_eligible = 0`.
- **Negative Non-Private Counterexample (`scope_id="familiar"`, `channel="super_agent"`):** Not equal to `"family"` and does not start with `"family:"`. `is_private_scope` returns `False`, sets `rsi_eligible = 1`, and participates cleanly in friction synthesis (`runtime_error`, `timeout_latency`, `404`).

## Coursework synthesis: MSCS KV caching and agent memory architecture

*Author engineering synthesis (course materials do not implement `WeFlow-Harness`):*

- **CS 461 (`Large Language Models`):** Autoregressive transformer inference caches key/value projections over identical token prefixes. Mutating earlier conversation turns invalidates every subsequent KV position; pinning deterministic system prompts (`prefix_hash`) and freezing recent verbatim suffixes avoids re-encoding stable context.
- **CS 496-9 (`Special Topics in Agent AI`):** Long-horizon agents distinguish append-only episodic storage (durable external ledgers) from bounded context windows (working views compiled per step). Separating storage from view compaction enables offline cold-read diagnostics without corrupting live agent reasoning.

<details class="exercise-check">
<summary>Predict before opening feedback: Caller supplies max_turns = 5 and metadata isolated = true</summary>

<p><strong>Scenario (unseen boundary):</strong> Suppose a turn arrives on <code>forge_chat</code> with harmless-looking <code>scope_id = "familiar_vendor"</code> alongside explicit flag <code>isolated = True</code>. Later, a caller compacts the session with <code>max_turns = 5, tail_keep = 4</code> across <code>20</code> stored enterprise turns.</p>

<p><strong>Before opening this feedback, predict:</strong> (1) Does <code>scope_id="familiar_vendor"</code> keep the turn eligible for RSI cold-read despite <code>isolated=True</code>? (2) How many tail turns remain verbatim after compaction with <code>max_turns=5</code>? Test your answers in the <a href="lab/index.html#notebook-ledger">Lab Ledger Inspector</a> before opening.</p>

<div class="exercise-answer">
<p><strong>Expected outcome:</strong> (1) <code>isolated=True</code> overrides string pattern heuristics unconditionally, so <code>is_private_scope</code> returns <code>True</code> and records <code>rsi_eligible = 0</code>; <code>synthesize_rsi_cold_read()</code> never returns this turn. (2) <code>compact_history_segments</code> clamps <code>max_turns = max(20, min(100, 5)) = 20</code>, summarizing <code>16</code> older turns and preserving all <code>4</code> tail turns cleanly.</p>
</div>

</details>

## Honest evidence and verification boundary

| Aspect | Verified Local Check | Unverified Boundary |
| :--- | :--- | :--- |
| Lossless SQLite WAL + JSONL & privacy isolation | `tests/test_v630_context_ledger_and_growth_engine.py` | Multi-gigabyte archive rotation performance across years of traffic |
| Segment compaction (`[20..100]`, `tail_keep`) | `tests/test_v610_multimodal_memory_transport.py` | Measured vLLM prefix cache hit speedup on live GPU clusters |

[<- Previous: Chapter 02](02-two-way-scope-isolation-and-rbac-rag.html) · [Inspect Compaction in Lab ->](lab/index.html#notebook-ledger) · [Continue to Chapter 04 ->](04-mcp-readonly-and-pre-prune-gates.html)
