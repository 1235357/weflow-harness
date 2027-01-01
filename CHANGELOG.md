# Self-hosted releases

## Main after self-host-v1.3.9

- Hybrid search applies the role and optional project filter before the 40-match keyword limit. BM25 chooses the candidates and chunk IDs break ties. The shared index still supplies word frequencies. See [the offline comparison](examples/notice_cutoff.py).
- Check draft readback, worker readiness and scoped memory in a second offline demo. Retire summaries by namespace and key, preserve confirmed decisions and compare the remaining text after replacements.

## self-host-v1.3.1 through self-host-v1.3.9

[Compare the nine tags with v1.3.0](https://github.com/1235357/weflow-harness/compare/self-host-v1.3.0...self-host-v1.3.9). The early changes handle repeated messages, mention selection, and the end of a conversation. The later changes add history parsing, daily summaries and article extraction. The [v1.3.9 source](https://github.com/1235357/weflow-harness/tree/self-host-v1.3.9) includes primary reference links and longer quoted passages.

## self-host-v1.3.0

Adds five Python 3.10+ standard-library runtime guards derived from Grass R25
production lessons, expanding verified Grass source correspondence in
[RUNTIME-MAP.md](docs/RUNTIME-MAP.md) from 16 to **20 mapped private paths**
(plus 2 extra checks):

- **Quote context & desktop key safety** ([quote_context.py](weflow/wechat/quote_context.py)):
  AST-identical `split_quote_envelope`, implicit quote-to-assistant detection,
  multiline quote preview bounds (`>=12px` after input shift), and `FORBIDDEN_DESKTOP_KEYS`
  blocking `Escape` keystrokes.
- **Restart catch-up overlap & batching** ([catchup.py](weflow/wechat/catchup.py)):
  AST-identical `has_meaningful_digest_overlap`, SQLite `CatchupSeenStore` (`catchup_seen_events`),
  `1800s` freshness gate, echo/chitchat/system-notice silence, anchored reply and daily-digest
  suppression, and max-1 aggregated catch-up reply per batch.
- **Claim-vs-Code honesty gate** ([claim_gate.py](weflow/egm/claim_gate.py)):
  Zero-LLM `verify_capability_claims` rejecting present-tense live claims (`我现在的做法`,
  `目前已经上线`, `currently enforces`, `already live`) on `planned` or `disabled` capabilities.
- **Dual transport-vs-payload truth & RSI lesson keys**
  ([dual_ledger.py](weflow/agentops/dual_ledger.py), [lesson_keys.py](weflow/rsi/lesson_keys.py)):
  AST-identical `is_tool_result_ok` and `DualStageLatencyLedger` (`poll_ms`, `queue_wait_ms`,
  `context_read_ms`, `llm_ms`, `quote_ms`, `send_ms`) catching HTTP 200 payload denials as
  silent failures, plus AST-identical `build_rsi_lesson_memory_key`.
- **Trade-offs & live adapter contract** ([TRADEOFFS.md](docs/TRADEOFFS.md),
  [LIVE-ADAPTERS.md](docs/LIVE-ADAPTERS.md), [live_adapter_contract.py](examples/live_adapter_contract.py)):
  Sanitized engineering postmortems and an offline runnable contract for chat transports
  plus the scoped Forge worker lifecycle (`presence -> inbox -> claim -> heartbeat -> result -> receipt`).

All `self-host-v1.2.0` reconnect, echo, and team ledger endpoints remain unchanged.

## self-host-v1.2.0

An operator can [replay one batch after a restart](docs/RECONNECT.md) through
the team API. One to thirty addressed messages share a room. A later reply
can remove its exact target from the brief. Remaining requests reach one
approval step. Use the same batch ID and input to recover an interrupted write.

The sender index now recognizes split messages, mentions and partial sends.
An explicit short reply quoting the assistant stays eligible. The Linux
snapshot library checks the chat header, search overlay and expanded editor.
The new `/reconnect` page shows synthetic observations and has no send action.

The installer keeps both team databases. Back them up together before upgrading.
Existing signatures still work with the previous comparison fields. Extra
fragments are indexed on new writes. Older releases cannot accept `catch_up`.
Keep the original batch payload available through an upgrade or rollback.

## self-host-v1.1.1

The Linux team ledger now holds suspected outbound echoes after a matching
send receipt. An optional adapter can read overlapping pages of history,
recheck a quote after a window change and decode UTF-8 event streams.
The embedded initializer creates a private token even when a caller bypasses
the CLI's umask. The Ubuntu tests exposed this in v1.1.0.

## self-host-v1.1.0

The team workflow now ships with the Linux service. [Run the console](docs/RUNTIME-MAP.md)
to see what happens when a handoff acknowledgement disappears. Try the operator
CLI to persist a request. The separate [file inspector](docs/INSPECT-DELIVERY.md)
checks the bytes of a supplied delivery against a manifest and a task status record.

The earlier document endpoints and all prior example links remain available.
This release adds team-events.db and team-cases.db under the existing state
directory. Back up the state before upgrading. A rollback to v1.0.0 leaves
those files on disk but cannot read team cases. Private accounts, chat desktop
control and remote execution services are outside this installation.

## self-host-v1.0.0

This release labels the **Linux installation**. The bundled Python library and the lab use the 6.3.0 API baseline. A release tag identifies the exact checkout. The private Grass installation has its own code and deployment schedule.

### What you can run

[Install](DEPLOY.md) on one ordinary Ubuntu account. Connect to the desk over SSH, query an imported memo and [recover a saved answer](docs/LOCAL-INBOX.md) with its ID. Two concurrent submissions of the same ID and question share a claim. A second question with that ID returns a conflict. The inbox makes no external deliveries. The [chat example](docs/DEPLOYMENT-STORY.md) uses a simulated sender.

### Before upgrading from an earlier checkout

1. Finish imports, stop your user service and back up the private state. Keep a copy of the old checkout. The installer checks for a managed unit and uses `flock` and `timeout`. A custom service file needs manual review.
2. Use `git fetch --tags` and a clean checkout of the desired tag. Run `bash deploy/linux.sh`, then `python3 -I deploy/host.py verify`. A prior release becomes available after a successful upgrade.
3. Run `bash deploy/linux.sh rollback` to switch the code back. Data stays in place. Check the active release's CLI. Versions before the inbox support search but cannot retrieve saved replies until you switch back.

### Explicit integration settings

The default deployment needs no remote integration. Existing clients that previously relied on implicit lab addresses must now configure their endpoints. The worker client accepts `base_url`. Edge commands accept `--forge-url`, and telemetry uses `--worker-url` or its previous alias `--node15-url`. Supply the repository or project when the command requires it. Register federation heartbeats only with a full, approved registration URL. The vision client accepts explicit endpoints or `WEFLOW_VISION_ENDPOINTS_JSON`. It skips submission without configuration. Configure a trusted certificate chain for HTTPS.

Invalid job counters leave the corresponding review open. Online status alone no longer produces a made-up memory or version value.
