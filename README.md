# WeFlow Harness

**Give an AI agent a job in a team chat. Follow the work back to the same conversation, even when a worker times out.**

[简体中文](README.zh-CN.md) · [Team console](https://1235357.github.io/weflow-harness/team.html) · [Replay a restart](https://1235357.github.io/weflow-harness/reconnect.html) · [5-stage lab](https://1235357.github.io/weflow-harness/) · [Linux setup](DEPLOY.md) · [Architecture](docs/TEAM-ARCHITECTURE.md) · [Trade-offs](docs/TRADEOFFS.md) · [Source map](docs/RUNTIME-MAP.md) · [Releases](CHANGELOG.md)

“Find the last cut we reviewed.” Disk already holds `v3`, yet only `v2` passed review. **Grass** tracks room permissions and links follow-up replies to the original request; **Forge** tracks approved work, attempts, and file digests. **WeFlow Harness** packages that handoff for one Linux host using synthetic identities (`0` live messaging accounts connected by default).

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

## Three operational guards between a healthy process and a safe send

A `200 OK` health check does not prove an upstream worker is ready, that the desktop input box still holds the planned reply, or that historical room summaries are safe to merge into periodic digests. Run `python -I -B -S examples/operator_guards_demo.py` to test all three guards offline:

![Three Operational Guards Between a Healthy Process and a Safe Send](docs/figures/operator-guards.svg)

*Editable diagram: [`docs/figures/operator-guards.drawio`](docs/figures/operator-guards.drawio) · Module: [`weflow/agentops/operator_guards.py`](weflow/agentops/operator_guards.py).*

- **Pre-send paste readback (`verify_paste_readback`):** Normalizes CRLF/trailing spaces and halts before clicking Send (`paste_readback_mismatch_preserved_for_inspection`) if focus changed or an unsent human draft occupies the input box.
- **Positive-evidence readiness (`evaluate_positive_readiness`):** Requires explicit `ready=True` and `busy=False` within freshness bounds; `{status: "healthy"}` alone stays `unverified`, separate from `probe_unreachable`.
- **Prune-before-merge memory hygiene (`consolidate_scoped_memories`):** Prunes and deduplicates stale auto-summaries first, never overwrites human-curated keys, and drops `isolated_private` / `client_scoped` turns (`0` DM leaks).

## Reconnect batch & keyword cutoff counterexamples

[![The Linux desk keeps the quoted follow-up and the date question in one pending case. Reopening the database returns the same ID.](docs/figures/linux-reconnect.jpg)](https://1235357.github.io/weflow-harness/reconnect.html)

- **Six messages during a disconnect:** [Toggle which reply arrived](https://1235357.github.io/weflow-harness/reconnect.html) (`docs/RECONNECT.md`) to see why a self-echo and a quoted follow-up with identical trailing text take opposite paths (`docs/ECHO.md`).
- **Role-filtered search cutoff:** Run `python -I -B -S examples/notice_cutoff.py` (`weflow/rag/rbac_hybrid_rag.py`) to see how ranking `40` internal memos before applying role filters hides a public notice that SQL pre-filtering preserves (while closing SQLite handles cleanly after each transaction).

## Run it

On Ubuntu 22.04 or 24.04, use a regular SSH login, Python 3.10+ with SQLite FTS5 and a systemd user session (no GPU or API key required):

```sh
git clone --branch self-host-v1.3.0 --depth 1 https://github.com/1235357/weflow-harness.git
cd weflow-harness
git rev-parse HEAD
python3 -I -B -S examples/team_workflow.py
python3 -I -B -S examples/reconnect.py
python3 -I -B -S examples/live_adapter_contract.py
bash deploy/linux.sh
python3 -I deploy/host.py verify
python3 -I deploy/host.py team-check
```

`verify` reports the Python library version, `6.3.0` (pinned above to [`self-host-v1.3.0`](https://github.com/1235357/weflow-harness/releases/tag/self-host-v1.3.0)). Forward loopback via `ssh -N -L 127.0.0.1:18790:127.0.0.1:8790 user@your-server`, open `http://127.0.0.1:18790/team` or `/reconnect`, and [submit one message twice](DEPLOY.md#first-case) to test idempotency.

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
