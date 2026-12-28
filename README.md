# WeFlow Harness

**Give an AI agent a job in a team chat. Follow the work back to the same conversation, even when a worker times out.**

[简体中文](README.zh-CN.md) · [Team console](https://1235357.github.io/weflow-harness/team.html) · [Replay a restart](https://1235357.github.io/weflow-harness/reconnect.html) · [Linux setup](DEPLOY.md) · [Architecture](docs/TEAM-ARCHITECTURE.md) · [Trade-offs](docs/TRADEOFFS.md) · [Live adapters](docs/LIVE-ADAPTERS.md) · [Source map](docs/RUNTIME-MAP.md) · [Releases](CHANGELOG.md)

“Find the last cut we reviewed.” The editor has already exported v3. The team reviewed v2. When a colleague adds “Include the review date,” the agent needs to remember which cut they meant, who can see it and what the team has authorized.

In the private deployment, **Grass** follows the conversation in WeChat. It decides when to speak, checks access and keeps the original request attached to the reply. **Forge** tracks approved work, attempts and results. **WeFlow Harness** lets you run the handoff on a single Linux host. The public build includes a local worker, durable case history, file verification and a receipt checker. It uses sample identities and connects to no live accounts by default.

[![The Linux console compares an unreviewed v3 with the last reviewed v2](docs/figures/linux-team.jpg)](https://1235357.github.io/weflow-harness/team.html)

*Captured from the self-hosted service on Linux with fictional data. Select **Dispatch** to follow a lost acknowledgement or **Reply** to see a receipt from the wrong room. The online console replays a build-time trace.*

## Follow one job

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/team-mobile.svg">
  <img src="docs/figures/team.svg" alt="A group request reaches the worker through an approval. The review belongs to cut v2. A follow-up links to the original case and needs a new decision.">
</picture>

[Edit in draw.io](docs/figures/team.drawio) · [Excalidraw](docs/figures/team.excalidraw) · [Mobile](docs/figures/team-mobile.svg) · [Regenerate](scripts/draw_team.py)

### Why keep three IDs?

The task can succeed while the answer goes missing. Repeating the whole job at that point could create a second cut or send two replies. Each boundary needs its own record.

| When something goes wrong | What to look up | Where the decision lives |
| --- | --- | --- |
| The same message appears after restart | Account, room and message ID. Reject a changed payload under the same key. | [Intake and tail recovery](docs/INGRESS.md) |
| A classifier times out | A second model may try once. System notices stop before the first model call. | [Reply policy and quote selection](docs/REPLY-POLICY.md) |
| A worker accepts a request but the response drops | Look up the original dispatch ID. A missing result leaves the case open. | [Case transactions and permission checks](docs/TEAM-RUNTIME.md) |
| A newer export replaces the reviewed file | Compare the attempt, manifest and actual bytes. An 11-byte v3 can replace an 11-byte v2. | [Try the same-size substitution](docs/INSPECT-DELIVERY.md) |
| A queue accepts the reply | Match the send request ID, destination and text. Keep uncertain sends for review. | [Outbox and draft recovery](docs/OUTBOX.md) |

What if the gateway sees the reply again under a new ID, restarts mid-burst, or drafts a premature claim? [Follow the echo filter](docs/ECHO.md), [parse quotes and guard Escape keys](weflow/wechat/quote_context.py), [coalesce restart catch-up](weflow/wechat/catchup.py), [check Claim-vs-Code honesty](weflow/egm/claim_gate.py), [track dual transport-vs-payload truth](weflow/agentops/dual_ledger.py), or [run the live adapter contract](examples/live_adapter_contract.py). Read the [engineering trade-offs](docs/TRADEOFFS.md) and [live adapter guide](docs/LIVE-ADAPTERS.md).

## Six messages came in while the editor was away

Two say “Ready yet?” One looks like a copy of the assistant’s last message. The other quotes the assistant and asks for an update. Then a teammate answers the question about the title cards. The editor still needs to check the review date.

[![The Linux desk keeps the quoted follow-up and the date question in one pending case. Reopening the database returns the same ID.](docs/figures/linux-reconnect.jpg)](https://1235357.github.io/weflow-harness/reconnect.html)

**[Change which message got a reply](https://1235357.github.io/weflow-harness/reconnect.html)** on this synthetic Linux example. Try **Titles in another room**. Three messages now need attention, but they still form one case. [Read the transaction sequence, inspect the sample records and run it locally](docs/RECONNECT.md).

## Why can a client open a notice but miss it in search?

From a checkout of `main`, run `python -I -B -S examples/notice_cutoff.py` with Python 3.10+ and SQLite FTS5. [The experiment](examples/notice_cutoff.py) compares both Python searches on synthetic data without a model. Move one public notice past 40 internal memos, then add a second public notice at the start. Check which **names** come back. A nonempty result can still be incomplete.

## Run it

On Ubuntu 22.04 or 24.04, use a regular SSH login, Python 3.10+ with SQLite FTS5 and a systemd user session. The sample needs no GPU or model key.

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

`verify` reports the Python library version, `6.3.0`. The commands above pin the [Linux preview `self-host-v1.3.0`](https://github.com/1235357/weflow-harness/releases/tag/self-host-v1.3.0).

All three examples run offline in temporary directories. Stop before the installer for a quick look. The installer starts a persistent user service on loopback. From your laptop, run `ssh -N -L 127.0.0.1:18790:127.0.0.1:8790 user@your-server`. Open **http://127.0.0.1:18790/team** to follow a job and **http://127.0.0.1:18790/reconnect** to compare four batches. To create a case in your own ledger, [submit one message twice](DEPLOY.md#first-case).

<details>
<summary>Give this to a coding agent on a fresh Linux VM</summary>

> Install https://github.com/1235357/weflow-harness at self-host-v1.3.0. Read AGENTS.md, DEPLOY.md and docs/LIVE-ADAPTERS.md first. Inspect the current services and protect their data. Use the existing non-root SSH user. Verify the service PID, listener, 401 without authentication, document scope, team-check and examples/live_adapter_contract.py results. Create one sample case and resubmit its ID. Report the case ID, commit and logout persistence. Keep the token local, leave live accounts disconnected and give me the SSH tunnel command.

</details>

## Grass in operation

![An isolated rendering of the Grass management cards. Health is green while the queue contains failed jobs.](docs/figures/grass-health.jpg)

*Selected counters from a running Grass deployment, rendered in isolation with its console components on December 27, 2026 UTC. Account, conversation and network details were removed before rendering.*

The gateway was up and Forge responded to the health check. The queue also showed 42 failed entries. A green check describes the service at the time of the probe. To answer “did **my** request succeed?”, follow one request through the [recovery case](docs/DEPLOYMENT-STORY.md). These counters give no delivery rate.

The [source map](docs/RUNTIME-MAP.md) identifies shared code, adaptations and standalone components. A live WeChat desktop, authenticated channel adapter, private project permissions, Forge workers and media system are separate integrations. The sample never posts a message, grants access or renders a video.

## Further reading

<details>
<summary>Document search · What did the agent say yesterday?</summary>

The colleague checking a past reply needs the saved answer. A customer planning a trip needs a fresh lookup. Compare the same question before and after the pickup date changes.

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/pickup-mobile.svg">
  <img src="docs/figures/pickup.svg" alt="Look up desk-1 for the original Thursday reply. Ask again as desk-2 to find the new Friday notice." width="848">
</picture>

[Compare the two answers](https://1235357.github.io/weflow-harness/pickup.html) · [Test access as another role](https://1235357.github.io/weflow-harness/lab/index.html?stage=search#stage-switcher) · [draw.io](docs/figures/pickup.drawio) · [Excalidraw](docs/figures/pickup.excalidraw)

</details>

[Architecture explorer](https://1235357.github.io/weflow-harness/figures/weflow-architecture.archify.html) · [Restart incident](docs/CASE-RESTART.md) · [Quoted reply failure](examples/quoted_reply.py)

<details>
<summary><strong>Inside the Python library</strong> · Retrieval, memory, tools and delivery</summary>

Start with the [team workflow](docs/TEAM-ARCHITECTURE.md) or [trace an offline batch](docs/RECONNECT.md). The same library also decides what the agent may read, remember and send.

| Decision | Where to look |
| --- | --- |
| What can enter a briefing? | [PowerContext](weflow/power_context/engine.py) resolves the scope. The [ledger](weflow/memory/context_ledger.py) tracks eligibility separately from the prompt. |
| Which results can be ranked? | [Hybrid search](weflow/rag/engine.py) scores vectors for allowed records. Only allowed IDs enter rank fusion. A global limit of 40 full-text matches can hide an eligible result. The browser approximates lexical scores. |
| Which tools can the model see? | The [MCP server](weflow/mcp_server.py) marks 11 of 34 tools read-only. The [selector](weflow/orchestration/context_cache.py) can hide the rest. Direct tool calls still need access checks. |
| Did a scheduled post go live? | The [registry](weflow/distribution/growth_registry.py) tracks 16 platforms. Its local job records the post ID a caller supplies. Confirm publication on the destination account. |

</details>

<a id="diagrams-and-field-guide"></a>

<details>
<summary><strong>Diagrams and field guide</strong> · Editable sources and six short chapters</summary>

| Diagram | Landscape | Portrait |
| --- | --- | --- |
| [Two dates](scripts/draw_readme.py) | [draw.io](docs/figures/pickup.drawio) · [Excalidraw](docs/figures/pickup.excalidraw) | [draw.io](docs/figures/pickup-mobile.drawio) · [Excalidraw](docs/figures/pickup-mobile.excalidraw) |
| [Private search](scripts/draw_self_host.py) | [draw.io](docs/figures/self-host.drawio) · [Excalidraw](docs/figures/self-host.excalidraw) | [draw.io](docs/figures/self-host-mobile.drawio) · [Excalidraw](docs/figures/self-host-mobile.excalidraw) |
| [Reply lookup](scripts/draw_reply_path.py) | [draw.io](docs/figures/reply-path.drawio) · [Excalidraw](docs/figures/reply-path.excalidraw) | [draw.io](docs/figures/reply-path-mobile.drawio) · [Excalidraw](docs/figures/reply-path-mobile.excalidraw) |

[Field guide](https://1235357.github.io/weflow-harness/guide/index.html) · [Publishing explorer](https://1235357.github.io/weflow-harness/figures/growth-dispatch.archify.html)

01. [Where the agent runs](https://1235357.github.io/weflow-harness/01-decoupled-harness-topology.html) · [draw.io](docs/diagrams/01-spartina-org-architecture.drawio)
02. [Who can read the source?](https://1235357.github.io/weflow-harness/02-two-way-scope-isolation-and-rbac-rag.html) · [draw.io](docs/diagrams/02-grass-forge-powercontext-dataflow.drawio)
03. [How memory survives a shorter prompt](https://1235357.github.io/weflow-harness/03-lossless-context-ledger-and-compaction.html) · [draw.io](docs/diagrams/03-weflow-harness-decoupling-patterns.drawio)
04. [When to hide a tool](https://1235357.github.io/weflow-harness/04-mcp-readonly-and-pre-prune-gates.html) · [draw.io](docs/diagrams/05-agent-first-mcp-readonly-and-scheduler.drawio)
05. [What a scheduled post proves](https://1235357.github.io/weflow-harness/05-atomic-quotas-killswitch-and-honest-telemetry.html) · [draw.io](docs/diagrams/06-spartina-ecosystem-and-growth-engine-v630.drawio)
06. [How to verify a result](https://1235357.github.io/weflow-harness/06-zero-token-gates-egm-and-ci-verification.html) · [draw.io](docs/diagrams/04-multimodal-sticker-memory-transport.drawio)

</details>

<a id="develop-and-verify-the-library"></a>

<details>
<summary><strong>Develop and verify the library</strong> · Python and Node.js</summary>

Use a fresh checkout of `main` for the latest examples, including the [adapter comparison](examples/quoted_reply.py). The commands below use a POSIX shell and Node.js 24. On Windows, activate the environment with `.\.venv\Scripts\Activate.ps1`.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]" pillow psutil tzdata
python examples/quickstart_demo.py
python weflow_site/export_lab_fixtures.py --check
python -m pytest -q tests
node --test "weflow_site/lab/tests/*.test.mjs" tests/console-behavior.test.mjs
python weflow_site/build_site.py --out dist --public
python -m http.server 8791 --bind 127.0.0.1 -d dist
```

Open `http://127.0.0.1:8791/` to inspect the site. See the [checks on Ubuntu and Windows](https://github.com/1235357/weflow-harness/actions/workflows/ci.yml).

</details>

## License & Attribution

Copyright 2026 Zhentong Ye, Yingda Yu & Spartina Technology. Released under the [Apache License 2.0](LICENSE). [Site notices](https://1235357.github.io/weflow-harness/SITE-LICENSE.txt) include upstream architecture credits, Manrope (SIL OFL 1.1) and Archify (MIT).

[Contributing](CONTRIBUTING.md) · [Private data and security reports](SECURITY.md)
