# WeFlow-Harness v6.2.0

**Open-Source Decoupled Super-Agent Harness (`Client Agent <-> PowerContext Data Hub <-> Control Plane`)** combining `oceanbase/powercontext` federated organization memory (`Scope`, SHA-256 `Source` dedupe, `Artifact@Revision`, atomic `handoff/<artifact>@<rev>`, FTS5 + CJK bigrams + `bge-m3` hybrid recall, two-way isolated personal scope ACL), **standard MCP `readOnlyHint` annotations across stdio + HTTP**, **pre-early-return read-only `RoleToolPruner`**, **fail-closed `AgentReportDispatcher` with deterministic `compute_relative_run_at` & anti-echo guards**, **honest `classify_crm_telemetry` badges**, **protocol-agnostic `TransportAdapter` decoupling** (`Win32UIATransportAdapter` zero-hook + `WeComExternalGroupAdapter`), **Multimodal Sticker Vision**, and **3-mode group memory (`20..100` turns)**.

[![Version](https://img.shields.io/badge/version-6.2.0-002FA7)](pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-2E6B4F)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0-lightgrey)](pyproject.toml)

---

## What Changed in v6.2.0 (Phase AA — Read-Only MCP Annotations, Scheduled Agent Synthesis, Unified Sidebar UX & Honesty Telemetry)

1. **Audited MCP `readOnlyHint` Registry (`weflow/forge_bridge/mcp_readonly_registry.py` & `weflow/mcp_server.py`)**:
   - `MCPReadOnlyAnnotationRegistry` attaches `annotations: {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}` to explicitly audited read-only tools and fails closed to `{"readOnlyHint": False}` for all mutating/unlisted tools without mutating raw schema dicts (`WeFlowMCPServer` retains 30 annotated tools).
2. **Pre-Early-Return Tool Pruning & Two-Way Scope Isolation (`weflow/orchestration/context_cache.py`, `weflow/power_context/engine.py`)**:
   - `RoleToolPruner.prune(..., read_only_tools_only=True, read_only_tools=...)` filters out write tools *before* small-pool threshold or inventory early returns, extends relative-time and org R&D reporting rules, and excludes bare `"功能"` from dumping the entire inventory.
   - `PowerContextEngine._resolve_scopes` enforces strict two-way isolation (`group:家` cannot escape into enterprise scopes, and enterprise or omitted `caller_scope` strips isolated personal scopes fail-closed).
3. **Agent-Driven Scheduled Report Dispatcher & CRM Telemetry Honesty (`weflow/orchestration/agent_report_dispatcher.py`)**:
   - `compute_relative_run_at` converts finite `delay_minutes` / `delay_seconds` deterministically into timezone-aware ISO timestamps (rejecting booleans, NaN, inf, and out-of-range delays).
   - `AgentReportDispatcher` enforces `acl_checker` *before* Agent synthesis, rejects empty or thinly wrapped echoes via `is_verbatim_echo`, and marks permanent failures fail-closed without retrying or sending.
   - `classify_crm_telemetry` prevents mock `demo-*` accounts and `blocked` (`401 UNAUTHORIZED`) endpoints from displaying false `0 / 100` production metrics.
4. **Editable Architecture Diagrams (`docs/diagrams/*.drawio`)**:
   - [`01-spartina-org-architecture.drawio`](docs/diagrams/01-spartina-org-architecture.drawio)
   - [`02-grass-forge-powercontext-dataflow.drawio`](docs/diagrams/02-grass-forge-powercontext-dataflow.drawio)
   - [`03-weflow-harness-decoupling-patterns.drawio`](docs/diagrams/03-weflow-harness-decoupling-patterns.drawio)
   - [`04-multimodal-sticker-memory-transport.drawio`](docs/diagrams/04-multimodal-sticker-memory-transport.drawio)
   - [`05-agent-first-mcp-readonly-and-scheduler.drawio`](docs/diagrams/05-agent-first-mcp-readonly-and-scheduler.drawio) *(New in v6.2.0)*

---

## Architecture Overview

```mermaid
flowchart LR
    GRASS["Grass Peer (:8900)\nRead / Summarize / @雨影 / CRM"] <-->|"org_context_recall & Handoffs"| PC["PowerContext Hub\nScopes + Sources + Artifact@Rev\nFTS5 + CJK + bge-m3 + group:家 ACL"]
    PC <-->|"MCP + REST + Auto-Commit"| FORGE["Spartina Forge (:3001 / :8767)\nLoopForge 5-Ring SOP + Studio 5-Tab"]
    FORGE -->|"flash_primary <-> a5000_primary"| LLM["Dual 262K Qwen3.8\n.18:19443 <-> .141:18085"]
    EDGE["Windows Thin Edge\nedge_heartbeat.py (<1MB) + Win32 UIA"] --> GRASS
```

---

## Core Modules (`16 Pillars`)

| Pillar | Module | Engineering Guarantee |
| :--- | :--- | :--- |
| **1–15. Hybrid RAG, Studio, Social, Git Pool, LoopForge, EGM, WeChat, Handbook, AgentOps, C-End, Commerce, Node-15** | `weflow/rag/`, `multimodal/`, `distribution/`, `git_pool/`, `egm/`, `wechat/`, `context_compiler/`, `agentops/`, `c_end_studio/`, `commerce/`, `ecosystem/`, `aigc_bridge/`, `super_harness/` | Zero-dependency Windows thin edge, 4-tier RBAC RAG, Real-Photo SHA-256 lock, concurrent worktree AST healer, 0-token objective gates, pure Win32/UIA WeChat automation. |
| **16. PowerContext Federated Context & Handoff Engine (New in v6.0.0)** | [`weflow/power_context/engine.py`](weflow/power_context/engine.py) | `Scope` ACLs (`group:家` isolated), SHA-256 `Source` dedupe, monotonic `Artifact@Revision`, atomic `claim_handoff` conflict detection, FTS5 + CJK + `bge-m3` recall within token budget. |

---

## Quickstart

```bash
# Editable install (Python >= 3.10)
pip install -e ".[dev]"

# Run the unit test suite (incl. v6.0.0 PowerContext isolation & handoff tests)
python -m pytest -q tests

# Run interactive quickstart demo
python examples/quickstart_demo.py
```

### Quick PowerContext Usage Example

```python
from weflow import PowerContextEngine

pc = PowerContextEngine(".weflow/power_context.sqlite3")
pc.commit_artifact(
    "hongmeiren-release",
    "project:hongmeiren",
    "project_snapshot",
    "红美人视觉交付 v1",
    "完成原图锁定与小红书 3:4 卡片排版。",
)
ho = pc.create_handoff(
    "project:hongmeiren",
    "hongmeiren-release",
    from_agent="grass",
    to_agent="forge",
    goal="触发小程序打包与回归验证",
)
recall = pc.recall(["project:hongmeiren", "org:spartina"], "红美人 视觉", token_budget=2000)
```

---

## Documentation Index

- Full technical design reference (v6.1.0): [`weflow_harness_the_grass_agent.md`](weflow_harness_the_grass_agent.md)
- Editable diagrams: [`docs/diagrams/`](docs/diagrams/)
- License: Apache-2.0 (Zhentong Ye & Yingda Yu)
