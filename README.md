# WeFlow-Harness

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Live Showcase](https://img.shields.io/badge/Live%20Showcase-GitHub%20Pages-234ccf)](https://1235357.github.io/weflow-harness/)

[Try the five-stage lab](https://1235357.github.io/weflow-harness/lab/index.html) · [Read the field guide](https://1235357.github.io/weflow-harness/guide/index.html)

**WeFlow-Harness v6.3.0** separates desktop messaging, scoped storage and tool selection. Consider a team assistant asked for a customer briefing. It needs to decide which records the caller can see, how much evidence supports an answer and which actions the assistant may propose.

[Search for the cost sheet](https://1235357.github.io/weflow-harness/lab/index.html?stage=search#stage-switcher). The client can search one of four sample records. Select **Try as sales** to keep the same words and search three records. The cost sheet now appears. Choose **Unrelated words** and the search stops for both roles.

The lab runs JavaScript against public samples exported from Python. Its word scores and token counts are simulated. Opening an example from the overview starts that stage with its sample data. Your edits stay in the page. The lab never connects to a chat client, calls a model or publishes a post.

![WeFlow-Harness Architecture](docs/diagrams/01-spartina-org-architecture.svg)

> Editable diagram source: [`docs/diagrams/01-spartina-org-architecture.drawio`](docs/diagrams/01-spartina-org-architecture.drawio) · Subsystem blog & decomposition: [`docs/ARCHITECTURE-BLOG.md`](docs/ARCHITECTURE-BLOG.md) · Architecture baseline: [`weflow_harness_the_grass_agent.md`](weflow_harness_the_grass_agent.md) · Interactive six-chapter guide: see the table below.

---

## What the runtime checks

| Decision | Implementation and limit |
| --- | --- |
| Which messages belong in the briefing? | [PowerContext](weflow/power_context/engine.py) resolves isolated and enterprise scopes. The [ledger](weflow/memory/context_ledger.py) records eligibility separately from the compact prompt. |
| Which results can be ranked? | [HybridRAGStore](weflow/rag/engine.py) scores vectors for authorized records. SQLite returns at most 40 full-text matches across the index. Only IDs in the authorized set enter rank fusion. This cap can hide an eligible match. The browser uses a token-overlap approximation of lexical scores. |
| Which tools appear? | The [MCP server](weflow/mcp_server.py) marks 11 of 34 tools as read-only. The [pruner](weflow/orchestration/context_cache.py) can exclude the other 23 before small-list shortcuts. A direct `tools/call` invokes a registered handler independently of this filter. |
| What counts as delivery? | The [growth registry](weflow/distribution/growth_registry.py) defines 16 platform records. Scheduling checks the stop flag, readiness, approval and quota, then stores a local job. Reconciliation records a supplied post ID or flags an uncertain outcome for manual review. External publication needs independent evidence. |

---

## Diagrams & Six-Chapter Field Guide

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

## Quickstart & Local Verification

### 1. Install dependencies

```bash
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
node --test "weflow_site/lab/tests/*.test.mjs"
```

### 4. Build & preview the static showcase site locally

```bash
python weflow_site/build_site.py --out dist --public
python -m http.server 8791 --bind 127.0.0.1 -d dist
```

Then open `http://127.0.0.1:8791/index.html` (embedded workbench), `http://127.0.0.1:8791/lab/index.html` (standalone Lab), or `http://127.0.0.1:8791/guide/index.html` (6-chapter Field Guide).

---

## License & Attribution

Copyright 2026 Zhentong Ye, Yingda Yu & Spartina Technology. Licensed under the [Apache License 2.0](LICENSE). The [site notices](https://1235357.github.io/weflow-harness/SITE-LICENSE.txt) include the upstream architecture credit. Third-party documentation site typography (`Manrope`, SIL OFL 1.1) and `Archify` figure runtime (`MIT`) notices are bundled under `weflow_site/assets/typography/` and `weflow_site/figures/`.
