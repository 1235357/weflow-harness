# WeFlow Harness

**Give an AI agent a job in a team chat. Follow the work back to the same conversation, even when a worker times out.**

[简体中文](README.zh-CN.md) · [Team console](https://1235357.github.io/weflow-harness/team.html) · [Replay a restart](https://1235357.github.io/weflow-harness/reconnect.html) · [5-stage lab](https://1235357.github.io/weflow-harness/) · [Linux setup](DEPLOY.md) · [Architecture](docs/TEAM-ARCHITECTURE.md) · [Trade-offs](docs/TRADEOFFS.md) · [Source map](docs/RUNTIME-MAP.md) · [Releases](CHANGELOG.md)

“Find the last cut we reviewed.” The editor has already saved `v3`. The review still points to `v2`. **Grass** checks the room and the person asking. **Forge** tracks the approved job and the file it produced. WeFlow Harness lets you replay both sides on one host.

```bash
python3 -I -B -S examples/team_workflow.py
```

Run this from the repo with Python 3.10+. The internal room gets `Demo cut v2`. The external room gets `policy_denied`. A receipt from the wrong room leaves the case `awaiting_receipt`. All messages and accounts are fictional.

[![The Linux console compares an unreviewed v3 with the last reviewed v2](docs/figures/linux-team.jpg)](https://1235357.github.io/weflow-harness/team.html)

## Follow one job across three IDs

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/team-mobile.svg">
  <img src="docs/figures/team.svg" alt="A group request reaches the worker through an approval. The review belongs to cut v2. A follow-up links to the original case and needs a new decision.">
</picture>

[Edit in draw.io](docs/figures/team.drawio) · [Excalidraw](docs/figures/team.excalidraw) · [Mobile](docs/figures/team-mobile.svg) · [Regenerate](scripts/draw_team.py)

| Failure boundary | What to verify | Implementation & spec |
| --- | --- | --- |
| Duplicate message after restart | `(account, room, message_id)` key; reject mutated payloads under the same ID | [Intake & tail recovery](docs/INGRESS.md) · [`catchup.py`](weflow/wechat/catchup.py) |
| Classifier timeout | Single fallback model attempt; system notices halt before any LLM call | [Reply policy & quotes](docs/REPLY-POLICY.md) · [`quote_context.py`](weflow/wechat/quote_context.py) |
| Lost worker acknowledgement | Query original dispatch ID; leave case open rather than re-running | [Case transactions & ACL](docs/TEAM-RUNTIME.md) · [`dual_ledger.py`](weflow/agentops/dual_ledger.py) |
| Newer export overwrites reviewed cut | Match attempt ID, manifest, and SHA-256 bytes (`11 B` `v3` vs `11 B` `v2`) | [Delivery proof](docs/INSPECT-DELIVERY.md) · [`claim_gate.py`](weflow/egm/claim_gate.py) |
| Uncertain send or desktop focus shift | Match outbox request ID and verify normalized composer paste readback before clicking Send | [Outbox recovery](docs/OUTBOX.md) · [`operator_guards.py`](weflow/agentops/operator_guards.py) |

## What can the agent do next?

[Run the three checks](examples/operator_guards_demo.py) on `main` with `python3 -I -B -S examples/operator_guards_demo.py`.

![A changed draft blocks Send, a healthy process still needs a readiness signal, and only eligible room notes enter the digest.](docs/figures/operator-guards.svg)

The editor has started typing. A worker answers a health check. Two rooms both have a note named `review`. Each decision needs a different piece of evidence.

| Before the agent… | What the example checks |
| --- | --- |
| Clicks Send | Read the draft back. If it changed or cannot be read, leave it in place. |
| Assigns work | Look for a fresh readiness signal. A process that only says `healthy` stays `unverified`. |
| Updates the digest | Retire `(conv:eng, review)`. Keep `(conv:art, review)` and the owner's confirmed rule. |

[Edit the diagram](docs/figures/operator-guards.drawio) · [Read the checks](weflow/agentops/operator_guards.py) · [Try the counterexamples](tests/test_operator_guards.py)

Use `stale_auto_slots` to retire a note in one room. The older `stale_auto_keys` option applies to every room.

## Keep history immutable without bloating the prompt

[Run the ledger demo](examples/memory_dag_demo.py) on `main` with `python3 -I -B -S examples/memory_dag_demo.py`.

![Append-only raw turns feed surface summaries, collapse into one DAG checkpoint with supersedes edges and SQLite FTS5 search, and wrap external quotes inside an untrusted_evidence data-only fence.](docs/figures/memory-dag-fts5.svg)

Mutating old summaries erases audit history; appending forever overflows the context window. `AppendOnlyMemoryDagLedger` blocks `UPDATE` and `DELETE` via SQLite triggers, collapses long summary chains into one checkpoint node linked by `supersedes` edges, indexes active summaries in SQLite FTS5 per room scope, and fences quoted text inside `<untrusted_evidence trust="data_only">` so breakout tags stay plain data.

[Edit the diagram](docs/figures/memory-dag-fts5.drawio) · [Read the ledger](weflow/agentops/memory_dag.py) · [Run the tests](tests/test_memory_dag.py)

## Route assets safely and stop dead-endpoint retry storms

[Run the resilience demo](examples/asset_router_cb_demo.py) on `main` with `python3 -I -B -S examples/asset_router_cb_demo.py`.

![Fail-closed room scope gates feed a 0600 atomic byte-copy router and a 3-state local vision circuit breaker. MCP discovery retries HTTP 404 once while tools/call never replays, and the poller backs off from 3s to 15s to 60s with instant reset.](docs/figures/asset-router-circuit-breaker.svg)

`UnifiedProjectAssetRouter` checks room provenance (`enterprise_access=1`, `isolated=0`, allowlisted workspace) before reading bytes, writes `0600` atomic copies with zero symlinks and SHA-256 deduplication, and classifies stickers without archiving them. `LocalVisionCircuitBreaker` enforces a `35s` timeout, opens for `300s` after `2` consecutive failures with zero transport calls during cooldown, and admits one half-open probe on expiry. `McpSessionRetryClient` retries stale-session HTTP `404` strictly once on discovery while refusing to replay `tools/call`. `BoundedPollerBackoff` steps missing-window polls through `3s`, `15s`, and `60s` with optional bounded jitter and resets immediately on recovery.

[Edit the diagram](docs/figures/asset-router-circuit-breaker.drawio) · [Read the module](weflow/agentops/asset_router_cb.py) · [Run the tests](tests/test_asset_router_cb.py)

## Six messages arrive while the agent is offline

[![The Linux desk keeps the quoted follow-up and the date question in one pending case. Reopening the database returns the same ID.](docs/figures/linux-reconnect.jpg)](https://1235357.github.io/weflow-harness/reconnect.html)

- **Six messages during a disconnect:** [Toggle which reply arrived](https://1235357.github.io/weflow-harness/reconnect.html) (`docs/RECONNECT.md`) to see why a self-echo and a quoted follow-up with identical trailing text take opposite paths (`docs/ECHO.md`).
- **Search on `main`.** Run `python3 -I -B -S examples/notice_cutoff.py`. [The old query](https://github.com/1235357/weflow-harness/blob/a69aff76b4e908637cd0858f2dc75d386489ffd5/examples/notice_cutoff.py) could miss a public notice behind 40 private memos. [The revised query](weflow/rag/engine.py) reserves those 40 slots for eligible matches. Check that both public records survive the last run.

## Install the pinned Linux version

The tag below pins the installer and team replay. Use `main` for the two newer Python examples above. On Ubuntu 22.04 or 24.04, use a regular SSH login, Python 3.10+ with SQLite FTS5 and a systemd user session (no GPU or API key required):

```sh
git clone --branch self-host-v1.3.9 --depth 1 https://github.com/1235357/weflow-harness.git
cd weflow-harness
git rev-parse HEAD
python3 -I -B -S examples/team_workflow.py
python3 -I -B -S examples/reconnect.py
python3 -I -B -S examples/live_adapter_contract.py
bash deploy/linux.sh
python3 -I deploy/host.py verify
python3 -I deploy/host.py team-check
```

[`self-host-v1.3.9`](https://github.com/1235357/weflow-harness/tree/self-host-v1.3.9) checks out `12aac02`. The `6.3.0` in `verify` identifies the Python library. Forward loopback via `ssh -N -L 127.0.0.1:18790:127.0.0.1:8790 user@your-server`, open `http://127.0.0.1:18790/team` or `/reconnect`, and [submit one message twice](DEPLOY.md#first-case) to test idempotency.

![An isolated rendering of the Grass management cards. Health is green while the queue contains failed jobs.](docs/figures/grass-health.jpg)

*Sanitized Grass console counters (Dec 27, 2026 UTC): service health can report green while individual historical queue items (`42` failed) require request-level inspection ([recovery walkthrough](docs/DEPLOYMENT-STORY.md) · [live adapter guide](docs/LIVE-ADAPTERS.md)).*

## Further reading

<details>
<summary>Document search · Saved reply vs. fresh notice</summary>

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/pickup-mobile.svg">
  <img src="docs/figures/pickup.svg" alt="Look up desk-1 for the original Thursday reply. Ask again as desk-2 to find the new Friday notice." width="848">
</picture>

[Compare answers](https://1235357.github.io/weflow-harness/pickup.html) · [Role search lab](https://1235357.github.io/weflow-harness/lab/index.html?stage=search#stage-switcher) · [draw.io](docs/figures/pickup.drawio) · [Excalidraw](docs/figures/pickup.excalidraw)

</details>

<details>
<summary><strong>Inside the Python library (`v6.3.0`)</strong> · Scope, RAG, 34 MCP tools &amp; 16 distribution platforms</summary>

| Decision | Module |
| --- | --- |
| Scope & RSI eligibility | [`PowerContext`](weflow/power_context/engine.py) & [`LosslessContextLedger`](weflow/memory/context_ledger.py) |
| RBAC pre-filtered hybrid search | [`weflow/rag/engine.py`](weflow/rag/engine.py) & [`rbac_hybrid_rag.py`](weflow/rag/rbac_hybrid_rag.py) |
| `34` MCP tools (`11` read-only, `23` write) | [`weflow/mcp_server.py`](weflow/mcp_server.py) & [`RoleToolPruner`](weflow/orchestration/context_cache.py) |
| `16`-platform distribution & quota locks | [`weflow/distribution/growth_registry.py`](weflow/distribution/growth_registry.py) |

</details>

<a id="diagrams-and-field-guide"></a>

<details>
<summary><strong>Diagrams and six-chapter field guide</strong></summary>

[Field guide](https://1235357.github.io/weflow-harness/guide/index.html) · [Architecture explorer](https://1235357.github.io/weflow-harness/figures/weflow-architecture.archify.html) · [Publishing explorer](https://1235357.github.io/weflow-harness/figures/growth-dispatch.archify.html) · [Restart incident](docs/CASE-RESTART.md) · [Quoted reply](examples/quoted_reply.py)

01. [Where the agent runs](https://1235357.github.io/weflow-harness/01-decoupled-harness-topology.html) · [draw.io](docs/diagrams/01-spartina-org-architecture.drawio)
02. [Who can read the source?](https://1235357.github.io/weflow-harness/02-two-way-scope-isolation-and-rbac-rag.html) · [draw.io](docs/diagrams/02-grass-forge-powercontext-dataflow.drawio)
03. [How memory survives a shorter prompt](https://1235357.github.io/weflow-harness/03-lossless-context-ledger-and-compaction.html) · [draw.io](docs/diagrams/03-weflow-harness-decoupling-patterns.drawio)
04. [When to hide a tool](https://1235357.github.io/weflow-harness/04-mcp-readonly-and-pre-prune-gates.html) · [draw.io](docs/diagrams/05-agent-first-mcp-readonly-and-scheduler.drawio)
05. [What a scheduled post proves](https://1235357.github.io/weflow-harness/05-atomic-quotas-killswitch-and-honest-telemetry.html) · [draw.io](docs/diagrams/06-spartina-ecosystem-and-growth-engine-v630.drawio)
06. [How to verify a result](https://1235357.github.io/weflow-harness/06-zero-token-gates-egm-and-ci-verification.html) · [draw.io](docs/diagrams/04-multimodal-sticker-memory-transport.drawio)

</details>

<a id="develop-and-verify-the-library"></a>

<details>
<summary><strong>Develop and verify locally</strong> · Python and Node.js</summary>

```sh
python -m venv .venv && . .venv/bin/activate
python -m pip install -e ".[dev]" pillow psutil tzdata
python examples/quickstart_demo.py
python examples/operator_guards_demo.py
python weflow_site/export_lab_fixtures.py --check
python -m pytest -q tests
node --test "weflow_site/lab/tests/*.test.mjs" tests/console-behavior.test.mjs
python weflow_site/build_site.py --out dist --public
```

</details>

## License & Attribution

Copyright 2026 Zhentong Ye, Yingda Yu & Spartina Technology. Released under the [Apache License 2.0](LICENSE) ([site notices](https://1235357.github.io/weflow-harness/SITE-LICENSE.txt) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)).
