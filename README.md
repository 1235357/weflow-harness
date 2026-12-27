# WeFlow Harness

**Run a private document assistant on one Linux server. Recover the same reply after a disconnect.**

[Deploy on Linux](DEPLOY.md) · [中文部署](docs/SELF-HOST.zh-CN.md) · [Try the browser lab](https://1235357.github.io/weflow-harness/lab/index.html?stage=search#stage-switcher) · [Grass deployment story](docs/DEPLOYMENT-STORY.md) · [English / 中文 walkthrough](docs/INTERVIEW.zh-CN.md)

A customer asks when a parcel will be ready. The sales team has the date in a spreadsheet alongside wholesale prices. Which source should the assistant quote? WeFlow Harness gives you a small, self-hosted service for testing that decision with your own documents. The wider Python package includes chat adapters, context management, tool selection and delivery tracking.

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/self-host-mobile.svg">
  <img alt="A local request enters WeFlow. The server fixes permissions before SQLite searches the team's documents. It returns cited excerpts or declines to answer." src="docs/figures/self-host.svg">
</picture>

[Portrait](docs/figures/self-host-mobile.svg) · [Edit in draw.io](docs/figures/self-host.drawio) · [Edit in Excalidraw](docs/figures/self-host.excalidraw) · [Generate both sizes](scripts/draw_self_host.py)

## Start on one server

Use a regular SSH account on Ubuntu with Git, Python 3.10+, SQLite FTS5 and a systemd user session. The default service listens on loopback, requires a local token and runs without a model key. No application port needs to be opened to the internet.

```sh
git clone https://github.com/1235357/weflow-harness.git
cd weflow-harness
bash deploy/linux.sh
python3 -I deploy/host.py verify
```

Look for **Thursday** in the sample answer. The same check withholds a staff price sheet and a memo from another project. A request without the token gets HTTP 401. [Import a file, attach a local model or keep the service running after logout](DEPLOY.md).

**Deploying with a coding agent?** Give it this [runbook](DEPLOY.md) and access to the target VM. It can verify the installation with synthetic documents before you import anything.

## Yesterday’s answer or today’s notice?

On Monday the agent answered “Thursday.” On Tuesday the notice changed to Friday. A customer wants the new date. A teammate needs to know what the agent said yesterday. Use **Ask once** for the new notice or **Look up** with the original request ID for the saved reply.

[Open the private desk over SSH](docs/LOCAL-INBOX.md) · [See the API](docs/LOCAL-INBOX.md#connect-a-local-client) · [Version and upgrade notes](CHANGELOG.md)

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/reply-path-mobile.svg">
  <img src="docs/figures/reply-path.svg" alt="A new ID starts a search. Repeating it reads the saved answer. Changing the question under the same ID returns a conflict.">
</picture>

[Edit in draw.io](docs/figures/reply-path.drawio) · [Edit in Excalidraw](docs/figures/reply-path.excalidraw)

## When a reply goes missing

**Grass is a private production deployment of this design.** A team member asks whether a report is ready. The agent sends its reply, then the connection drops. One person wants to try again. Another has found a receipt marked *sent*. Does it belong to this reply?

[Change the receipt](https://1235357.github.io/projects/weflow-harness.html#deployment-replay) or run the same comparison locally from the checkout.

```sh
python3 -I -S examples/receipt_replay.py
```

| The agent is waiting for r1 | What the receipt establishes |
| --- | --- |
| r1 · unknown | The original request still needs a status check. |
| r2 · sent | A different request has a send record. Keep r1 open. |
| r1 · sent, matching room and text | The gateway recorded a send. Only the recipient can confirm reading it. |

The [walkthrough](docs/DEPLOYMENT-STORY.md) pairs real dispatch and registry code with a simulated sender. Live chat sessions and outbound delivery require a separate integration. The open distribution contains no production account, message history or deployment settings.

### Can a running service restart?

In one private installation, a desktop helper was still running after its startup file had disappeared. [Follow the observation and reproduce it with temporary files](docs/CASE-RESTART.md). The live service stayed up.

## Explore the architecture

[Switch roles in the browser](https://1235357.github.io/weflow-harness/lab/index.html?stage=search#stage-switcher) to see how a salesperson and a customer can get different results for the same query. This lab runs JavaScript on synthetic records exported from Python. Its scores approximate the runtime. The [field guide](https://1235357.github.io/weflow-harness/guide/index.html) traces six decisions behind the broader v6.3.0 library. The Linux service above exposes one fixed retrieval profile.

| Decision | Implementation and limit |
| --- | --- |
| Which messages belong in the briefing? | [PowerContext](weflow/power_context/engine.py) resolves isolated and enterprise scopes. The [ledger](weflow/memory/context_ledger.py) records eligibility separately from the compact prompt. |
| Which results can be ranked? | [HybridRAGStore](weflow/rag/engine.py) scores vectors for authorized records. SQLite returns at most 40 full-text matches across the index. Only IDs in the authorized set enter rank fusion. This cap can hide an eligible match. The browser uses a token-overlap approximation of lexical scores. |
| Which tools appear? | The [MCP server](weflow/mcp_server.py) marks 11 of 34 tools as read-only. The [pruner](weflow/orchestration/context_cache.py) can exclude the other 23 before small-list shortcuts. A direct `tools/call` invokes a registered handler independently of this filter. |
| What counts as delivery? | The [growth registry](weflow/distribution/growth_registry.py) defines 16 platform records. Scheduling checks the stop flag, readiness, approval and quota, then stores a local job. Reconciliation records a supplied post ID or flags an uncertain outcome for manual review. External publication needs independent evidence. |

---

## Diagrams and field guide

| Chapter | Title | Sanitized Diagram Source | Built Static Page |
| :--- | :--- | :--- | :--- |
| `01` | Decouple the harness before scaling the agents | [`docs/diagrams/01-spartina-org-architecture.drawio`](docs/diagrams/01-spartina-org-architecture.drawio) | `01-decoupled-harness-topology.html` |
| `02` | Scope before score in RBAC hybrid recall | [`docs/diagrams/02-grass-forge-powercontext-dataflow.drawio`](docs/diagrams/02-grass-forge-powercontext-dataflow.drawio) | `02-two-way-scope-isolation-and-rbac-rag.html` |
| `03` | Never delete history to save context | [`docs/diagrams/03-weflow-harness-decoupling-patterns.drawio`](docs/diagrams/03-weflow-harness-decoupling-patterns.drawio) | `03-lossless-context-ledger-and-compaction.html` |
| `04` | Annotations are not enforcement in MCP governance | [`docs/diagrams/05-agent-first-mcp-readonly-and-scheduler.drawio`](docs/diagrams/05-agent-first-mcp-readonly-and-scheduler.drawio) | `04-mcp-readonly-and-pre-prune-gates.html` |
| `05` | Dispatch is not delivery in growth automation | [`docs/diagrams/06-spartina-ecosystem-and-growth-engine-v630.drawio`](docs/diagrams/06-spartina-ecosystem-and-growth-engine-v630.drawio) | `05-atomic-quotas-killswitch-and-honest-telemetry.html` |
| `06` | Self-report is not verification in 0-token CI gates | [`docs/diagrams/04-multimodal-sticker-memory-transport.drawio`](docs/diagrams/04-multimodal-sticker-memory-transport.drawio) | `06-zero-token-gates-egm-and-ci-verification.html` |

Interactive Archify architecture explorers (generated under `weflow_site/figures/`):
- `weflow_site/figures/weflow-architecture.archify.html`
- `weflow_site/figures/growth-dispatch.archify.html`

---

## Develop and verify the library

### 1. Install dependencies in a virtual environment

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]" pillow psutil tzdata
```

### 2. Run the smoke demo and check the Python fixtures

```bash
python examples/quickstart_demo.py
python weflow_site/export_lab_fixtures.py --check
python -m pytest -q tests
```

### 3. Run Browser Lab JS Engine & Design-System tests (`Node 24`)

```bash
node --test "weflow_site/lab/tests/*.test.mjs" tests/console-behavior.test.mjs
```

### 4. Build & preview the static showcase site locally

```bash
python weflow_site/build_site.py --out dist --public
python -m http.server 8791 --bind 127.0.0.1 -d dist
```

Then open `http://127.0.0.1:8791/index.html` (embedded workbench), `http://127.0.0.1:8791/lab/index.html` (standalone Lab), or `http://127.0.0.1:8791/guide/index.html` (6-chapter Field Guide).

---

[Contributing](CONTRIBUTING.md) · [Private data and reporting](SECURITY.md)

## License & Attribution

Copyright 2026 Zhentong Ye, Yingda Yu & Spartina Technology. Licensed under the [Apache License 2.0](LICENSE). The [site notices](https://1235357.github.io/weflow-harness/SITE-LICENSE.txt) include the upstream architecture credit. Third-party documentation site typography (`Manrope`, SIL OFL 1.1) and `Archify` figure runtime (`MIT`) notices are bundled under `weflow_site/assets/typography/` and `weflow_site/figures/`.
