# WeFlow-Harness v5.1.0

**Production Super-Agent Harness Framework fusing DeepSeek `dsh-superagent`, Toonflow Multimodal Asset Governance, 4-Tier Fail-Closed RBAC Hybrid RAG, Governed Multi-Platform Social Publishing, Multi-Agent Concurrent Git Worktree Auto-Healing, Elephant-Goldfish Method (`EGM`) Verification Gates, and Pure-Win32/UIA Personal WeChat Super-Driver.**

[![Version](https://img.shields.io/badge/version-5.1.0-1E6F5C)](pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0-lightgrey)](pyproject.toml)
[![Tests](https://img.shields.io/badge/tests-43%20passed-brightgreen)](tests/)

---

## Why WeFlow-Harness v5.1?

Deploying powerful local or cloud LLMs (`Qwen3.8`, `Qwen4-35B-A3B 1M Strata`, `DeepSeek`, `vLLM`, `llama.cpp`) solves **token generation**, not **production trustworthiness or cross-platform execution**. Raw models still hallucinate unverified commercial facts, leak internal context across customer channels, generate cheap/unverified marketing graphics without platform compliance, and collide when multiple coding agents edit the same Git repository concurrently.

**WeFlow-Harness v5.1.0** wraps any OpenAI-compatible LLM, CLI agent, or IM assistant (*The Grass Agent* <-> *Spartina Forge*) with deterministic, runnable runtime pillars plus an **OpenAI-Compatible Harness Proxy (`weflow serve`)**, **JSON-RPC 2.0 MCP Server (`weflow mcp`, 18 tools)**, **Personal WeChat HTTP Gateway (`weflow wechat-gateway`)**, and **Unified CLI (`weflow`)**:

| Pillar | Module | Core Engineering Guarantees |
| :--- | :--- | :--- |
| **1. 4-Tier Fail-Closed RBAC Hybrid RAG & Hard Guardrails** | `weflow/rag/engine.py` | SQLite WAL + FTS5 CJK-Bigram BM25 + OpenAI `/v1/embeddings` (`bge-m3`) Hybrid RRF; SQL-level pre-scoring isolation (`public_client`, `welcoming_showcase`, `private_company`, `internal_dev`); Toonflow Provenance Lock (`user_fact > verified_system > ai_candidate`); **0-Token Hard Abstention Gate**; 5 deterministic privacy/pricing/Ad-Law guardrails + Numeric Faithfulness verifier. |
| **2. Closed-Loop Multimodal Studio & Vision Co-Editing** | `weflow/multimodal/studio.py` | Load-balanced Multi-GPU ComfyUI client (`Z-Image-Turbo`, `Qwen-Image-2512` 4-step Lightning, `Qwen-Image-Edit-2511 FP8` co-editing); cryptographic **Real-Photo SHA-256 Anchor Lock (`no_ai_allowed=True`)**; Two-Stage Vision VLM Loop (Understand -> Magazine HTML/Playwright Render -> Visual QC + **Auto-Repair Loop** if score < 85). |
| **3. Governed Multi-Platform Social Publishing Hub** | `weflow/distribution/connectors.py` | SQLite `REVIEW_REQUIRED` ledger + Queue-Depth Watermark Brake (`NOOP_WATERMARK_BRAKE`); WeChat OA `/cgi-bin/draft/add` + mandatory AI-content disclosure; Xiaohongshu <=20-char/Ad-Law validator + **1-Click Creator Studio Pack**; Instagram Graph v22.0 3-step container; LinkedIn 2-step binary upload; Pinterest v5. |
| **4. Concurrent Multi-Agent Git Worktree Auto-Healer** | `weflow/git_pool/coordinator.py` | **Interface-Contract Pinning**; isolated `git worktree` leases (`agent/<id>/<task>`) with path & AST symbol overlap tracking; Peer Commit Broadcast Feed; `git merge-tree` + **Cross-File Python AST Semantic Arity Gate**; Bors sequential rebase + 0-token test gate; **Autonomous 3-Way LLM + AST + Pytest Conflict-Healer**. |
| **5. Event-Driven IM & LoopForge RSI Governance** | `weflow/pipeline/`, `weflow/orchestration/`, `weflow/forge_bridge/` | DeepSeek `dsh-superagent` Fast-Path Gate (`OBSERVE / AUTO / OFF`), Adaptive DM Debouncer, Reply-DAG Compiler, `<100`-word IM Channel Guard, Inline & Spill Chain-of-Recall, 3-Tier 1M Failover LLM Router, Google A2A HMAC Bus, and LoopForge 0-Token Subprocess Gate RSI. |
| **6. Elephant-Goldfish Method (`EGM`) Verification Harness** | `weflow/egm/` | Self-contained design & implementation manifest freezing (`sha256` digests), stripped cold-review packet builder (`concepts.md` isolated), independent readiness & completion cryptographic receipts (`EGMGateError` fail-closed on dirty/unverified evidence). |
| **7. Pure-Win32/UIA Personal WeChat Super-Driver** | `weflow/wechat/` | Safe desktop client automation (`Weixin.exe` 4.x Qt / UIA + Win32), visual/UIA anchor cascade, anti-ban rate/jitter/quiet-hours/circuit-breaker governor, **hard financial-action block** (`FORBIDDEN_FINANCIAL`), **strict redlines (zero DB decryption / zero SQLCipher key extraction / zero DLL or memory hooks)**, `GrassGatewayAdapter`-compatible HTTP gateway (`weflow wechat-gateway`), and live non-intrusive client probe (`weflow wechat-probe`). |

### Live Private Production Reference: **Spartina Forge**
**Spartina Forge** serves as the live private cluster deployment of **WeFlow-Harness** across `.18` (`10x RTX 3090`, Forge Control Plane + OpenCode 262K + Grass Agent) and `.141` (`RTX A5000`, 1M Native Strata inference):
- **3-Tier Failover LLM Bus** (`flash_primary` / `a5000_primary` modes with strict Jinja system-message coalescing and context-overflow failover)
- **EGM Completion Gates** wired into Forge API, OpenCode executors, and Grass Agent A2A/MCP runtime
- **Studio Console UI** (`/`, `/progress`, `/tasks`, `/infra`, `/opencode`, `/distribution`) with light/dark theme tokens and bounded OpenCode SSE proxy

---

## Architecture Overview

```mermaid
flowchart TB
    subgraph Clients["Any Agent / Client Surface"]
        IM["IM Channels (WeChat / Feishu / Grass)"]
        IDE["OpenCode / Claude Code / Codex (MCP)"]
        API["OpenAI SDK Clients (/v1/chat/completions)"]
    end

    subgraph Harness["WeFlow-Harness v5.1 Runtime"]
        Proxy["HarnessedAgentProxy (weflow serve)\nweflow-rag-* | weflow-agent-publisher"]
        MCP["WeFlowMCPServer (weflow mcp)\n18 Stdio / Streamable-HTTP Tools"]
        RAG["Pillar 1: 4-Tier Fail-Closed RBAC RAG\nFTS5 CJK BM25 + Dense Vector RRF + 0-Token Abstain"]
        Studio["Pillar 2: Multimodal Vision & Poster Studio\nComfyUI Pool + Real-Photo Lock + VLM Auto-Repair"]
        Dist["Pillar 3: Social Distribution Hub\nWeChat OA / XHS Pack / IG / LinkedIn + Approval Gate"]
        GitPool["Pillar 4: Concurrent Git Coordinator\nWorktree Leases + Cross-File AST + 3-Way LLM Healer"]
        EGM["Pillar 6: EGM Verification Harness\nSpec Freeze + Cold-Review Packet + Fail-Closed Receipts"]
        WeChat["Pillar 7: Personal WeChat Super-Driver\nPure Win32/UIA + Anti-Ban + Financial Block"]
    end

    subgraph Backends["Local / Campus Model & Compute Plane"]
        LLM["3-Tier LLM Bus (Qwen3.8-Flash / 1M Strata Qwen4 / Local)"]
        Emb["Embedding Service (/v1/embeddings · bge-m3)"]
        VLM["Vision VLM (Qwen4-VL / OpenAI Vision)"]
        Comfy["Multi-GPU ComfyUI Pool (:8400-:8402)"]
    end

    IM --> Proxy
    API --> Proxy
    IDE --> MCP
    Proxy --> RAG
    Proxy --> Studio
    Proxy --> Dist
    MCP --> RAG
    MCP --> Studio
    MCP --> Dist
    MCP --> GitPool
    RAG --> Emb
    RAG --> LLM
    Studio --> Comfy
    Studio --> VLM
    GitPool --> LLM
```

---

## Quickstart (Zero Mandatory External Dependencies)

Core `weflow-harness` runs out of the box on **Python 3.10+** using stdlib `sqlite3` (FTS5 + WAL), `ast`, `urllib`, and `git`, with optional extras for Playwright Retina rendering and PDF/DOCX extraction:

```bash
# 1. Editable install (core + pytest)
pip install -e ".[dev]"

# Optional extras for Retina Playwright posters & PDF/DOCX ETL:
# pip install -e ".[multimodal,docs,dev]"

# 2. Run the 43-scenario end-to-end verification suite
python -m pytest -v

# 3. Run the 30-second interactive quickstart demo
python examples/quickstart_demo.py
```

---

## CLI Usage (`weflow`)

```bash
# Check runtime RAG, RBAC & Distribution watermark status
weflow status

# Ingest verified brand/product facts with Toonflow `user_fact` Provenance Lock
weflow rag-ingest --project hongmeiren --domain public_client --provenance user_fact \
  --title "象山红美人礼盒售后" --text "顺丰原产地冷链直发，签收24小时内坏果包赔。"

# Query under Fail-Closed RBAC role (`client` | `welcoming` | `sales` | `dev`)
weflow rag-query "红美人礼盒如何发货和售后？" --role client --project hongmeiren

# Produce multi-platform editorial cards + compliant copy & stage REVIEW_REQUIRED drafts
weflow studio-campaign --project hongmeiren --brief "象山红美人精品礼盒产地直发" \
  --platforms xiaohongshu,wechat_oa,instagram,linkedin

# Allocate isolated Git worktrees & heal concurrent 3-way rebase conflicts autonomously
weflow git-allocate --repo /path/to/repo --agent worker_a --task feat_rag --paths app/config.py
weflow git-integrate wt_xxxx --verify-cmd "python -m pytest -q"
weflow git-heal wt_yyyy --verify-cmd "python -m pytest -q"

# Start OpenAI-compatible Harness Proxy (/v1/models & /v1/chat/completions)
WEFLOW_LLM_BASE_URL=http://127.0.0.1:8000/v1 \
WEFLOW_EMBEDDING_URL=http://127.0.0.1:8764/v1 \
weflow serve --host 127.0.0.1 --port 8790

# Freeze EGM spec, strip cold-review packet, and verify completion gate receipt
weflow egm-freeze --root .weflow/egm_demo --kind design
weflow egm-packet --root .weflow/egm_demo --stage implementation
weflow egm-verify --root .weflow/egm_demo --stage completion --issue-receipt

# Probe desktop WeChat (Weixin.exe) safely (pure Win32/UIA, zero DB decrypt) & start local gateway
weflow wechat-probe
weflow wechat-capabilities
weflow wechat-gateway --host 127.0.0.1 --port 8765 --mock
```

---

## Mounting `weflow mcp` in OpenCode / Claude Code / Cursor

```json
{
  "mcpServers": {
    "weflow-harness": {
      "command": "python",
      "args": ["-m", "weflow.cli", "--state-dir", ".weflow", "mcp"],
      "env": {
        "WEFLOW_LLM_BASE_URL": "http://127.0.0.1:8000/v1",
        "WEFLOW_EMBEDDING_URL": "http://127.0.0.1:8764/v1",
        "WEFLOW_VISION_BASE_URL": "http://127.0.0.1:18085/v1",
        "WEFLOW_COMFYUI_ENDPOINTS": "http://127.0.0.1:8401,http://127.0.0.1:8402"
      }
    }
  }
}
```

---

## Repository Structure

```text
weflow/
├── __init__.py                 # Public v5.1.0 API exports
├── cli.py                      # Unified `weflow` CLI entry point
├── harness_proxy.py            # OpenAI-compatible `/v1/chat/completions` Harness Proxy & Autonomous Publisher
├── mcp_server.py               # JSON-RPC 2.0 Stdio MCP Server (18 tools)
├── models.py                   # Core domain dataclasses (Trigger, Ticket, Mandate, MediaAsset, MemoryDomain)
├── rag/
│   └── engine.py               # Pillar 1: 4-Tier Fail-Closed RBAC Hybrid SQLite FTS5 + Dense Vector RAG & Guardrails
├── multimodal/
│   └── studio.py               # Pillar 2: ComfyUI Multi-GPU Pool + Real-Photo Lock + 2-Stage Vision VLM + Editorial HTML/Playwright
├── distribution/
│   └── connectors.py           # Pillar 3: WeChat OA, Xiaohongshu Creator Pack, Instagram v22, LinkedIn, Pinterest + Approval Ledger
├── git_pool/
│   └── coordinator.py          # Pillar 4: Pinned Contracts, Worktree Leases, Cross-File Python AST Gate & 3-Way LLM Conflict-Healer
├── pipeline/                   # DeepSeek Fast-Path Gate, Adaptive DM Debouncer, Reply-DAG Compiler
├── orchestration/              # Router/Worker Hub, <100-word Channel Guard, Inline & Spill Graph, Role Tool Pruner
├── memory/                     # In-memory RBAC Firewall primitives
├── media/                      # Toonflow Asset Anchor & Task-Identity DAG state machine
├── forge_bridge/               # 3-Tier 1M Failover LLM Router, Google A2A HMAC Bus, B2B Co-Driver, LoopForge 0-Token Gate RSI
├── egm/                        # Pillar 6: Elephant-Goldfish Method (EGM) Spec Freeze, Cold Review Packet, Gate & Receipts
└── wechat/                     # Pillar 7: Pure-Win32/UIA Personal WeChat Super-Driver, Anti-Ban Governor & Gateway Server
examples/
└── quickstart_demo.py          # Self-contained runnable demo across RAG, Multimodal Studio, Distribution & MCP
tests/
├── test_weflow_v4_e2e.py       # Core pipeline, A2A, 1M Strata failover, B2B Co-Driver & LoopForge RSI tests
├── test_weflow_v44.py          # Extended workflow governance tests
├── test_weflow_v5_e2e.py       # Production v5 SQLite RAG, Vision Auto-Repair, Distribution Gate, Git Auto-Healer, MCP & CLI E2E tests
├── test_egm_runtime.py         # EGM freeze, stripped packet, readiness & completion gate receipt tests
└── test_wechat_driver.py       # Personal WeChat pure-Win32/UIA driver, anti-ban, financial block & gateway tests
```

## License

Apache License 2.0. Created by Zhentong Ye & Yingda Yu.
