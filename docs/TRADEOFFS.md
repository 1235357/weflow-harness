# Engineering Trade-Offs and Production Postmortems

[Home](../README.md) · [Source map](RUNTIME-MAP.md) · [Live adapters](LIVE-ADAPTERS.md) · [Releases](../CHANGELOG.md)

WeFlow Harness deliberately prefers fail-closed local state, bounded recovery, and explicit operator boundaries over optimistic automation. Every guard in `self-host-v1.3.0` traces back to a real failure mode observed while running desktop chat automation and remote worker handoffs in the private Grass + Forge deployment.

All measurements and failure patterns below are sanitized; no private hosts, accounts, transcripts, or credentials are included.

---

## 1. The 418px Viewport Scrollback Gap

**What failed.** In a desktop chat window whose visible message viewport is only **~418px** tall, a single multi-paragraph message, tall media card, or rapid 4-bubble burst can push every previously seen message off screen between two polling cycles. When that happens, tail-anchor overlap ([message_anchor.py](../weflow/wechat/message_anchor.py)) drops to zero (`trusted=False`). Naively taking a new baseline silently drops the missed messages; naively scrolling forever races human operators and replays stale hours-old threads.

**Chosen trade-off.** Bound history recovery strictly and treat restart catch-up as a separate, coalesced path:

- [EchoIngress.catch_up](../weflow/wechat/echo.py) reads the current page plus at most **6 older pages** and caps recovered tail rows at **30 messages**, reporting `omitted > 0` whenever older candidates fell outside the bound.
- [catchup.py](../weflow/wechat/catchup.py) applies a **1800s** (30-minute) freshness gate, persists evaluated IDs in SQLite (`catchup_seen_events`), suppresses echoes, system notices, chitchat, anchored replies, and messages already covered by a daily digest (`has_meaningful_digest_overlap`, minimum 10 normalized characters), and caps every catch-up batch to **at most 1 aggregated reply**.

**Cost accepted.** Messages missed for more than 30 minutes or buried deeper than 6 scrollback pages are not auto-replied; they require explicit re-asking or an official callback transport.

---

## 2. The Desktop `Escape` Logout-Modal Hazard

**What failed.** When a desktop UI automation step loses focus or encounters an unexpected dialog (context menu, preview card, or window overlay), a common recovery reflex is sending `Escape` to clear the UI state. On desktop WeChat builds, speculative `Escape` keystrokes when focus has drifted can dismiss the wrong modal, close the active chat view, or interact unpredictably with session/logout confirmation dialogs.

A related failure occurs with **multiline quote previews**: attaching a 2- or 3-line quote shifts the composer input top (`current_input_top` relative to `base_input_top`), which can clip the preview chip below readable height or leave a stale bounding box pointing into the message list above the composer.

**Chosen trade-off.** Never send `Escape` from an automated desktop driver, and hold whenever window or preview geometry is uncertain:

- [quote_context.py](../weflow/wechat/quote_context.py) defines `FORBIDDEN_DESKTOP_KEYS = frozenset({"Escape"})` and `assert_safe_desktop_keys(...)`, failing closed on `"Escape"`, `"Esc"`, and any chord containing them.
- `check_multiline_quote_preview_bounds(base_input_top, current_input_top, preview_box, min_visible_px=12)` verifies the preview box sits inside composer bounds with at least **12 visible pixels** after layout shift.
- [desktop_checks.py](../weflow/wechat/desktop_checks.py) (`modal_guard`) classifies unexpected modal windows as `"blocked"` or `"unknown"` and pauses rather than dismissing them.

**Cost accepted.** Occasional manual intervention when an unexpected desktop modal appears, in exchange for zero accidental logouts or misfired quotes.

---

## 3. The Claim-vs-Code Honesty Gate

**What failed.** Two distinct honesty failures surfaced during fast iteration:

1. **Draft over-claiming.** Generated chat replies and status updates used present-tense phrases (`我现在的做法`, `目前已经上线`, `currently enforces`, `already live`) to describe safeguards that were still `planned` or `disabled` in the running configuration.
2. **Transport-vs-payload masking.** An HTTP `200` or RPC `"ok"` transport response frequently carried an inner body such as `{"ok": false, "error": "permission_denied"}` or `{"status": "denied"}`. Counting transport `200` as tool success hid real denials behind green dashboards.

**Chosen trade-off.** Enforce two zero-LLM-token, deterministic gates in Python stdlib:

- [claim_gate.py](../weflow/egm/claim_gate.py) (`CapabilitySpec`, `ClaimVerdict`, `verify_capability_claims`) splits draft text into clauses and rejects unnegated present-tense live claims targeting any `planned` or `disabled` capability, while allowing honest roadmap prose and explicit negations (`not already live`, `尚未上线`).
- [dual_ledger.py](../weflow/agentops/dual_ledger.py) (`is_tool_result_ok`, `DualStageLatencyLedger`) tracks `transport_ok`, `payload_ok`, `effective_ok`, and `silent_failure` separately so `HTTP 200 + {"status": "denied"}` is surfaced immediately as a silent failure.

**Cost accepted.** Maintainers must keep capability status declarations and patterns current; deterministic regex checks catch high-frequency over-claims at zero token cost but do not replace human code review for nuanced architectural statements.

---

## 4. Local SQLite `<50ms` vs Live UI `10.89s` Read Path

**What failed.** When diagnosing slow group responses, aggregate end-to-end latency looked like "the model is slow." Breaking down each step revealed an orders-of-magnitude split:

- **Local SQLite WAL read path:** `<50ms` (typically 2–15ms) for durable event lookup, dedupe checks, and FTS5 document retrieval.
- **Live desktop UI read path:** up to **`10.89s`** when window activation, accessibility tree traversal, multi-page scrollback, and layout settle waits were required before the model was even called.

**Chosen trade-off.** Keep hot-path deduplication, catch-up state, and retrieval in local SQLite (`<50ms`), and record all six stage latencies independently in [DualStageLatencyLedger](../weflow/agentops/dual_ledger.py):

`poll_ms` · `queue_wait_ms` · `context_read_ms` · `llm_ms` · `quote_ms` · `send_ms`

**Cost accepted.** Local SQLite only reflects events the adapter has already observed; it cannot invent messages missed while offline. Separating `context_read_ms` from `llm_ms` prevents tuning prompts when the real bottleneck is UI polling or queue wait.

---

## 5. Per-Room Serialized Worker Lanes

**What failed.** Processing multiple incoming messages from the same chat room concurrently caused interleaved quote selections, stale context windows, out-of-order answers, and duplicate tool dispatches when users sent 3 short bubbles back-to-back.

**Chosen trade-off.** Serialize execution per room (`room_id`) while allowing distinct rooms to progress independently:

- Coalesce rapid multi-bubble bursts before invoking the model ([AdaptiveBurstDebouncer](../weflow/wechat/debounce.py)).
- Coalesce restart backlog per room into at most one aggregated reply ([evaluate_catchup_batch](../weflow/wechat/catchup.py)).
- Reserve outbound deliveries per `(account, room, request_id)` and verify receipts before closing a case ([outbox.py](../weflow/orchestration/outbox.py), [team_workflow.py](../weflow/orchestration/team_workflow.py)).

**Cost accepted.** Higher `queue_wait_ms` when a single active room submits multiple independent questions in parallel, in exchange for deterministic intra-room ordering and zero composer focus collisions.

---

## 6. Public vs Private Boundary

**Why this boundary stays hard.** Publishing a real-world agent harness carries two opposite risks: leaking private infrastructure or shipping toy code unrelated to production.

**Chosen trade-off.** Maintain an explicit, machine-checked boundary:

- **Public repository (`weflow-harness`):** Python 3.10+ stdlib runtime primitives, SQLite ledgers, offline verifiers, AST-verified functions mapped in [RUNTIME-MAP.md](RUNTIME-MAP.md), single-operator loopback Linux service (`127.0.0.1:8790`), and deterministic lesson key hashing ([lesson_keys.py](../weflow/rsi/lesson_keys.py)) that deduplicates lessons without exporting raw transcripts.
- **Private deployment (external to this repo):** Live WeChat/WeCom sessions, authenticated identity directories, room-to-project grants, model API keys, remote Forge schedulers, and media rendering workers.
- **Automated guardrails:** CI blocks RFC 1918 private IPv4 literals across `weflow/` ([test_portable_runtime_docs.py](../tests/test_portable_runtime_docs.py)), forbids external HTTP during tests, and runs sanitization checks before publishing static docs.

For connecting your own external chat transport and remote worker endpoint cleanly across this boundary, continue to [Live Adapters](LIVE-ADAPTERS.md).
