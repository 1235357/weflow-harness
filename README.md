# WeFlow-Harness v5.14.0

**Production Super-Agent Harness Framework fusing `aliyun/ai-agent-handbook` (Context Engineering & AgentOps Eval/Evolution Flywheel), DeepSeek `dsh-superagent`, `Tencent/LoopForge`, Toonflow Multimodal Asset Governance, PEP 562 Lazy-Loading & Zero-Dependency Windows Thin-Edge Micro-Daemon (`weflow/edge_heartbeat.py`) + 3-Server Offload Router (`ThinEdgeOffloadRouter`), 4-Tier Fail-Closed RBAC Hybrid RAG, 10-Rule Self-Learning `OwnerIntentBriefClient` (TRAE-Replacement Mission Dispatcher + Outcome Feedback + 10-Field Org Intel + 4-Question `OrgExecutiveBriefBuilder`), Zero-Secret `CredentialHygieneAuditor` & Universal `ForgeZeroSecretGitHubProxy` (`/api/v1/ecosystem/github-repo`) & `ReplyDedupeGuard`, `AgentContinue v4.6.0` (`cea641a`) Smart Auto-Allow Safety Policy (`DotAutoAllowSafetyPolicy`) & Persistent Watchdog Heartbeat CLI, Anti-Flapping 0-Token `ClosedLoopRSIReconciler`, 0-Mutation `ResearchWorktreeAuditor` & Approval-Gated `B2BCrmPulseBuilder`, Live Node-15 `v1.1.0` Dual-Tier 4K/Preview Separation (`wallmock-storefront#17`) & Audio Worker Bridge (`208GB` Pool, `0 MiB` Idle VRAM), Live `.141` RTX A5000 + `250GB` RAM Strata Heterogeneous Inference (`Qwen3.8-Flash-Next-UD-Q5_K_XL` `262K` ctx, `3,514` Hot GPU Slots + `88.87 GiB` Pinned DDR5 RAM + `PLE` RAM + `INT8` KV Streaming + `MTP IQ4_NL` + CPU Vision, `56.3 tok/s`, Backward-Compat `qwen4` Alias), `CosyVoice`/`ACE-Step`/`Whisper`/Video Engine Catalog, `G_4K_RES_STRICT_V2` Preflight Gate, Full Research/AIGC/WeChat Ecosystem Observatory, Spartina Commerce & Growth OS (`3 BUs x 9 Agents`), C-End Digital Product SKU & Series Promo Video Factory, Governed Multi-Platform Social Publishing, Concurrent Git Worktree Auto-Healing, `EGM` Gates, Pure-Win32/UIA Personal WeChat Super-Driver with `SenderIdentityResolver`, Dual-Scope 1:1 DM Isolation & Proactive Event Bus, `GrassRSIDiagnostician`, and External Agent Federation + 24/7 RSI.**

[![Version](https://img.shields.io/badge/version-5.14.0-1E6F5C)](pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0-lightgrey)](pyproject.toml)
[![Tests](https://img.shields.io/badge/tests-85%2B%20passed-brightgreen)](tests/)

---

## Why WeFlow-Harness v5.13?

Deploying powerful local or cloud LLMs (`Qwen3.8`, `Qwen4-35B-A3B 1M Strata`, `DeepSeek`, `vLLM`, `llama.cpp`) solves **token generation**, not **production trustworthiness or cross-platform execution**. Raw models still hallucinate unverified commercial facts, leak internal context across customer channels, generate cheap/unverified marketing graphics without platform compliance, and collide when multiple coding agents edit the same Git repository concurrently. On resource-constrained Windows workstations, heavy agent frameworks can also bloat memory if they eagerly load RAG/SQLite/multimodal modules or accumulate unbounded heartbeat state.

**WeFlow-Harness v5.13.0** (`Agent = Model + Harness`) keeps Windows strictly thin (`IDLE_PRIORITY_CLASS`, post-tick Working Set trim, PEP 562 lazy exports, stdlib-only `edge_heartbeat.py` under `python -S`, offloading all heavy compute to `.18` / `.15` / `.141` via `ThinEdgeOffloadRouter`) while exposing an **OpenAI-Compatible Harness Proxy (`weflow serve`)**, **JSON-RPC 2.0 MCP Server (`weflow mcp`, 30 tools; syncing Forge Phase T 103 production MCP tools + Windows Thin-Edge Offload Fabric + Owner Intent Memory + Universal Grass zero-secret proxy)**, **Personal WeChat HTTP Gateway (`weflow wechat-gateway`)**, and **Unified CLI (`weflow`)**:

| Pillar | Module | Core Engineering Guarantees |
| :--- | :--- | :--- |
| **1. 4-Tier Fail-Closed RBAC Hybrid RAG & Hard Guardrails** | `weflow/rag/engine.py` | SQLite WAL + FTS5 CJK-Bigram BM25 + OpenAI `/v1/embeddings` (`bge-m3`) Hybrid RRF; SQL-level pre-scoring isolation (`public_client`, `welcoming_showcase`, `private_company`, `internal_dev`); Toonflow Provenance Lock (`user_fact > verified_system > ai_candidate`); **0-Token Hard Abstention Gate**; 5 deterministic privacy/pricing/Ad-Law guardrails + Numeric Faithfulness verifier. |
| **2. Closed-Loop Multimodal Studio & Vision Co-Editing** | `weflow/multimodal/studio.py` | Load-balanced Multi-GPU ComfyUI client (`Z-Image-Turbo`, `Qwen-Image-2512` 4-step Lightning, `Qwen-Image-Edit-2511 FP8` co-editing); cryptographic **Real-Photo SHA-256 Anchor Lock (`no_ai_allowed=True`)**; Two-Stage Vision VLM Loop (Understand -> Magazine HTML/Playwright Render -> Visual QC + **Auto-Repair Loop** if score < 85). |
| **3. Governed Multi-Platform Social Publishing Hub** | `weflow/distribution/connectors.py` | SQLite `REVIEW_REQUIRED` ledger + Queue-Depth Watermark Brake (`NOOP_WATERMARK_BRAKE`); WeChat OA `/cgi-bin/draft/add` + mandatory AI-content disclosure; Xiaohongshu <=20-char/Ad-Law validator + **1-Click Creator Studio Pack**; Instagram Graph v22.0 3-step container; LinkedIn 2-step binary upload; Pinterest v5. |
| **4. Concurrent Multi-Agent Git Worktree Auto-Healer** | `weflow/git_pool/coordinator.py` | **Interface-Contract Pinning**; isolated `git worktree` leases (`agent/<id>/<task>`) with path & AST symbol overlap tracking; Peer Commit Broadcast Feed; `git merge-tree` + **Cross-File Python AST Semantic Arity Gate**; Bors sequential rebase + 0-token test gate; **Autonomous 3-Way LLM + AST + Pytest Conflict-Healer**. |
| **5. Event-Driven IM & LoopForge RSI Governance** | `weflow/pipeline/`, `weflow/orchestration/`, `weflow/forge_bridge/` | DeepSeek `dsh-superagent` Fast-Path Gate (`OBSERVE / AUTO / OFF`), Adaptive DM Debouncer, Reply-DAG Compiler, `<100`-word IM Channel Guard, Inline & Spill Chain-of-Recall, 3-Tier 1M Failover LLM Router, Google A2A HMAC Bus, and LoopForge 0-Token Subprocess Gate RSI. |
| **6. Elephant-Goldfish Method (`EGM`) Verification Harness** | `weflow/egm/` | Self-contained design & implementation manifest freezing (`sha256` digests), stripped cold-review packet builder (`concepts.md` isolated), independent readiness & completion cryptographic receipts (`EGMGateError` fail-closed on dirty/unverified evidence). |
| **7. Pure-Win32/UIA Personal WeChat Super-Driver** | `weflow/wechat/` | Safe desktop client automation (`Weixin.exe` 4.x Qt / UIA + Win32), visual/UIA anchor cascade, anti-ban rate/jitter/quiet-hours/circuit-breaker governor, **hard financial-action block** (`FORBIDDEN_FINANCIAL`), **strict redlines (zero DB decryption / zero SQLCipher key extraction / zero DLL or memory hooks)**, `GrassGatewayAdapter`-compatible HTTP gateway (`weflow wechat-gateway`), and live non-intrusive client probe (`weflow wechat-probe`). |
| **8. Handbook Context Engineering Compiler** | `weflow/context_compiler/` | KV-cache-prefix-stable `DynamicContextCompiler`, role-scoped `ProgressiveSkillRegistry` (prevents internal skill leakage to clients), and content-addressed SHA-256 `ScratchpadOffloader` with lossless slice pointers. |
| **9. AgentOps Trajectory & Controlled Self-Evolution** | `weflow/agentops/` | SQLite WAL `TrajectoryStore` with automatic secret/IP redaction, idempotent `GoldenEvalFlywheel` badcase harvesting, and strict `PROMOTE` / `REJECT_ROLLBACK` evolution gate (0 RBAC leaks, 0 guardrail regressions, `<= 25%` token bloat). |
| **10. C-End Digital Product SKU & Series Video Factory** | `weflow/c_end_studio/` | 6 AIGC digital-product SKU categories for `studio.spartina.tech` (`4k_wallpaper_drop`, `live_animated_wallpaper`, `printable_wall_art_set`, `icon_widget_theme_pack`, `creator_notion_template_pack`, `phone_case_merch_art`), CN Ad-Law guardrails, and episodic 9:16 series promo video batches targeting `Spartina Video MCP (:8010/mcp)`. |
| **11. Dual-Scope 1:1 DM, SenderIdentityResolver & Event Bus** | `weflow/wechat/contact_context.py` | Isolates per-user 1:1 WeChat DMs (`dm:<contact_id>`), protects group chats from UIA `is_group=False` quirks via `SenderIdentityResolver`, and triggers approval-gated outreach (`ProactiveEventBus`). |
| **12. External Agent Federation, Closed-Loop RSI & 24/7 Daemon Sync** | `weflow/rsi/`, `weflow/forge_bridge/federation_client.py` | Proposal-only `GrassRSIDiagnostician`, deterministic `ClosedLoopRSIReconciler` (0-token auto-close & brake release), `AgentContinueFederationBridge` + `weflow federation-heartbeat`, capability-matched `LocalFederationHub`, natively compatible with `AgentContinue v4.5.0` (`:39140/mcp` + permanent `cloudflare-worker` relay) + Forge Phase P (`96` MCP tools). |
| **13. Spartina Commerce & Growth OS** | `weflow/commerce/growth_engine.py` | `3` Business Units (`Growth` / `Fresh` / `Commerce`) x `9` Commerce Agents, 12-month Xiangshan + Yunnan seasonal fresh calendar, `UnitEconomicsCalculator` (strictly tagged as scenario simulation), Creative+Commerce RSI winner distillation, Verified Settlement Ledger rejecting `DEMO/MOCK/TEST` orders, and `DRAFT_ONLY` B2B group-buy outreach generator. |
| **14. Full Ecosystem Observatory & Self-Healing Sentinels** | `weflow/ecosystem/observatory.py` | Unifies `WeChatGatewayHealthDiagnostic` (`:18765` popout-window root cause vs background-ready), `SystemdHealthSentinel` (`oneshot_idle` / `standalone_port_active` / `failed`), `ResearchEnterpriseObservatory` multi-repo & AIGC RSI aggregation, and `AGENT_CONTINUE_V45_RELAY_SPEC`. |
| **15. AIGC Production, Issue #17 Separation & Node-15 `v1.1.0` Bridge** | `weflow/aigc_bridge/node_worker.py` | Zero-idle-VRAM `Node15WorkerClient` (`192.168.51.15:8775`, `8` GPUs / `208GB` pool, 4K WebP + `blurDataURL`, `batch_4k_manifest`), `WallMockIssue17ManifestBuilder` (Preview vs 4K Delivery SHA-256 separation), `VoiceMusicVideoCatalog`, and deterministic 0-token `Storefront4KPreflightGate` (`G_4K_RES_STRICT_V2`). |

### Live Private Production Reference: **Spartina Forge**
**Spartina Forge** (`V2.5-PhaseV`, formally merged into `feat/forge-grass-m2-fusion` & `.18` `main` `b2e989a` alongside `Spartina-Technology/Grass` `main` `9cc0b53` incl. `integration/v13-stabilization` cross-platform Windows `pwd` compatibility & credential forensics) serves as the live private cluster deployment of **WeFlow-Harness** across `.18` (`10x RTX 3090`, Forge Control Plane + OpenCode 262K + Grass Agent PAM Linux Auth), `.141` (`1x RTX A5000 24GB + 250GB DDR5 RAM`, LIVE Heterogeneous Strata serving `Qwen3.8-Flash-Next-UD-Q5_K_XL` at `262K` ctx: `3,514` hot GPU expert slots [`22,166 MiB` VRAM] + `88.87 GiB` pinned DDR5 RAM complement + `PLE` RAM + `INT8` KV Streaming + `MTP IQ4_NL` [`71-74%` acceptance] + CPU Vision at `56.3 tok/s` with backward-compatible `qwen4-35b-a3b-ud-q4_k_m` alias & intact 1M rollback standby), and `.15` (`6x RTX 3090 + 2x Tesla V100S`, `208GB` live `:8775` `v1.1.0` worker pool):
- **3-Tier Anti-499 Failover LLM Bus** (`flash_primary` / `a5000_primary` aligned to 300s Caddy timeout + 5s health probe)
- **106 Production MCP Tools** on `:8030/mcp` (including Forge Phase V 10-Rule Self-Learning Owner Intent Memory, TRAE-Replacement Mission Dispatcher, Zero-Secret Credential Hygiene Sentinel `audit_credential_and_branch_hygiene`, 4-Question Executive Org Brief `build_org_executive_brief`, Phase T Windows Thin-Edge Offload Fabric, Phase S Universal 12-Repo Zero-Secret GitHub Proxy, Phase Q persistent federation relay probes, 0-mutation research worktree auditor, approval-gated B2B CRM pulse, anti-flapping closed-loop RSI reconciler & Issue `#17` 4K/Preview pipeline) + **30 Open-Source MCP Tools** in `weflow mcp`
- **Unified Studio Console UI** (`/`, `/progress`, `/tasks`, `/infra`, `/opencode`, `/harness`, `/loops`, `/projects`, `/distribution`, `/autopilot`, `/prospecting`, `/chat`) + **Grass Agent Console** (`:8900/ui`, Linux PAM auth)

---

## Architecture Overview

```mermaid
flowchart TB
    subgraph Clients["Any Agent / Client Surface"]
        IM["IM Channels (WeChat / Feishu / Grass)"]
        IDE["OpenCode / Claude Code / Codex (MCP)"]
        API["OpenAI SDK Clients (/v1/chat/completions)"]
    end

    subgraph Harness["WeFlow-Harness v5.4 Runtime"]
        Proxy["HarnessedAgentProxy (weflow serve)\nweflow-rag-* | weflow-agent-publisher"]
        MCP["WeFlowMCPServer (weflow mcp)\n30 Stdio / Streamable-HTTP Tools"]
        Ctx["Pillar 8: Dynamic Context Compiler\nKV-Prefix + Skill Disclosure + Scratchpad Offload"]
        Ops["Pillar 9: AgentOps Flywheel\nRedacted Traces + Golden Evals + Evolution Gate"]
        RAG["Pillar 1: 4-Tier Fail-Closed RBAC RAG\nFTS5 CJK BM25 + Dense Vector RRF + 0-Token Abstain"]
        Studio["Pillar 2 & 10: Multimodal + C-End Video Factory\nComfyUI + Real-Photo Lock + 6 SKU Drops + Series Video"]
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

# 2. Run the 49-scenario end-to-end verification suite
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

# Context Compiler, AgentOps Evolution Gate & C-End SKU/Series Video Factory (Handbook + studio.spartina.tech)
weflow context-compile --role sales --stage execute --intent "plan 4k wallpaper sku and promo video"
weflow agentops-eval --baseline-pass 0.80 --candidate-pass 0.92
weflow cend-sku-plan --ip SpartinaAurora --brief "Minimalist coastal 4K wall collection" --category 4k_wallpaper_drop --count 6
weflow cend-video-series --ip SpartinaAurora --brief "Minimalist coastal 4K wall collection" --episodes 4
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
├── __init__.py                 # Public v5.2.0 API exports
├── cli.py                      # Unified `weflow` CLI entry point
├── harness_proxy.py            # OpenAI-compatible `/v1/chat/completions` Harness Proxy & Autonomous Publisher
├── mcp_server.py               # JSON-RPC 2.0 Stdio MCP Server (24 tools)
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
├── wechat/                     # Pillar 7: Pure-Win32/UIA Personal WeChat Super-Driver, Anti-Ban Governor & Gateway Server
├── context_compiler/           # Pillar 8: Handbook DynamicContextCompiler, ProgressiveSkillRegistry & ScratchpadOffloader
├── agentops/                   # Pillar 9: SQLite WAL TrajectoryStore, GoldenEvalFlywheel & Controlled Self-Evolution Gate
├── c_end_studio/               # Pillar 10: studio.spartina.tech 6-Category Digital SKU Planner & Series Promo Video Factory
├── commerce/                   # Pillar 13: Spartina Commerce & Growth OS (3 BUs x 9 Agents, Creative RSI, Unit Economics & Verified Ledger)
├── ecosystem/                  # Pillar 14: Research/AIGC/Systemd/WeChat Ecosystem Sentinels & AgentContinue v4.5.0 Relay Spec
└── aigc_bridge/                # Pillar 15: Live Node-15 8-GPU 4K/Audio Worker Client, Voice/Music/Video Catalog & 4K Preflight Gate
examples/
└── quickstart_demo.py          # Self-contained runnable demo across RAG, Multimodal Studio, Distribution & MCP
tests/
├── test_weflow_v4_e2e.py       # Core pipeline, A2A, 1M Strata failover, B2B Co-Driver & LoopForge RSI tests
├── test_weflow_v44.py          # Extended workflow governance tests
├── test_weflow_v5_e2e.py       # Production v5 SQLite RAG, Vision Auto-Repair, Distribution Gate, Git Auto-Healer, MCP & CLI E2E tests
├── test_egm_runtime.py         # EGM freeze, stripped packet, readiness & completion gate receipt tests
├── test_wechat_driver.py       # Personal WeChat pure-Win32/UIA driver, anti-ban, financial block & gateway tests
└── test_handbook_and_cend_v52.py # Context Compiler, AgentOps Evolution Gate, C-End SKU & Video MCP, 24 MCP & CLI tests
```

## License

Apache License 2.0. Created by Zhentong Ye & Yingda Yu.
