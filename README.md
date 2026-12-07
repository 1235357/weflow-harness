# WeFlow-Harness v4.4 (`The Grass Agent` ↔ `Spartina Forge` ↔ `4-Tier RBAC RAG` ↔ `Multimodal Co-Edit Studio` ↔ `AST Concurrent Git Pool`)

> **Production-Grade Super-Agent Harness** empowering existing models (rather than premature fine-tuning) with:
> - **Pillar 1 (`weflow/rag/`)**: 4-Tier Fail-Closed RBAC Hybrid RAG (`public_client`, `welcoming_showcase`, `private_company`, `internal_dev`), Toonflow Provenance Locking (`user_fact > verified_system > ai_candidate`), calibrated 0-token Hard Abstention Gate, deterministic Hard Constraints & Post-Gen Numeric Faithfulness.
> - **Pillar 2 (`weflow/media/` & `.18` Forge Studio)**: Multi-GPU ComfyUI SOTA Router (`Z-Image-Turbo`, `Qwen-Image-2512`, `Qwen-Image-Edit-2511 FP8`, `FireRed-Image-Edit-1.1`), Playwright Chromium HTML/CSS editorial posters & Xiaohongshu 3-slide carousels, and Two-Stage Vision Understanding + Post-Render Visual QC.
> - **Pillar 3 (`weflow/distribution/`)**: Cross-Platform Social Publishing Compliance & Adapters (WeChat OA `25`, Xiaohongshu `29`, Instagram `03`, Pinterest `08`, LinkedIn `01` Image Upload) + LoopForge Queue-Depth Watermark Brake.
> - **Pillar 4 (`weflow/git_pool/`)**: Multi-Agent Concurrent Git Worktrees + Spec-First Footprint Leases + **Cross-File Python AST Semantic Arity Gate** + Bors Sequential Rebase / 0-Token Test Gate / Conflict-Heal Packet Merge Queue.

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-green.svg)](LICENSE)
[![Tests: 20/20 E2E](https://img.shields.io/badge/tests-20%2F20_E2E-brightgreen.svg)](tests/)

---

## Why WeFlow-Harness v4.0?

Most WeChat/IM AI projects stop at **"Gateway + Prompt Wrapper"**, which solves less than 15% of real B2B production pain:
- **Customer "Cold-Read" Failure**: Clients receive 600-word stack traces, fragmented multi-bubble replies collide with in-flight turns, or internal company/R&D facts leak into external client groups.
- **Tool & Context Overload**: Dumping 90+ MCP tool schemas into a 3,000-token context window causes models to hallucinate dates or skip tools.
- **Polling & Model Fragility**: Blocking 15s polling against coding backends wastes worker threads, and single-endpoint LLMs break whenever a campus VPN tunnel reconnects.
- **Expensive Media Chaos**: Calling image/video generators (ComfyUI / Video MCP) as plain functions breaks character consistency and re-renders entire episodes on a single-shot edit.

**WeFlow-Harness v4.0** solves all four structurally inside a modular, zero-external-dependency Python core paired with live `.18` (`The Forge` + `The Grass Agent`) & `.141` (`Strata Qwen4-35B-A3B`) production infrastructure.

---

## Core Architecture (v4.0)

```text
External IM / GitHub / Cron Sources
   │
   ▼
[1. Pipeline Layer]       weflow/pipeline/
   ├─ AdaptiveBurstDebouncer (DM multi-bubble coalescing + preemption epoch)
   ├─ ReplyDAGCompiler       (Causal quote-chain + ambient group locality)
   └─ EvalPipeline           (DeepSeek Fast-Path Gate + 2-Stage Slow-Path Assessment
                              + Observe/Auto/Off modes + Mandate Wakeup Re-Verification)
   │
   ▼
[2. Orchestration Layer]  weflow/orchestration/
   ├─ RouterWorkerHub        (Persistent <30-word Router + Concurrent Workers
   │                          + Many-to-Many Subscription Fast-Path + Worker Handback)
   ├─ InlineSpillGraph       (Bounded Inline preview + Disk Spill + Chain-of-Recall)
   ├─ RoleToolPruner         (Strict-intersection pruning: 96 tools -> 10-22 scoped tools)
   └─ ChannelGuard           (100-word IM cap, Speculative Silent Execution, 4 strict purposes)
   │
   ▼
[3. Governance & Media]   weflow/memory/ & weflow/media/
   ├─ RBACMemoryFirewall     (Public_Client / Private_Company / Internal_Dev hard isolation)
   └─ ToonflowMediaCanvas    (Immutable Asset Anchors + DAG Stale Propagation
                              + Task-Identity Media State Machine for ComfyUI :8400)
   │
   ▼
[4. Forge & LLM Bridge]   weflow/forge_bridge/
   ├─ FailoverRouter         (Tier 1 Campus Qwen3.8-Flash-Next 262K xhigh
   │                          -> Tier 2 .141 A5000 Strata Qwen4-35B-A3B 256K+MTP
   │                          -> Tier 3 .18 Local Qwen3.8-27B / Qwen3-Coder 32K)
   └─ Google A2A + MCP Bus   (/.well-known/agent.json, /a2a/tasks/send,
                              HMAC-SHA256 /a2a/webhook push, /v1/chat/completions proxy)
```

---

## Quick Start & Verification

```bash
# Run the complete 20-scenario v4.4 E2E suite (zero external dependencies)
python -m pytest tests/ -v
```

## Full Technical Documentation

- **[weflow_harness_the_grass_agent.md](weflow_harness_the_grass_agent.md)** — Complete v4.0 Architecture & Engineering Bible (including B2B Customer Cold-Read analysis, DeepSeek Harness + Toonflow synthesis, Strata Qwen4-35B-A3B deployment architecture, and live `.18` Forge ↔ Grass production integration).
- **[可参考的技术博客.md](可参考的技术博客.md)** — Curated technical reference corpus (Super Agent 5 Traits, DeepSeek `dsh-superagent` Parts 1–3, Toonflow).
- **[LLM 本地部署博客.md](LLM%20本地部署博客.md)** — Proven Strata `Qwen4-35B-A3B` 24GB VRAM + 256K Context + MTP local deployment recipe.
