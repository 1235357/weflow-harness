# WeFlow-Harness v6.1.0

**Open-Source Decoupled Super-Agent Harness (`Grass Agent <-> PowerContext Data Hub <-> Spartina Forge`)** combining `oceanbase/powercontext` federated organization memory (`Scope`, SHA-256 `Source` dedupe, `Artifact@Revision`, atomic `handoff/<artifact>@<rev>`, FTS5 + CJK bigrams + `bge-m3` hybrid recall, `group:家` ACL isolation), **protocol-agnostic `TransportAdapter` decoupling** (`Win32UIATransportAdapter` zero-hook + `WeComExternalGroupAdapter` official API foundation), **native Dual-262K Qwen3.8 Multimodal Sticker Vision**, **3-mode group memory (`20..100` turns) with MiniMax-Code segment compaction**, **Staged Deliverable Review Gates (`HMR-P08`)**, and `Tencent/LoopForge` 5-stage 0-token verification gates.

[![Version](https://img.shields.io/badge/version-6.1.0-002FA7)](pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-2E6B4F)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0-lightgrey)](pyproject.toml)

---

## What Changed in v6.1.0 (Phase Z — Multimodal Sticker Vision, 3-Mode Memory & Transport Decoupling)

1. **Zero-Hook Protocol-Agnostic `TransportAdapter` (`weflow/wechat/transport_adapter.py`)**:
   - Explicitly rejects high-risk `native_dll_hook`, `unofficial_ipad_protocol`, and `sqlcipher_db_decrypt` via `FORBIDDEN_PROTOCOLS`.
   - Standardizes on `Win32UIATransportAdapter` for physical desktop UIA + `WeComExternalGroupAdapter` (`ExternalUserID` + native media callbacks) for zero-ban enterprise customer-group scaling.
2. **Multimodal Sticker-to-Image Vision (`weflow/multimodal/sticker_vision.py`)**:
   - `STANDARD_WECHAT_EMOJI_MAP` decodes 100+ standard `[捂脸]`/`[旺柴]` bracket tokens at **0 LLM tokens**.
   - `StickerToImagePipeline` flattens RGBA transparency and packs animated `.gif`/`.webp` stickers into multi-frame horizontal PNG contact sheets (`<= 512px`).
   - `DualQwenVisionClient` routes natively across `.18:19443` and `.141:18085` 262K Qwen3.8 Vision with `max_tokens >= 640` and reasoning-token awareness.
3. **3-Mode Group Memory (`20..100` Turns) & Segment Compaction (`weflow/context_compiler/segment_compactor.py`)**:
   - Supports `shared_group`, `per_member`, and `hybrid_dual_track` with configurable `20..100` turn retention and MiniMax-Code cache-friendly `compact_history_segments` (prefix summary + verbatim recent `tail_keep`).
4. **Editable Architecture Diagrams (`docs/diagrams/*.drawio`)**:
   - [`01-spartina-org-architecture.drawio`](docs/diagrams/01-spartina-org-architecture.drawio)
   - [`02-grass-forge-powercontext-dataflow.drawio`](docs/diagrams/02-grass-forge-powercontext-dataflow.drawio)
   - [`03-weflow-harness-decoupling-patterns.drawio`](docs/diagrams/03-weflow-harness-decoupling-patterns.drawio)
   - [`04-multimodal-sticker-memory-transport.drawio`](docs/diagrams/04-multimodal-sticker-memory-transport.drawio) *(New in v6.1.0)*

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
