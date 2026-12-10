# WeFlow-Harness Architecture (`v6.3.0`): Decoupled Edge Capture, SQLite Data Hub & Fail-Closed Control Plane

> Engineering breakdown of [`Spartina-Technology/weflow-harness`](https://github.com/Spartina-Technology/weflow-harness) (public showcase & 5-stage lab at [`1235357.github.io/weflow-harness`](https://1235357.github.io/weflow-harness/)), compiled around the upgraded Kunling v2 semantic diagram below ([`.drawio` source](diagrams/01-spartina-org-architecture.drawio) · [overview spec](../weflow_harness_the_grass_agent.md)).

![WeFlow-Harness Architecture](diagrams/01-spartina-org-architecture.svg)

---

## 1. Three-Tier Fault Isolation Across 78 Python Modules

`WeFlow-Harness` organizes **20 subpackages** and **6 top-level modules** (**78** Python source files across **16** core pillars) into strictly isolated execution tiers so desktop capture stalls, memory compaction bugs, or misconfigured credentials never cascade across trust boundaries:

1. **Tier 1 — Edge Capture & Protocol Translation (`weflow/edge_heartbeat.py`, `weflow/wechat/`)**:
   - Thin `stdlib python -S` telemetry daemon trims working-set RSS below `1 MB` with PEP 562 lazy package loading (`0` eager `weflow.*` submodules on `import weflow`, `< 85` `sys.modules` entries).
   - `PopoutWindowManager` and `WeChatEventStore` ingest UI Automation deltas and deduplicate events by `(scope_id, sha256)` without hooking processes or reading encrypted local client stores.
2. **Tier 2 — Federated Scope Hub & `.weflow/*.db` Storage (`weflow/power_context/`, `weflow/memory/`, `weflow/rag/`)**:
   - Symmetrical two-way isolation blocks private contexts (`enterprise_access: false, isolated: true`) from reaching corporate workspaces (`org:*`, `project:*`), and blocks enterprise secrets from leaking into private conversations.
   - `LosslessContextLedger` pairs `.weflow/*.db` SQLite WAL storage with daily JSONL receipts and `rsi_eligible=0/1` isolation flags.
3. **Tier 3 — SQL RBAC, MCP Pruner & Zero-Token Gates (`weflow/mcp_server.py`, `weflow/orchestration/`, `weflow/distribution/`)**:
   - Exposes **34** JSON-RPC 2.0 MCP tools (**11** `WEFLOW_PURE_READ_TOOLS` + **23** write tools).
   - Evaluates role SQL permissions **before** full-text / vector ranking (`WHERE domain IN (...)` inside SQLite) and prunes tools via `RoleToolPruner` (`read_only_tools_only` before `threshold <= 20`, failing closed to `[]` if `read_only_tools=None`).

---

## 2. Subsystem Functional Decomposition (Diagram Nodes 1–6)

| Semantic Shape | Node / Component | Source Module | Enforced Contract / Boundary |
| :---: | :--- | :--- | :--- |
| `Process` | **Thin Edge Heartbeat** | `weflow/edge_heartbeat.py` | Lazy stdlib `python -S` observer with `< 1 MB` RAM overhead and zero UIA/SQLite lock contagion |
| `Hexagon` | **Protocol Driver** | `weflow/wechat/transport_adapter.py` | Normalizes UIA + external adapter deltas and passes unique `(scope_id, sha256)` hashes downstream |
| `Rhombus` | **Scope Matrix ACL** | `weflow/power_context/engine.py` | Enforces fail-closed two-way isolation across `org:*`, `project:*`, and private scopes before storage lookup |
| `Cylinder` | **`.weflow/*.db` Hub & Context Ledger** | `weflow/memory/context_ledger.py` | SQLite WAL + FTS5 storage tracking monotonic `rev = 1, 2, ...` handoffs and `rsi_eligible=0/1` isolation |
| `Process` + `Hexagon` | **SQL RBAC + RRF + 34-Tool Pruner** | `weflow/mcp_server.py`, `weflow/rag/rbac_hybrid_rag.py` | SQL domain pre-filter before CJK-bigram BM25/Dense RRF (`k = 60`), calibrated `0.64/4.5` vs `0.35` 0-token abstention, pre-pruning |
| `Document` + `Down Pool` | **Growth Engine, EGM & 5-Stage Lab** | `weflow/distribution/growth_registry.py`, `weflow_site/lab/` | Atomic `BEGIN IMMEDIATE` quota reservation, `EMERGENCY_STOP`, `N/A` honest telemetry, and 5-stage Python-parity browser lab |

---

## 3. Public Sanitization & Verification Commands

```bash
# 1. Regenerate sanitized .drawio XML and pinned Manrope SVGs
python weflow_site/generate_diagrams.py
python weflow_site/render_drawio_svg.py

# 2. Verify fixture parity, Tier-A/Tier-B hygiene, and all 114+ tests
python weflow_site/export_lab_fixtures.py --check
python -m pytest -q tests

# 3. Build static showcase + check light-mode & link integrity
python weflow_site/build_site.py --out dist --public
```
