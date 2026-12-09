# WeFlow-Harness v6.3.0 Architecture Specification (Agent-First Super Harness · MiniMax-Code Ledger · Growth Engine V1.0)

**Document Version:** `6.3.0`  
**Repositories:** `Spartina-Technology/weflow-harness` (Open Source · Apache-2.0) · `Spartina-Technology/Grass` (`:8900`) · `Spartina-Technology/spartina-agent` (`:3001` / `:8767` / `:8030` MCP) · `Spartina-Technology/universal-email-mcp` · `Spartina-Technology/spartina-video-engine` (`:8020`) · `Spartina-Technology/HongMeiRen` · `Spartina-Technology/taoyuan` · `Spartina-Technology/Research-Hub`

---

## 1. Executive Summary & Architectural Evolution (V0.1 -> V0.2 -> Phase AA Unified Tab + MCP Fabric)

Earlier harness iterations separated consoles visually (`:8900/ui` vs `:3001`), pushing operators across disconnected browser tabs. **WeFlow-Harness v6.2.0** formalizes the **Decoupled Backend, Unified Sidebar Tab Architecture**:

1. **Decoupled Daemon Runtime, Unified Sidebar Workspace**:
   - **Grass (`Spartina-Technology/Grass`, `:8900`)** remains backend-decoupled for external client/group interaction (`Read / Query / Summarize / Report / Deliver`). In the UI layer, Grass no longer sends users out to a disconnected console — it integrates directly as a full 3-subview sidebar tab (`群聊与上下文` | `定时汇报与事件` | `投递与角色记忆`) inside Spartina Forge (`/grass`) via Next.js same-origin BFF `/api/grass/...`.
   - **Spartina Forge (`Spartina-Technology/spartina-agent`, `:3001` BFF / `:8767` API / `:8030` Streamable HTTP MCP)** orchestrates the multi-repo agent ecosystem (`universal-email-mcp`, `spartina-video-engine`, `HongMeiRen`, `taoyuan`, `Research-Hub`), exposing 115 MCP tools (`60` strictly audited `readOnlyHint: true`, `55` fail-closed `readOnlyHint: false`) uniformly across stdio and FastMCP HTTP.
   - **PowerContext Data Hub (`weflow/power_context/engine.py` & Forge `packages/power_context.py`)** enforces strict **two-way scope isolation** (`caller_scope` omitted or enterprise cannot touch private family scope; private caller cannot escape into enterprise scopes).

2. **Visual Architecture Maps (Editable `.drawio` XML)**:
   - [`docs/diagrams/01-spartina-org-architecture.drawio`](docs/diagrams/01-spartina-org-architecture.drawio) — Cluster node topology and Grass/PowerContext/Forge decoupling.
   - [`docs/diagrams/02-grass-forge-powercontext-dataflow.drawio`](docs/diagrams/02-grass-forge-powercontext-dataflow.drawio) — Ingestion, SHA-256 deduplication, `Artifact@Revision`, FTS5/CJK/`bge-m3` hybrid ranking, and scope ACL filtering.
   - [`docs/diagrams/03-weflow-harness-decoupling-patterns.drawio`](docs/diagrams/03-weflow-harness-decoupling-patterns.drawio) — Capability and security perimeter matrix across Grass, Federation Contracts, and Forge.
   - [`docs/diagrams/04-multimodal-sticker-memory-transport.drawio`](docs/diagrams/04-multimodal-sticker-memory-transport.drawio) — Protocol-agnostic `TransportAdapter`, Sticker-to-Image Vision pipeline, 3-mode group memory compaction (`20..100` turns), and `HMR-P08` Staged Deliverable Review Gate.
   - [`docs/diagrams/05-agent-first-mcp-readonly-and-scheduler.drawio`](docs/diagrams/05-agent-first-mcp-readonly-and-scheduler.drawio) — Audited `readOnlyHint` MCP registry, pre-prune filtering, `AgentReportDispatcher`, two-way scope isolation, CRM honesty classification, and unified sidebar workspace.
   - [`docs/diagrams/06-spartina-ecosystem-and-growth-engine-v630.drawio`](docs/diagrams/06-spartina-ecosystem-and-growth-engine-v630.drawio) — *(New in v6.3.0)* Full Spartina-Technology 7-repo ecosystem, MiniMax-Code lossless context ledger + segment auto-compaction + RSI cold-read, and Growth Distribution Engine V1.0.

---

## 1.7 Phase AB Capabilities (v6.3.0): Agent-First Forge, MiniMax-Code Lossless Context Ledger & Growth Engine V1.0

1. **MiniMax-Code Lossless Context Ledger & RSI Cold-Read (`weflow/memory/context_ledger.py`)**:
   - Pairs durable SQLite WAL (`context_turns`) with append-only daily JSONL archives and cache-friendly segment auto-compaction (`compact_history_segments`) keeping verbatim recent tail turns while indexing older prefix turns without deletion.
   - Enforces exact-token/prefix fail-closed `is_private_scope` classification (`rsi_eligible=0` never enters enterprise archives, search APIs, or RSI cold-read brainstorming).
2. **Universal Content Distribution & Growth Engine V1.0 (`weflow/distribution/growth_registry.py`)**:
   - Enforces a 5-stage readiness FSM (`DOCUMENTED -> AUTHORIZED -> TESTED -> PUBLIC_VERIFIED -> PRODUCTION_READY`), concurrent `BEGIN IMMEDIATE` atomic daily quota reservation, Global `EMERGENCY_STOP` kill-switch, and safe `AMBIGUOUS_MANUAL_CHECK` reconciliation for timeouts without remote IDs.
   - Exposes pure read-only reporting with honest `"N/A"` metrics (never fabricated zeros) across 4 new `WEFLOW_PURE_READ_TOOLS` entries in `weflow/mcp_server.py` (`34` total MCP tools).
3. **Agent-First Console & Ecosystem Consolidation**:
   - Removes traditional IDE dependency (`/opencode`) from primary Forge Console navigation in favor of direct Growth/Studio/Loops workflows while preserving backward-compatible routes.

---

## 1.6 Phase AA Capabilities (v6.2.0): MCP `readOnlyHint`, Scheduled Agent Synthesis & Multi-Accent Swiss Craft

1. **Audited MCP `readOnlyHint` Classification (`weflow/forge_bridge/mcp_readonly_registry.py`, `weflow/mcp_server.py`)**:
   - `MCPReadOnlyAnnotationRegistry` ensures both stdio and streamable HTTP MCP endpoints emit standard `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`) on `tools/list` while failing closed on mutating, GPU-invoking, write-lease, or unscoped-ACL tools.
2. **Pre-Early-Return Read-Only Tool Pruning (`weflow/orchestration/context_cache.py`)**:
   - `RoleToolPruner.prune(..., read_only_tools_only=True, read_only_tools=...)` applies read-only allowlist filtering *before* small-pool threshold or tool-inventory early returns, preventing write tools from leaking into read-only synthesis turns.
3. **`AgentReportDispatcher` & Deterministic Relative Scheduling (`weflow/orchestration/agent_report_dispatcher.py`)**:
   - `compute_relative_run_at` converts finite `delay_minutes`/`delay_seconds` to timezone-aware ISO timestamps for `kind="once"`.
   - `AgentReportDispatcher` checks conversation ACLs *before* Agent synthesis, rejects exact or polite-wrapped echo replies via `is_verbatim_echo`, renders body text before prepending `@mention\u2005` prefixes, and records permanent ACL/echo failures without retry storms.
4. **Honest CRM Telemetry & Multi-Accent WCAG-AA Swiss Craft (`classify_crm_telemetry`)**:
   - Explicitly separates `demo-*` mock accounts and `401 UNAUTHORIZED` blocked CRM endpoints from verified live quotas, alongside 3 cohesive multi-accent Swiss themes (`swiss-ikb`, `forest-ink`, `midnight-ink`) and 4-color top stat stripes.

---

## 1.5 Phase Z Capabilities (v6.1.0): Zero-Hook Transports, Sticker Vision, 3-Mode Memory & Staged Review

1. **`TransportAdapter` Compliance Boundary (`weflow/wechat/transport_adapter.py`)**:
   - Enforces `FORBIDDEN_PROTOCOLS = ("native_dll_hook", "unofficial_ipad_protocol", "sqlcipher_db_decrypt")`.
   - Active LAN primary: `Win32UIATransportAdapter` (zero hook, zero DB decrypt).
   - Enterprise external-group upgrade path: `WeComExternalGroupAdapter` (`ExternalUserID` + native media callback).
2. **Multimodal Vision & Sticker Pipeline (`weflow/multimodal/sticker_vision.py`)**:
   - `STANDARD_WECHAT_EMOJI_MAP` resolves standard WeChat `[token]` emojis at 0 tokens; `StickerToImagePipeline` renders static/animated `.gif`/`.webp` stickers into horizontal PNG keyframe contact sheets (`<= 512px`) routed to `.18:19443` / `.141:18085` 262K Qwen3.8 Vision.
3. **3-Mode Group Memory & Segment Compaction (`weflow/context_compiler/segment_compactor.py`)**:
   - Per-conversation `memory_mode` (`shared_group`, `per_member`, `hybrid_dual_track`) and `memory_turns` (`20..100`) paired with MiniMax-Code prefix-stable `compact_history_segments`.
4. **Staged Deliverable Review Gate (`HMR-P08`)**:
   - Keyframe -> Video -> Publish acceptance states persisted via SQLite WAL + MCP `forge_deliverable_review_verdict` + automatic `PowerContext owner_decision` synchronization.

---

## 2. PowerContext Federated Context & Atomic Handoff Engine

Inspired by `oceanbase/powercontext`, the open-source `weflow.power_context.PowerContextEngine` (and production `packages.power_context.PowerContextStore` in Forge) eliminates flat prompt stuffing and duplicate cross-agent state:

| Concept | Specification | Enforcement Guarantee |
| :--- | :--- | :--- |
| **Scope & ACL Registry** | Hierarchical namespaces (`org:spartina`, `project:*`, `group:*`) with per-scope `disclosure_policy`. | `group:家` has `enterprise_access: false, isolated: true`; enterprise queries cannot access personal scope unless `caller_scope == "group:家"`. |
| **SHA-256 Source Ledger** | Raw notes, group digests, and blocker logs hashed at ingest time. | `(scope_id, content_hash)` unique index guarantees idempotent, deduplicated ingestion. |
| **`Artifact@Revision`** | Immutable snapshots with monotonic integers (`rev = 1, 2, ...`) anchored by `artifact_id@revision`. | Prevents silent overwrites across concurrent agents; every commit updates FTS5 + CJK bigram index atomically. |
| **Atomic Handoff Protocol** | Cross-agent work tickets keyed as `handoff/<artifact_id>@<revision>`. | `UPDATE handoffs SET status='claimed' WHERE handoff_id=? AND status='open'` enforces single-winner execution; Forge hooks auto-commit on `claim_opportunity` and `resolve_blocker`. |
| **Hybrid Recall & Token Budget** | Combines SQLite FTS5 BM25 + CJK bigram lexical scoring + optional CPU `bge-m3` (`:8764`) cosine reranking. | Strict `token_budget` packing cap; falls back gracefully to deterministic BM25 if embeddings service is unreachable. |

### Production Surface Integration
- **Forge REST (`/api/v1/context/*`)**: `overview`, `scopes`, `sources`, `artifacts`, `handoffs`, `handoffs/{id}/claim`, and `recall`.
- **Forge MCP Tools**: `forge_context_ingest_source`, `forge_context_commit_artifact`, `forge_context_create_handoff`, `forge_context_get_handoff`, `forge_context_recall`.
- **Grass Tooling (`org_context_recall`)**: Registered in `agent/power_context_client.py` and `CORE_GROUNDING_TOOLS` (`agent/tool_pruner.py`), strictly mapping `"家"` -> `["group:家"]` and all business chats to enterprise scopes only.

---

## 3. Dual-Node `262K` Inference & Resource Topology

All non-essential resident LLMs were consolidated to free GPU VRAM across the LAN cluster while guaranteeing full `262,144`-token context headroom on both primary and backup nodes:

| Role | Node & Endpoint | Model & Quantization | Hardware Footprint |
| :--- | :--- | :--- | :--- |
| **Primary Gateway** | `.18:19443` | `nvidia/Qwen3.8-Flash-Next-FP4-Local` (`262,144` ctx, `xhigh`) | Campus gateway (`flash_primary`) |
| **Hot Standby + Vision** | `.141:18085` | `qwen3.8-flash-next-ud-q5_k_xl` (`262,144` ctx + Vision) | RTX A5000 (24 GB VRAM) + 250 GiB DDR5 RAM |
| **Dense Embedding** | `.18:8764` | `bge-m3` (`-ngl 0`, CPU-resident) | Zero GPU VRAM occupancy |
| **Render / Video** | `.18:8400` / `.18:8010` + `:8890` | ComfyUI + Video Engine + Range Proxy | `.18` RTX 3090 pool; `.15` 8x GPUs (`208.0 GB` free) |
| **Windows Thin Edge** | Workstation | `weflow/edge_heartbeat.py` (`python -S`) + Win32/UIA WeChat Driver | `< 1 MB` RAM via `SetProcessWorkingSetSize(-1,-1,-1)` |

**Cache-Safe Failover Fix**: `POST /api/models/routing-mode` invalidates `_INFRA_CACHE`, and `/api/infra/overview` resolves `active_primary` from the live `active_aliases` order so UI failover state reflects `flash_primary <-> a5000_primary` immediately without stale reads.

---

## 4. Campus-LAN Passwordless UX & Swiss Design Convergence (`op7418/dsh-guizang-design`)

Both **Forge Console (`:3001`)** and **Grass Web Console (`:8900/ui`)** share one unified visual system and campus-LAN zero-friction security policy:

1. **Zero Login Walls on Trusted Campus LAN**:
   - `GRASS_AUTH_REQUIRED=0` remains default on `:8900` (with `#login-form` fallback preserved when explicitly enabled).
   - Forge's Next.js BFF `/api/grass/[...path]/route.ts` enforces same-origin CSRF checks on mutations and `maxDuration = 120` for long Q&A reasoning, without blocking LAN sessions behind HTTP 403 family-chat gates; `"家"` is visually isolated behind an explicit UI collapse toggle in `/grass` and strictly ACL-isolated in PowerContext.
2. **Three Cohesive Editorial Palettes (Defaulting to Luminous Daylight Paper)**:
   - **晴纸 (`swiss-ikb`, Default)**: `#fafaf8` paper, `#f0f0ee` canvas, `#0a0a0a` ink, `#002fa7` Klein Blue accent, `0px` Swiss radii.
   - **森林墨 (`forest-ink`)**: `#faf7f0` / `#f5f1e8` warm cream canvas, `#1a2e1f` ink, `#2e6b4f` forest green accent.
   - **午夜墨 (`midnight-ink`)**: `#171513` / `#0e0d0c` warm obsidian canvas, `#ece2cf` cream text, `#d4a04a` amber gold accent (eliminating harsh black wireframe UI).
3. **Production Polish**:
   - **SSR First-Paint Hydration** across `/`, `/studio`, `/loops`, `/infra`, and `/owner` via 1500ms-bounded `forgeFetchSSR` helpers (eliminating `...` flicker).
   - **Five-Category Deliverable Studio (`/studio`)**: Adds **品牌版式** alongside 图文海报, 视频成片 (eager thumbnails + `<video preload="metadata">` fallback + hover-only light scrim), 代码/小程序, and Grass 协同.
   - **Resilient Grass Control UI (`:8900/ui` & `:3001/grass`)**: Independent `Promise.allSettled` card loaders, clean formatted summaries instead of raw JSON blobs, 锦宏 CRM card, paused/test schedule toggles, and `110s` `AbortController` Q&A timeout protection with elapsed timer.

---

## 5. Repository Structure & Verification Standards

```text
weflow/
├── __init__.py                 # PEP 562 lazy-loading v6.2.0 public surface
├── orchestration/
│   ├── context_cache.py        # RoleToolPruner / DomainToolPruner (pre-early-return readOnly filter)
│   └── agent_report_dispatcher.py # Relative delay parser, anti-echo guard, CRM telemetry classifier
├── forge_bridge/
│   ├── mcp_readonly_registry.py # Audited MCP readOnlyHint annotation registry
│   └── ...                     # Dual-262K router, A2A bus, LoopForge RSI, GitHub zero-secret proxy
├── multimodal/
│   ├── studio.py               # ComfyUI + Real-Photo SHA-256 lock + Vision QC auto-repair
│   └── sticker_vision.py       # Dual 262K Qwen3.8 Vision + WeChat sticker contact-sheet PNG pipeline
├── context_compiler/
│   ├── compiler.py             # KV-prefix compiler + role-scoped skill disclosure
│   └── segment_compactor.py    # 3-Mode group memory (20..100 turns) & MiniMax-Code tail-preserving compaction
├── wechat/
│   └── transport_adapter.py    # Win32UIATransportAdapter + WeComExternalGroupAdapter (blocks DLL hook/iPad)
├── power_context/engine.py     # Two-way Scope Isolation, SHA-256 Sources, Artifact@Rev, Atomic Handoffs
├── rag/engine.py               # 4-Tier Fail-Closed RBAC Hybrid RAG & guardrails
├── distribution/connectors.py  # Multi-platform social drafts + REVIEW_REQUIRED gates
├── git_pool/coordinator.py     # Concurrent worktree leases + Python AST cross-file verification
├── agentops/                   # SQLite WAL TrajectoryStore + GoldenEvalFlywheel
├── super_harness/              # Unified deliverable ledger & WatermarkBrake
└── edge_heartbeat.py           # Stdlib-only <1MB Windows thin-edge daemon
docs/diagrams/
├── 01-spartina-org-architecture.drawio
├── 02-grass-forge-powercontext-dataflow.drawio
├── 03-weflow-harness-decoupling-patterns.drawio
├── 04-multimodal-sticker-memory-transport.drawio
└── 05-agent-first-mcp-readonly-and-scheduler.drawio
```

All releases require exit code `0` across:
- `python -m pytest -q tests` (local open-source harness + `test_v600_power_context.py` + `test_v610_multimodal_memory_transport.py`)
- XML parsing & pairwise zero-overlap validation on all `.drawio` diagrams
- Secret scanning on staged diffs (`git diff --cached`) ensuring zero tokens, API keys, or private family text enter public commits.
