# WeFlow Harness

[简体中文](README.zh-CN.md) · [Replay the pickup example](https://1235357.github.io/weflow-harness/pickup.html) · [Linux setup](DEPLOY.md) · [Grass case study](https://1235357.github.io/projects/weflow-harness.html#deployment-replay) · [Preview release](https://github.com/1235357/weflow-harness/releases/tag/self-host-v1.0.0)

**Run a private AI assistant on one Linux server.** Search documents your customer can read, see the source behind each answer and recover a reply after a disconnect.

A customer arrives on Thursday, only to find that the depot has moved pickup to Friday. Your teammate wants to know what the assistant said yesterday. The customer wants to know when to come back.

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/pickup-mobile.svg">
  <img src="docs/figures/pickup.svg" alt="Look up desk-1 for the original Thursday reply. Ask again as desk-2 to find the new Friday notice." width="848">
</picture>

**Look up** reads the saved answer for the original request. **Ask once** with a fresh ID searches the current notices. [Try both actions in the replay](https://1235357.github.io/weflow-harness/pickup.html).

## Who can see the cost sheet?

[Open the search demo](https://1235357.github.io/weflow-harness/lab/index.html?stage=search#stage-switcher) and select **Cost sheet**, then **Try as sales**. The cost sheet appears even though the question stays the same. The sales team can read it. A customer can’t.

The demo uses fictional records and runs in your browser. The Linux preview below gives one trusted user the customer’s view. It returns cited excerpts by default. You can connect a local model for generated answers.

## Start on one server

Use a regular SSH login on Ubuntu 22.04 or 24.04 with Git, Python 3.10+, SQLite FTS5 and a systemd user session. The default installation needs no GPU or model key. Keep the application port closed to the internet.

```sh
git clone --branch self-host-v1.0.0 --depth 1 https://github.com/1235357/weflow-harness.git
cd weflow-harness
bash deploy/linux.sh
python3 -I deploy/host.py verify
```

The installer starts a user service on `127.0.0.1:8790`. The check uses temporary records, so you can confirm access rules before importing your own files.

| What the check asks for | Expected result |
| --- | --- |
| The pickup notice for this customer | `pickup` → **Thursday** |
| The team's internal price sheet | `wholesale` → **withheld** |
| A customer notice for a different project | `other_project` → **withheld** |
| Access without a token | `unauthenticated` → **401** |

[Import a document](DEPLOY.md#3-ask-about-a-document) · [Open the desk over SSH](docs/LOCAL-INBOX.md#open-your-private-desk) · [Upgrade or roll back](CHANGELOG.md)

<details>
<summary><strong>Deploy with a coding agent</strong> · Copy this request</summary>

> Use my regular SSH account to install https://github.com/1235357/weflow-harness at tag `self-host-v1.0.0`. Read AGENTS.md and DEPLOY.md first. Preserve existing services and data. Keep the listener on loopback. Verify customer pickup, internal prices, cross-project access and missing authentication with sample documents. Report the commit, service PID, listener and whether the service persists after logout. Keep the token on the server. Leave live chat accounts disconnected.

[Server prerequisites and troubleshooting](DEPLOY.md) · [Instructions for agents](AGENTS.md)

</details>

## When a reply goes missing

**Grass** is a private deployment of this design for team chats on WeChat. A teammate asks if a report is ready. The assistant submits a reply under `r1`, then loses the connection. A receipt arrives marked *sent*. Should it try again?

[Change the receipt](https://1235357.github.io/weflow-harness/#reply-replay) and watch the decision change. A receipt for `r2` tells us nothing about `r1`. Even when the ID matches, the sender must confirm the room, the text and the send mode. Only the recipient can tell us whether they read the reply.

<a id="can-a-running-service-restart"></a>

| What went wrong? | What you can reproduce locally |
| --- | --- |
| [The connection dropped](docs/DEPLOYMENT-STORY.md) | Compare six receipts for one queued reply. |
| [An adapter raised an error](docs/DEPLOYMENT-STORY.md#one-error-two-different-moments) | See how a retry can enter the same adapter twice. |
| [A running service lost its launcher](docs/CASE-RESTART.md) | Change one filename and check what the next start would need. |

The examples use fictional data. The Linux installer provides document search and a local inbox. Live WeChat access requires a separate account, gateway and delivery integration.

[English and Chinese walkthrough](docs/INTERVIEW.zh-CN.md) · [Source for the receipt replay](examples/receipt_replay.py)

## Explore the architecture

The server fixes the project and role before it prepares an answer. A matching phrase in a private document cannot grant access to it. If the search finds too little evidence, the assistant leaves the question unanswered.

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/self-host-mobile.svg">
  <img alt="A local request passes through the server’s access rules and SQLite search. The result is a cited excerpt or no answer." src="docs/figures/self-host.svg">
</picture>

<a id="yesterdays-answer-or-todays-notice"></a>

<details>
<summary><strong>Yesterday’s answer or today’s notice?</strong> · Trace the request ID through SQLite</summary>

The [inbox](deploy/inbox.py) reserves an ID before it searches. An exact repeat returns the saved state. Reusing that ID for a different question returns HTTP 409. After 24 hours the next inbox operation clears the answer and keeps its ID reserved.

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/reply-path-mobile.svg">
  <img src="docs/figures/reply-path.svg" alt="A new ID starts a search. A repeat reads the saved answer. Changing the question under the same ID causes a conflict.">
</picture>

[Run the comparison](docs/DEPLOYMENT-STORY.md#saved-answer) · [Use the API](docs/LOCAL-INBOX.md#connect-a-local-client)

</details>

<details>
<summary><strong>Inside the Python library</strong> · Retrieval, memory, tools and delivery</summary>

The [self-host preview](CHANGELOG.md) uses the document search and inbox. The wider Python library reports version **6.3.0**. Start with the [architecture explorer](https://1235357.github.io/weflow-harness/figures/weflow-architecture.archify.html) or follow a decision into the code.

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
