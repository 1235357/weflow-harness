# WeFlow-Harness

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Live Showcase](https://img.shields.io/badge/Live%20Showcase-GitHub%20Pages-234ccf)](https://1235357.github.io/weflow-harness/)

> **Live Interactive Showcase & 5-Stage Browser Lab:** [https://1235357.github.io/weflow-harness/](https://1235357.github.io/weflow-harness/) (6-chapter Field Guide, collision-free Draw.io architecture figures, Archify viewers, and Python-parity Interactive Lab).

**WeFlow-Harness (`v6.3.0`)** is a decoupled multi-agent runtime and verification harness separating desktop messaging adapters, local storage hubs, and fail-closed orchestration gates. It organizes **20 subpackages** and **6 top-level modules** (**26** top-level Python units, **7** top-level `.py` files including `__init__.py`, **78** Python source files total) across **16 architectural pillars**, exposing **34 MCP tools** (**11** `WEFLOW_PURE_READ_TOOLS` read-only + **23** write/mutation) and **16 Growth distribution platforms**.

Original `WeFlow-Harness` and `Spartina Forge` architectural foundation by **Yingda Yu** & contributors (`Apache-2.0`).

![WeFlow-Harness Architecture](docs/diagrams/01-spartina-org-architecture.svg)

> Editable diagram source: [`docs/diagrams/01-spartina-org-architecture.drawio`](docs/diagrams/01-spartina-org-architecture.drawio) · Subsystem blog & decomposition: [`docs/ARCHITECTURE-BLOG.md`](docs/ARCHITECTURE-BLOG.md) · Architecture baseline: [`weflow_harness_the_grass_agent.md`](weflow_harness_the_grass_agent.md) · Interactive six-chapter guide: see the table below.

---

## Key Architectural Guarantees

1. **Decoupled Three-Tier Runtime (`weflow/`)**:
   - **Edge Plane**: Thin Windows telemetry heartbeat (`weflow/edge_heartbeat.py`), offload router (`weflow/edge_offload.py`), and Win32/UIA personal client adapter (`weflow/wechat/`) isolated from GPU stalls and database decryption.
   - **Hub Plane**: `PowerContextEngine` (`weflow/power_context/`) and `LosslessContextLedger` (`weflow/memory/context_ledger.py`) enforce symmetric two-way isolation (`enterprise_access: false, isolated: true`), blocking personal/private scopes from enterprise queries while isolating private callers from corporate data.
   - **Control Plane**: `WeFlowMCPServer` (`weflow/mcp_server.py`) runs JSON-RPC 2.0 `initialize`, `tools/list`, and `tools/call` with `MCPReadOnlyAnnotationRegistry` and `RoleToolPruner` (`read_only_tools_only` pre-filtering before `threshold=20`), plus `ConcurrentGitCoordinator` AST/arity merge gates (`weflow/git_pool/`) and `GrowthDistributionRegistry` (`weflow/distribution/growth_registry.py`) atomic quota reservations, kill-switch halting, and `N/A` telemetry reporting.
2. **PEP 562 Lazy Footprint (`weflow/__init__.py`)**: Importing `weflow` triggers `0` eager `weflow.*` submodules and stays below `85` `sys.modules` entries so thin heartbeats start quickly.
3. **4-Tier Fail-Closed Hybrid RAG (`weflow/rag/`)**: Enforces `ALLOWED_DOMAINS_BY_ROLE` (`client`, `welcoming`, `sales`, `dev`) inside SQL `WHERE domain IN (...)` before BM25/Dense RRF (`k=60`) scoring, applies calibrated `0.64`/`4.5` vs `0.35` 0-token abstention, and enforces monotonic `PROVENANCE_RANK` (`user_fact > verified_system > ai_candidate`).
4. **Static Showcase Site & 5-Stage Browser Lab (`weflow_site/`)**: Zero-dependency ES modules mirroring Python parity across Scope Matrix, RBAC RAG, Context Ledger, MCP Pruner, and Growth Dispatch, paired with sanitized Draw.io SVGs, responsive small-multiple panels, light-theme Archify figures, and a 6-chapter Engineering Field Guide.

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
pip install -e ".[dev]" pillow psutil
```

### 2. Run smoke demo & Python parity tests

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

Licensed under the [Apache License 2.0](LICENSE). Copyright and upstream architectural credit to **Yingda Yu** & contributors. Third-party documentation site typography (`Manrope`, SIL OFL 1.1) and `Archify` figure runtime (`MIT`) notices are bundled under `weflow_site/assets/typography/` and `weflow_site/figures/`.
