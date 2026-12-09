# WeFlow-Harness v6.0.0

**Open-Source Decoupled Super-Agent Harness (`Grass Agent <-> PowerContext Data Hub <-> Spartina Forge`)** combining `oceanbase/powercontext` federated organization memory (`Scope`, SHA-256 `Source` dedupe, `Artifact@Revision`, atomic `handoff/<artifact>@<rev>`, FTS5 + CJK bigrams + `bge-m3` hybrid recall, `group:家` ACL isolation), dual-node `262,144`-context `Qwen3.8-Flash-Next` hot-failover routing, passwordless campus-LAN Swiss/Forest-Ink UX (`dsh-guizang-design`), `Tencent/LoopForge` 5-stage 0-token verification gates, `aliyun/ai-agent-handbook` Context Compiler & AgentOps Flywheel, Concurrent Git Worktree AST healing, and pure Win32/UIA personal WeChat driving.

[![Version](https://img.shields.io/badge/version-6.0.0-002FA7)](pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-2E6B4F)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0-lightgrey)](pyproject.toml)

---

## What Changed in v6.0.0 (V0.2 Peer Decoupling + PowerContext)

1. **Decoupled Peer Architecture (`Grass <-> PowerContext <-> Forge`)**:
   - **Grass Peer (`Read / Query / Summarize / Report / Notify / Deliver`)**: Connects WeChat groups (`@雨影`), 1:1 DMs, CRM pulse cards, and `org_context_recall`, without ever mutating B2B/C2C repositories.
   - **Forge Peer (`Plan / Edit / Build / Verify / Merge / Deploy`)**: Executes 24/7 development, LoopForge objective script gates, 5-tab Studio asset production, and atomic handoff execution.
   - **PowerContext Data Hub (`weflow/power_context/engine.py`)**: Shared federated memory backed by SQLite WAL, FTS5 + CJK bigram lexical indexing, optional CPU `bge-m3` semantic reranking, SHA-256 deduplicated `Sources`, monotonic `Artifact@Revision` snapshots, atomic single-winner `Handoffs`, and strict `group:家` enterprise ACL isolation.
2. **Dual-Node `262K` Qwen3.8 Hot-Failover Fabric**:
   - Converged `.18:19443` (`Qwen3.8-Flash-Next FP4`, `262,144` ctx) and `.141:18085` (`Qwen3.8-Flash-Next-UD-Q5_K_XL` heterogeneous RTX A5000 + 250 GiB DDR5, `262,144` ctx + Vision) with cache-invalidated hot switching (`flash_primary` <-> `a5000_primary`).
3. **Swiss Daylight / Forest-Ink / Midnight-Ink Console UX & SSR First-Paint**:
   - Applied `op7418/dsh-guizang-design` Swiss tokens (`#fafaf8` / `#f0f0ee` / `#002fa7` default, `#f5f1e8` / `#2e6b4f`, warm `#171513` / `#d4a04a`), campus-LAN passwordless access (`GRASS_AUTH_REQUIRED=0`), eager video covers, and 110s `AbortController` Q&A resilience.
4. **Editable Architecture Diagrams (`docs/diagrams/*.drawio`)**:
   - [`01-spartina-org-architecture.drawio`](docs/diagrams/01-spartina-org-architecture.drawio)
   - [`02-grass-forge-powercontext-dataflow.drawio`](docs/diagrams/02-grass-forge-powercontext-dataflow.drawio)
   - [`03-weflow-harness-decoupling-patterns.drawio`](docs/diagrams/03-weflow-harness-decoupling-patterns.drawio)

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

- Full technical design reference (v6.0.0): [`weflow_harness_the_grass_agent.md`](weflow_harness_the_grass_agent.md)
- Editable diagrams: [`docs/diagrams/`](docs/diagrams/)
- License: Apache-2.0 (Zhentong Ye & Yingda Yu)
