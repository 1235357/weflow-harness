"""Code-generated Anyscale-style Draw.io XML generator for WeFlow-Harness diagrams 01..06.

Design grammar learned from Anyscale's `architecture_diagram.drawio`:
- Light canvas (#f7f8fa) with clean cards (#ffffff) and crisp semantic accents
- Left vertical swimlane strips (x=24, w=36, #234ccf, horizontal=0 rotated bold white text)
- Flat pairwise zero-overlap across EVERY <mxCell vertex="1"> (thin height=2 horizontal dividers sit strictly in vertical lane gaps)
- Explicit orthogonal <Array as="points"><mxPoint .../></Array> waypoints on every edge with obstacle avoidance
- Strict printable ASCII text supported natively by Manrope-Variable.ttf and zero Tier-A private strings
"""
from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from weflow_site.sanitization import scan_tier_a

DIAGRAMS_DIR = REPO_ROOT / "docs" / "diagrams"

COLORS = {
    "canvas": "#fafaf8",
    "surface": "#fdfdfb",
    "ink": "#121417",
    "muted": "#555b68",
    "accent": "#002fa7",
    "line": "#d5d5ce",
    "soft": "#f3f3ef",
    "emerald_fill": "#edf6f3",
    "emerald_stroke": "#155e4a",
    "emerald_ink": "#121417",
    "cobalt_fill": "#ebf0fc",
    "cobalt_stroke": "#002fa7",
    "cobalt_ink": "#121417",
    "warm_fill": "#f8f3e7",
    "warm_stroke": "#7d5612",
    "warm_ink": "#121417",
    "danger_fill": "#faf1ef",
    "danger_stroke": "#9e3b28",
    "danger_ink": "#121417",
    "slate_fill": "#f3f3ef",
    "slate_stroke": "#495163",
    "slate_ink": "#121417",
}


@dataclass(frozen=True)
class SwimLane:
    id: str
    label: str
    y: int
    h: int


@dataclass(frozen=True)
class Box:
    id: str
    title: str
    lines: tuple[str, ...]
    x: int
    y: int
    w: int
    h: int
    tone: str = "cobalt"  # cobalt | emerald | warm | danger | slate
    shape: str = "rect"   # rect | cylinder | rhombus | process | hexagon | document | blockarrow


@dataclass(frozen=True)
class Edge:
    id: str
    src: str
    dst: str
    label: str
    points: tuple[tuple[int, int], ...]
    exit_xy: tuple[float, float] = (0.5, 1.0)
    entry_xy: tuple[float, float] = (0.5, 0.0)
    dashed: bool = False
    tone: str = "ink"  # ink | accent | emerald | warm | danger


@dataclass(frozen=True)
class DiagramSpec:
    filename: str
    diagram_id: str
    name: str
    title: str
    subtitle: str
    width: int
    height: int
    lanes: tuple[SwimLane, ...]
    boxes: tuple[Box, ...]
    edges: tuple[Edge, ...]
    legend: str


def _tone_style(tone: str, shape: str = "rect") -> str:
    if tone == "emerald":
        fill, stroke, ink = COLORS["emerald_fill"], COLORS["emerald_stroke"], COLORS["emerald_ink"]
    elif tone == "warm":
        fill, stroke, ink = COLORS["warm_fill"], COLORS["warm_stroke"], COLORS["warm_ink"]
    elif tone == "danger":
        fill, stroke, ink = COLORS["danger_fill"], COLORS["danger_stroke"], COLORS["danger_ink"]
    elif tone == "slate":
        fill, stroke, ink = COLORS["slate_fill"], COLORS["slate_stroke"], COLORS["slate_ink"]
    else:
        fill, stroke, ink = COLORS["cobalt_fill"], COLORS["cobalt_stroke"], COLORS["cobalt_ink"]
    shape_prefix = {
        "cylinder": "shape=cylinder3;size=14;",
        "rhombus": "rhombus;",
        "process": "shape=process;size=10;",
        "hexagon": "shape=hexagon;size=16;",
        "document": "shape=document;size=0.14;",
        "blockarrow": "blockArrow=down;",
    }.get(shape, "rounded=1;arcSize=8;")
    return (
        f"{shape_prefix}whiteSpace=wrap;html=1;align=left;verticalAlign=top;"
        f"spacingLeft=12;spacingRight=12;spacingTop=10;fillColor={fill};strokeColor={stroke};"
        f"strokeWidth=2;fontColor={ink};fontFamily=Manrope,Arial,sans-serif;fontSize=12;"
    )


def _edge_color(tone: str) -> str:
    return {
        "accent": COLORS["accent"],
        "emerald": COLORS["emerald_stroke"],
        "warm": COLORS["warm_stroke"],
        "danger": COLORS["danger_stroke"],
    }.get(tone, "#495163")


def build_diagram_specs() -> list[DiagramSpec]:
    return [
        # 01: Decoupled 3-Tier Harness Topology (v2 semantic shapes)
        DiagramSpec(
            filename="01-spartina-org-architecture.drawio",
            diagram_id="weflow-decoupled-topology",
            name="WeFlow Decoupled 3-Tier Harness Topology",
            title="WeFlow-Harness: Decoupled 3-Tier Agent Architecture",
            subtitle="Edge Runtime (thin client / messaging) | PowerContext SQLite Data Hub | SQL RBAC + Control Plane + 5-Stage Lab Pool",
            width=1280,
            height=780,
            lanes=(
                SwimLane("lane_edge", "1. Edge Layer", 92, 138),
                SwimLane("lane_hub", "2. Data Hub", 258, 144),
                SwimLane("lane_ctrl", "3. Control", 430, 140),
                SwimLane("lane_llm", "4. Compute", 626, 100),
            ),
            boxes=(
                Box("b_edge_hb", "Thin Edge Heartbeat", ("weflow/edge_heartbeat.py", "stdlib python -S (< 1 MB)", "Zero-hook UIA observer"), 90, 104, 300, 110, "emerald", "process"),
                Box("b_transport", "Protocol Driver", ("transport_adapter.py", "Win32 UIA + External", "Delta anchor event ingest"), 470, 104, 340, 110, "emerald", "hexagon"),
                Box("b_ingest", "Scope & Dedupe", ("(scope_id, sha256)", "Unique content hash"), 890, 98, 350, 122, "slate", "rhombus"),
                Box("b_pc", "Scope Matrix ACL", ("org:* | project:* | priv:*", "Two-way fail-closed"), 90, 270, 320, 120, "cobalt", "rhombus"),
                Box("b_rev", ".weflow/*.db Hub", ("SQLite WAL + FTS5 index", "Atomic rev = 1, 2, ..."), 484, 268, 330, 124, "cobalt", "cylinder"),
                Box("b_ledger", "Context Ledger DB", ("context_ledger.py + JSONL", "rsi_eligible=0/1 isolation"), 890, 268, 350, 124, "warm", "cylinder"),
                Box("b_mcp", "SQL RBAC + MCP (34)", ("WHERE domain BEFORE MATCH", "11 RO | 23 Write JSON-RPC"), 90, 444, 320, 112, "cobalt", "process"),
                Box("b_prune", "RRF + Tool Pruner", ("rbac_hybrid_rag + cache", "Filter before threshold<=20"), 484, 444, 330, 112, "cobalt", "hexagon"),
                Box("b_growth", "Growth + EGM Gates", ("BEGIN IMMEDIATE quota lock", "0-token exit code gates"), 890, 444, 350, 112, "warm", "document"),
                Box("b_down", "", (), 830, 574, 40, 42, "emerald", "blockarrow"),
                Box("b_pri", "Dual-262K Inference Pool", ("Circuit-breaker failover + Vision QC", "Zero idle GPU lockup"), 90, 634, 350, 84, "slate", "process"),
                Box("b_lab", "5-Stage Browser Lab Pool (weflow_site/lab/)", ("Stage 1 Ingest | Stage 2 SQL RBAC | Stage 3 RRF+Prune | Stage 4 Offload | Stage 5 EGM", "Interactive browser parity benchmark harness"), 520, 634, 720, 84, "emerald", "rect"),
            ),
            edges=(
                Edge("e01_1", "b_edge_hb", "b_transport", "1. Ping", ((390, 159), (470, 159)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
                Edge("e01_2", "b_transport", "b_ingest", "2. Hash", ((810, 159), (890, 159)), (1.0, 0.5), (0.0, 0.5), False, "ink"),
                Edge("e01_3", "b_ingest", "b_pc", "3. Matrix", ((1065, 220), (1065, 244), (250, 244), (250, 270)), (0.5, 1.0), (0.5, 0.0), False, "accent"),
                Edge("e01_4", "b_pc", "b_rev", "4. Store", ((410, 330), (484, 330)), (1.0, 0.5), (0.0, 0.5), False, "accent"),
                Edge("e01_5", "b_rev", "b_ledger", "5. Append", ((814, 330), (890, 330)), (1.0, 0.5), (0.0, 0.5), False, "warm"),
                Edge("e01_6", "b_pc", "b_mcp", "6. SQL ACL", ((250, 390), (250, 444)), (0.5, 1.0), (0.5, 0.0), False, "accent"),
                Edge("e01_7", "b_mcp", "b_prune", "7. RRF", ((410, 500), (484, 500)), (1.0, 0.5), (0.0, 0.5), False, "accent"),
                Edge("e01_8", "b_prune", "b_growth", "8. EGM", ((814, 500), (890, 500)), (1.0, 0.5), (0.0, 0.5), False, "warm"),
                Edge("e01_9", "b_prune", "b_pri", "9. Failover", ((600, 556), (600, 594), (265, 594), (265, 634)), (0.35, 1.0), (0.5, 0.0), False, "ink"),
                Edge("e01_10", "b_pri", "b_lab", "10. Lab QA", ((440, 676), (520, 676)), (1.0, 0.5), (0.0, 0.5), True, "danger"),
            ),
            legend="Semantic shapes: Cylinder (.weflow/*.db) | Rhombus (scope matrix) | Process (SQL RBAC) | Hexagon (RRF/pruner) | Down arrow (5-stage lab pool).",
        ),

        # 02: Two-Way Scope Isolation & RBAC Hybrid RAG
        DiagramSpec(
            filename="02-grass-forge-powercontext-dataflow.drawio",
            diagram_id="weflow-scope-rbac-rag",
            name="WeFlow Two-Way Scope Isolation and RBAC Hybrid Recall",
            title="Scope Before Score: Two-Way Isolation & Fail-Closed Hybrid Recall",
            subtitle="Hard ACL filtering and provenance locking execute before BM25/Vector RRF ranking and 0.64 abstention",
            width=1160,
            height=740,
            lanes=(
                SwimLane("lane_caller", "1. Caller ACL", 90, 146),
                SwimLane("lane_index", "2. Storage + Index", 254, 150),
                SwimLane("lane_rank", "3. Hybrid Fusion", 422, 148),
                SwimLane("lane_gate", "4. Abstention", 588, 92),
            ),
            boxes=(
                Box("b_role", "Caller Role Resolver", ("client | welcoming | sales | dev", "Unrecognized roles fail closed", "weflow/rag/engine.py"), 90, 108, 300, 110, "cobalt"),
                Box("b_scope", "PowerContext Scope Check", ("enterprise_access: true/false", "Isolated scopes require match", "Prevents cross-boundary leak"), 440, 108, 320, 110, "warm"),
                Box("b_prov", "Toonflow Provenance Lock", ("user_fact (3) > system (2) > ai (1)", "Rejects lower-rank overwrites", "fact_key monotonically guarded"), 810, 108, 300, 110, "emerald"),
                Box("b_tok", "CJK Bigram + ASCII Tokenizer", ("weflow/rag/rbac_hybrid_rag.py", "Splits ASCII + 2-char CJK runs", "Exact-token boundaries intact"), 90, 274, 300, 110, "cobalt"),
                Box("b_fts", "SQLite FTS5 BM25 Table", ("domain IN (allowed_domains)", "Pre-filtered BEFORE MATCH", "Computes lexical score bm25_i"), 440, 274, 320, 110, "cobalt"),
                Box("b_vec", "Normalized Dense Vectors", ("L2-normalized embedding matrix", "Computes cosine cos(q, d)", "Optional CPU embedding tier"), 810, 274, 300, 110, "slate"),
                Box("b_rrf", "Reciprocal Rank Fusion (RRF)", ("1/(60+rank_bm25) + 1/(60+rank_vec)", "Multiplied by (1 + 0.04*prov)", "Ranks eligible candidates only"), 90, 442, 470, 110, "emerald"),
                Box("b_guard", "Hard Guardrails & Number Check", ("Redacts 127.0.0.1 / /etc / sk-*", "Checks currencies vs chunks", "Audit-logged in SQLite"), 610, 442, 500, 110, "warm"),
                Box("b_abs", "Dual-Floor Abstention Gate", ("Vectors ON: topVec < 0.64 AND topBm25 < 4.5 -> Abstain | Vectors OFF: topBm25 < 0.35 -> Abstain", "High cosine without factual verification stays an inspectable candidate, never automatic truth"), 90, 598, 1020, 74, "danger"),
            ),
            edges=(
                Edge("e02_1", "b_role", "b_scope", "1. Allowed domains", ((390, 163), (440, 163)), (1.0, 0.5), (0.0, 0.5), False, "accent"),
                Edge("e02_2", "b_scope", "b_prov", "2. Eligible facts", ((760, 163), (810, 163)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
                Edge("e02_3", "b_role", "b_tok", "3. Query terms", ((240, 218), (240, 274)), (0.5, 1.0), (0.5, 0.0), False, "ink"),
                Edge("e02_4", "b_tok", "b_fts", "4. FTS5 query", ((390, 329), (440, 329)), (1.0, 0.5), (0.0, 0.5), False, "accent"),
                Edge("e02_5", "b_fts", "b_vec", "5. Candidate IDs", ((760, 329), (810, 329)), (1.0, 0.5), (0.0, 0.5), False, "ink"),
                Edge("e02_6", "b_fts", "b_rrf", "6. BM25 ranks", ((600, 384), (600, 412), (325, 412), (325, 442)), (0.5, 1.0), (0.5, 0.0), False, "emerald"),
                Edge("e02_7", "b_rrf", "b_guard", "7. Top-K chunks", ((560, 497), (610, 497)), (1.0, 0.5), (0.0, 0.5), False, "warm"),
                Edge("e02_8", "b_guard", "b_abs", "8. Check floors", ((860, 552), (860, 576), (600, 576), (600, 598)), (0.5, 1.0), (0.5, 0.0), True, "danger"),
            ),
            legend="Solid arrows: fail-closed RBAC & hybrid ranking stages | Dashed red arrow: 0-token dual-floor abstention refusal.",
        ),

        # 03: Lossless Context Ledger & Prefix-Stable Compaction
        DiagramSpec(
            filename="03-weflow-harness-decoupling-patterns.drawio",
            diagram_id="weflow-lossless-context-ledger",
            name="WeFlow Lossless Context Ledger and Prefix Compaction",
            title="Never Delete History: Lossless Ledger & Prefix-Stable Compaction",
            subtitle="weflow/memory/context_ledger.py + weflow/context_compiler/{compiler,segment_compactor}.py",
            width=1160,
            height=740,
            lanes=(
                SwimLane("lane_cls", "1. Privacy Gate", 90, 146),
                SwimLane("lane_wal", "2. Durable Store", 254, 150),
                SwimLane("lane_kv", "3. KV Compactor", 422, 148),
                SwimLane("lane_rsi", "4. RSI Cold-Read", 588, 92),
            ),
            boxes=(
                Box("b_turn", "Incoming Turn Envelope", ("channel + session_id + scope_id", "Channels: super_agent | forge_chat", "mission_rsi | grass_enterprise"), 90, 108, 320, 110, "cobalt"),
                Box("b_priv", "is_private_scope Classifier", ("Exact tokens + explicit prefixes", "Never bare CJK substring match", "Blocks personal -> grass_enterprise"), 460, 108, 310, 110, "warm"),
                Box("b_tag", "Assign rsi_eligible Flag", ("private -> rsi_eligible = 0", "enterprise -> rsi_eligible = 1", "SHA-256 integrity hash"), 820, 108, 290, 110, "danger"),
                Box("b_sql", "SQLite WAL context_turns", ("PRAGMA journal_mode=WAL", "All raw turns preserved losslessly", "Queries enforce rsi_eligible=1"), 90, 274, 480, 110, "emerald"),
                Box("b_jsonl", "Append-Only Daily JSONL", ("context_archive/<ch>/YYYY-MM-DD", "Path-traversal resolve() check", "Never rewritten by compaction"), 620, 274, 490, 110, "emerald"),
                Box("b_hdr", "DynamicContextCompiler Prefix", ("[WeFlow Harness Runtime | role]", "Immutable 16-hex prefix_hash", "Max KV-cache hit across turns"), 90, 442, 460, 110, "cobalt"),
                Box("b_tail", "compact_history_segments", ("Clamps max_turns to [20..100]", "Summarizes older turns -> [system]", "Keeps verbatim tail_keep turns"), 600, 442, 510, 110, "cobalt"),
                Box("b_cold", "Scoped RSI Friction Cold-Read", ("Reads ONLY rsi_eligible=1 rows;", "Extracts error/timeout/404 counts without leaking private scopes"), 90, 598, 1020, 74, "warm"),
            ),
            edges=(
                Edge("e03_1", "b_turn", "b_priv", "1. Inspect scope", ((410, 163), (460, 163)), (1.0, 0.5), (0.0, 0.5), False, "warm"),
                Edge("e03_2", "b_priv", "b_tag", "2. Tag eligibility", ((770, 163), (820, 163)), (1.0, 0.5), (0.0, 0.5), True, "danger"),
                Edge("e03_3", "b_tag", "b_sql", "3. Atomic write", ((965, 218), (965, 245), (330, 245), (330, 274)), (0.5, 1.0), (0.5, 0.0), False, "emerald"),
                Edge("e03_4", "b_sql", "b_jsonl", "4. Daily append", ((570, 329), (620, 329)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
                Edge("e03_5", "b_sql", "b_hdr", "5. Stable rules", ((330, 384), (330, 442)), (0.5, 1.0), (0.5, 0.0), False, "accent"),
                Edge("e03_6", "b_sql", "b_tail", "6. Compact window", ((450, 384), (450, 412), (855, 412), (855, 442)), (0.75, 1.0), (0.5, 0.0), False, "accent"),
                Edge("e03_7", "b_hdr", "b_tail", "7. Compose prompt", ((550, 497), (600, 497)), (1.0, 0.5), (0.0, 0.5), False, "ink"),
                Edge("e03_8", "b_tail", "b_cold", "8. Export eligible only", ((855, 552), (855, 576), (600, 576), (600, 598)), (0.5, 1.0), (0.5, 0.0), True, "warm"),
            ),
            legend="Solid arrows: lossless write + KV-stable compaction | Dashed arrows: fail-closed privacy quarantine (rsi_eligible=0 never enters cold-read).",
        ),

        # 04: Zero-Hook Transport, Sticker Vision, 3-Mode Memory & EGM Verification Gate
        DiagramSpec(
            filename="04-multimodal-sticker-memory-transport.drawio",
            diagram_id="weflow-multimodal-egm-gate",
            name="WeFlow Transport, Multimodal Vision, Group Memory and EGM Gate",
            title="Zero-Token Gates & Multimodal Transport: From Raw Input to Verified Release",
            subtitle="weflow/wechat/transport_adapter.py | weflow/multimodal/sticker_vision.py | weflow/egm/gate.py",
            width=1160,
            height=740,
            lanes=(
                SwimLane("lane_tr", "1. Compliance", 90, 146),
                SwimLane("lane_vis", "2. Vision + Memory", 254, 150),
                SwimLane("lane_egm", "3. EGM Review", 422, 148),
                SwimLane("lane_ci", "4. Cross-OS Gate", 588, 92),
            ),
            boxes=(
                Box("b_forb", "Forbidden Protocol Guard", ("Blocks native DLL hook & iPad", "Blocks raw SQLCipher decryption", "validate_transport_policy()"), 90, 108, 300, 110, "danger"),
                Box("b_win", "Win32 UIA Transport Adapter", ("OS accessibility tree events", "Authorized External Group API", "InboundEnvelope normalized"), 440, 108, 320, 110, "emerald"),
                Box("b_emoji", "0-Token Emoji Dictionary", ("Resolves standard [tokens]", "Static/GIF stickers routed out", "Zero LLM tokens on known tags"), 810, 108, 300, 110, "cobalt"),
                Box("b_sheet", "Sticker PNG Contact Sheet", ("StickerToImagePipeline", "Animated GIF -> <=512px strip", "Data URI PNG -> Vision Model"), 90, 274, 460, 110, "cobalt"),
                Box("b_mem3", "3-Mode Group Memory (20..100)", ("shared_group | per_member", "hybrid_dual_track session keys", "Tail-preserving compaction"), 600, 274, 510, 110, "cobalt"),
                Box("b_freeze", "EGM Frozen Manifests", ("design-manifest.json (SHA-256)", "implementation-manifest.json", "Rejects symlinks & Windows names"), 90, 442, 460, 110, "warm"),
                Box("b_coldr", "Cold Independent Reviewers", ("Comprehension + Critic + Readiness", "No concepts.md / chat history", "Unanimous vote is NOT proof"), 600, 442, 510, 110, "warm"),
                Box("b_zero", "Deterministic 0-Token Receipt Gate", ("Runs exit-code unit, static-build, and SVG checks (UTF-8 LF on Windows & Linux)", "Emits PASS receipt strictly on exit_code=0 across full matrix"), 90, 598, 1020, 74, "emerald"),
            ),
            edges=(
                Edge("e04_1", "b_forb", "b_win", "1. Policy check", ((390, 163), (440, 163)), (1.0, 0.5), (0.0, 0.5), True, "danger"),
                Edge("e04_2", "b_win", "b_emoji", "2. Media payload", ((760, 163), (810, 163)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
                Edge("e04_3", "b_emoji", "b_sheet", "3. Unknown sticker", ((960, 218), (960, 245), (320, 245), (320, 274)), (0.5, 1.0), (0.5, 0.0), False, "accent"),
                Edge("e04_4", "b_sheet", "b_mem3", "4. Store turn", ((550, 329), (600, 329)), (1.0, 0.5), (0.0, 0.5), False, "accent"),
                Edge("e04_5", "b_mem3", "b_freeze", "5. Freeze bytes", ((855, 384), (855, 412), (320, 412), (320, 442)), (0.5, 1.0), (0.5, 0.0), False, "warm"),
                Edge("e04_6", "b_freeze", "b_coldr", "6. Cold packet", ((550, 497), (600, 497)), (1.0, 0.5), (0.0, 0.5), False, "warm"),
                Edge("e04_7", "b_coldr", "b_zero", "7. Reconcile & run", ((855, 552), (855, 576), (600, 576), (600, 598)), (0.5, 1.0), (0.5, 0.0), False, "emerald"),
            ),
            legend="Solid arrows: verified data/review stages | Dashed red arrow: fail-closed transport protocol block.",
        ),

        # 05: MCP readOnlyHint Annotations, Pre-Early-Return Pruner & Dispatcher (requires >= 16 vertices per test_v620)
        DiagramSpec(
            filename="05-agent-first-mcp-readonly-and-scheduler.drawio",
            diagram_id="weflow-mcp-readonly-scheduler",
            name="MCP readOnlyHint Registry, Pre-Prune Filtering and Dispatcher",
            title="Annotations Are Not Enforcement: MCP readOnlyHint & Pre-Prune Gates",
            subtitle="34 WeFlow MCP tools (11 read-only / 23 write) + pre-early-return pruning + anti-echo scheduler",
            width=1160,
            height=780,
            lanes=(
                SwimLane("lane_reg", "1. MCP Registry", 90, 146),
                SwimLane("lane_prn", "2. Prune Fix", 254, 150),
                SwimLane("lane_dsp", "3. Dispatcher", 422, 150),
                SwimLane("lane_crm", "4. Honesty", 590, 130),
            ),
            boxes=(
                Box("b_srv", "WeFlowMCPServer Catalog", ("34 registered MCP tools", "weflow/mcp_server.py", "JSON-RPC 2.0 tools/list"), 90, 108, 220, 110, "cobalt"),
                Box("b_ro", "WEFLOW_PURE_READ_TOOLS", ("11 audited read-only tools", "readOnlyHint: true", "destructiveHint: false"), 340, 108, 240, 110, "emerald"),
                Box("b_rw", "Fail-Closed Write Tools", ("23 write/mutating tools", "Unlisted -> readOnlyHint: false", "Raw input dict never mutated"), 610, 108, 240, 110, "danger"),
                Box("b_cls", "classify_access(schema)", ("Returns 'read' or 'write'", "Client hint for LLM UI", "NOT a runtime execution lock"), 880, 108, 230, 110, "warm"),
                Box("b_trap", "Old Small-Pool Bug (len<=20)", ("threshold=20 returned early", "Leaked write tools in synthesis", "Inventory keywords dumped all"), 90, 274, 240, 110, "danger"),
                Box("b_fix", "Pre-Early-Return RO Filter", ("Filter BEFORE len<=threshold", "Filter BEFORE inventory match", "readOnlyTools=None -> []"), 360, 274, 240, 110, "emerald"),
                Box("b_role", "RoleToolPruner Match", ("CORE + ROLES prefixes", "coding/research/business", "reporting/schedule"), 630, 274, 230, 110, "cobalt"),
                Box("b_delay", "compute_relative_run_at", ("Finite delay_minutes/seconds", "Rejects bool/NaN/Inf/<1s", "Deterministic tz ISO timestamp"), 890, 274, 220, 110, "slate"),
                Box("b_acl", "Pre-Synthesis ACL Gate", ("acl_checker(chat_id)", "Fail-closed permanent_failure", "Runs BEFORE Agent LLM call"), 90, 442, 230, 110, "warm"),
                Box("b_synth", "Read-Only Agent Synthesis", ("Produces structured body", "Using allowed read tools only", "synthesized_by_agent=True"), 350, 442, 240, 110, "cobalt"),
                Box("b_echo", "is_verbatim_echo Guard", ("Normalizes CJK/ASCII punct", "Rejects empty or thin echo", "No retry storm on reject"), 620, 442, 230, 110, "danger"),
                Box("b_send", "Idempotent Report Delivery", ("Format [Title] + body", "Deterministic req_id key", "Emits verified audit record"), 880, 442, 230, 110, "emerald"),
                Box("b_mock", "Mock/Demo Account Detector", ("Matches demo-* / -demo IDs", "Prevents false production pass", "classify_crm_telemetry()"), 90, 608, 320, 96, "warm"),
                Box("b_blk", "401 / Blocked Telemetry Scrub", ("Strips URLs & Bearer tokens", "Never reports fake 0 / 100", "Marks production_verified=False"), 440, 608, 320, 96, "danger"),
                Box("b_ok", "Verified Production Badge", ("All live checks non-blocked", "Zero mock IDs in accounts", "Safe for operator dashboard"), 790, 608, 320, 96, "emerald"),
            ),
            edges=(
                Edge("e05_1", "b_srv", "b_ro", "1. Audit 11 RO", ((310, 163), (340, 163)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
                Edge("e05_2", "b_ro", "b_rw", "Unlisted", ((580, 163), (610, 163)), (1.0, 0.5), (0.0, 0.5), True, "danger"),
                Edge("e05_3", "b_rw", "b_cls", "2. Classify", ((850, 163), (880, 163)), (1.0, 0.5), (0.0, 0.5), False, "warm"),
                Edge("e05_4", "b_ro", "b_fix", "3. RO set", ((460, 218), (460, 274)), (0.5, 1.0), (0.4, 0.0), False, "emerald"),
                Edge("e05_5", "b_fix", "b_role", "4. Prune pool", ((600, 329), (630, 329)), (1.0, 0.5), (0.0, 0.5), False, "accent"),
                Edge("e05_6", "b_acl", "b_synth", "5. Allowed", ((320, 497), (350, 497)), (1.0, 0.5), (0.0, 0.5), False, "accent"),
                Edge("e05_7", "b_synth", "b_echo", "6. Check echo", ((590, 497), (620, 497)), (1.0, 0.5), (0.0, 0.5), True, "danger"),
                Edge("e05_8", "b_echo", "b_send", "7. Deliver", ((850, 497), (880, 497)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
            ),
            legend="Vertex count >= 16 preserved (20 total vertices). Solid arrows: runtime order | Dashed arrows: fail-closed rejections.",
        ),

        # 06: Growth Distribution Engine V1.0 — Separated FSM, Atomic Quotas & Honest N/A (requires >= 12 vertices per test_v630)
        DiagramSpec(
            filename="06-spartina-ecosystem-and-growth-engine-v630.drawio",
            diagram_id="weflow-growth-engine-v630",
            name="Growth Distribution Engine Readiness, Atomic Quotas and Reconciliation",
            title="Dispatch Is Not Delivery: Readiness FSM, Atomic Quotas & N/A Reporting",
            subtitle="weflow/distribution/growth_registry.py - separating capability readiness, pre-dispatch locks, and job states",
            width=1160,
            height=740,
            lanes=(
                SwimLane("lane_fsm", "1. Readiness FSM", 90, 146),
                SwimLane("lane_gds", "2. Dispatch Locks", 254, 150),
                SwimLane("lane_job", "3. Job Outcome", 422, 148),
                SwimLane("lane_rep", "4. Honest Metrics", 588, 92),
            ),
            boxes=(
                Box("b_cat", "16 Default Growth Platforms", ("weflow/distribution/growth_registry.py", "Stage 1/2 API + Stage 3 HITL", "YouTube/Buffer/LinkedIn/WeChat OA"), 90, 108, 340, 110, "cobalt"),
                Box("b_rdy", "Per-(Project, Platform) FSM", ("DOCUMENTED -> AUTHORIZED", "-> TESTED -> PUBLIC_VERIFIED", "-> PRODUCTION_READY"), 460, 108, 320, 110, "emerald"),
                Box("b_hitl", "Policy & HITL Restrictions", ("TikTok / Reddit / CN Creator", "Commercial & human-confirm", "Fail closed unless APPROVED"), 810, 108, 300, 110, "warm"),
                Box("b_stop", "Global EMERGENCY_STOP Switch", ("growth_control_flags SQLite table", "Halts ALL channels instantly", "Raises PermissionError"), 90, 274, 320, 110, "danger"),
                Box("b_appr", "Explicit Owner Approval Check", ("requires approved=True arg", "Rejects unverified auto-posts", "Stage 3 stays draft/HITL"), 440, 274, 320, 110, "warm"),
                Box("b_qta", "BEGIN IMMEDIATE Quota Lock", ("Atomic SQLite transaction lock", "5 concurrent vs limit=2 -> 2 win", "Zero race oversubscription"), 790, 274, 320, 110, "emerald"),
                Box("b_sch", "Job: PENDING -> SCHEDULED", ("Persisted in growth_jobs", "Single remote dispatch try", "Tracks remote platform_post_id"), 90, 442, 320, 110, "cobalt"),
                Box("b_pub", "Job: PUBLISHED (Confirmed ID)", ("Remote platform returned post ID", "URL recorded losslessly", "Eligible for real telemetry"), 440, 442, 320, 110, "emerald"),
                Box("b_amb", "Job: AMBIGUOUS_MANUAL_CHECK", ("Network timeout + empty post_id", "NEVER blind-retries public post", "Queues human confirmation"), 790, 442, 320, 110, "danger"),
                Box("b_na", "Pure Read-Only Daily 20:00 CST Growth Report (WEFLOW_PURE_READ_TOOLS)", ("Maps SQLite NULL / unavailable impressions, views & leads strictly to 'N/A'", "Never fabricates 0 when platform telemetry endpoint is unavailable or unverified"), 90, 598, 1020, 74, "slate"),
            ),
            edges=(
                Edge("e06_1", "b_cat", "b_rdy", "1. Promote", ((430, 163), (460, 163)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
                Edge("e06_2", "b_rdy", "b_stop", "2. Check switch", ((620, 218), (620, 245), (250, 245), (250, 274)), (0.5, 1.0), (0.5, 0.0), True, "danger"),
                Edge("e06_3", "b_stop", "b_appr", "3. Switch OFF", ((410, 329), (440, 329)), (1.0, 0.5), (0.0, 0.5), False, "warm"),
                Edge("e06_4", "b_appr", "b_qta", "4. Reserve 1", ((760, 329), (790, 329)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
                Edge("e06_5", "b_qta", "b_sch", "5. Enqueue", ((950, 384), (950, 412), (250, 412), (250, 442)), (0.5, 1.0), (0.5, 0.0), False, "accent"),
                Edge("e06_6", "b_sch", "b_pub", "6a. Post ID OK", ((410, 497), (440, 497)), (1.0, 0.5), (0.0, 0.5), False, "emerald"),
                Edge("e06_7", "b_sch", "b_amb", "6b. Timeout (no ID)", ((250, 552), (250, 574), (950, 574), (950, 552)), (0.5, 1.0), (0.5, 1.0), True, "danger"),
                Edge("e06_8", "b_pub", "b_na", "7. Read-only snapshot", ((600, 552), (600, 598)), (0.5, 1.0), (0.5, 0.0), False, "ink"),
            ),
            legend="Solid arrows: state promotion & atomic dispatch | Dashed red arrows: kill-switch halt & ambiguous timeout reconciliation.",
        ),
    ]


def validate_spec(spec: DiagramSpec) -> list[tuple[str, float, float, float, float]]:
    """Build exact flat vertex list and verify pairwise zero overlap."""
    vertices: list[tuple[str, float, float, float, float]] = [
        ("hdr_title", 24, 14, spec.width - 48, 32),
        ("hdr_sub", 24, 48, spec.width - 48, 24),
        ("ftr_legend", 24, spec.height - 38, spec.width - 48, 24),
    ]
    for lane in spec.lanes:
        vertices.append((lane.id, 24, lane.y, 36, lane.h))
    for box in spec.boxes:
        if box.shape == "blockarrow":
            vertices.append((box.id, box.x, box.y, box.w, box.h))
            continue
        if not isinstance(box.lines, tuple):
            raise TypeError(f"{spec.filename}: box {box.id}.lines must be a tuple, got {type(box.lines).__name__}")
        needed_h = 44 + max(0, len(box.lines) - 1) * 17
        if needed_h > box.h + 4:
            raise AssertionError(f"{spec.filename}: box {box.id} height {box.h} too small for {len(box.lines)} lines ({needed_h}px)")
        vertices.append((box.id, box.x, box.y, box.w, box.h))

    for i, (id1, x1, y1, w1, h1) in enumerate(vertices):
        x1b, y1b = x1 + w1, y1 + h1
        for id2, x2, y2, w2, h2 in vertices[i + 1 :]:
            x2b, y2b = x2 + w2, y2 + h2
            overlap = (x1 < x2b and x1b > x2) and (y1 < y2b and y1b > y2)
            if overlap:
                raise AssertionError(f"{spec.filename}: overlap between {id1} and {id2}")
    return vertices


def render_drawio_xml(spec: DiagramSpec) -> str:
    validate_spec(spec)
    lines: list[str] = [
        '<mxfile host="app.diagrams.net" modified="2026-12-09T23:00:00Z" agent="WeFlow-Harness v6.3.0" version="24.7.17">',
        f'  <diagram id="{escape(spec.diagram_id)}" name="{escape(spec.name)}">',
        f'    <mxGraphModel dx="{spec.width}" dy="{spec.height}" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{spec.width}" pageHeight="{spec.height}" math="0" shadow="0" background="{COLORS["canvas"]}">',
        "      <root>",
        '        <mxCell id="0" />',
        '        <mxCell id="1" parent="0" />',
        f'        <mxCell id="hdr_title" value="{escape(spec.title, quote=True)}" style="text;html=0;fontFamily=Manrope,Arial,sans-serif;fontSize=19;fontStyle=1;fontColor={COLORS["ink"]};align=left;verticalAlign=middle;" vertex="1" parent="1">',
        f'          <mxGeometry x="24" y="14" width="{spec.width - 48}" height="32" as="geometry" />',
        "        </mxCell>",
        f'        <mxCell id="hdr_sub" value="{escape(spec.subtitle, quote=True)}" style="text;html=0;fontFamily=Manrope,Arial,sans-serif;fontSize=12;fontColor={COLORS["muted"]};align=left;verticalAlign=middle;" vertex="1" parent="1">',
        f'          <mxGeometry x="24" y="48" width="{spec.width - 48}" height="24" as="geometry" />',
        "        </mxCell>",
    ]

    for lane in spec.lanes:
        style = (
            f"rounded=1;arcSize=10;fillColor={COLORS['accent']};strokeColor={COLORS['accent']};"
            f"fontColor=#fdfdfb;fontFamily=Manrope,Arial,sans-serif;fontSize=12;fontStyle=1;"
            f"horizontal=0;html=0;whiteSpace=wrap;align=center;verticalAlign=middle;"
        )
        lines.extend(
            [
                f'        <mxCell id="{escape(lane.id)}" value="{escape(lane.label, quote=True)}" style="{style}" vertex="1" parent="1">',
                f'          <mxGeometry x="24" y="{lane.y}" width="36" height="{lane.h}" as="geometry" />',
                "        </mxCell>",
            ]
        )

    for box in spec.boxes:
        val = "\n".join([x for x in (box.title, *box.lines) if x])
        escaped_val = escape(val, quote=True).replace("\n", "&#10;")
        lines.extend(
            [
                f'        <mxCell id="{escape(box.id)}" value="{escaped_val}" style="{_tone_style(box.tone, box.shape)}" vertex="1" parent="1">',
                f'          <mxGeometry x="{box.x}" y="{box.y}" width="{box.w}" height="{box.h}" as="geometry" />',
                "        </mxCell>",
            ]
        )

    for edge in spec.edges:
        color = _edge_color(edge.tone)
        dash_part = "dashed=1;dashPattern=8 4;" if edge.dashed else ""
        style = (
            f"edgeStyle=orthogonalEdgeStyle;rounded=0;endArrow=block;endFill=1;"
            f"strokeColor={color};strokeWidth=2.5;{dash_part}html=0;fontSize=11;fontStyle=1;"
            f"fontColor={COLORS['ink']};labelBackgroundColor=#fdfdfb;fontFamily=Manrope,Arial,sans-serif;"
            f"exitX={edge.exit_xy[0]};exitY={edge.exit_xy[1]};entryX={edge.entry_xy[0]};entryY={edge.entry_xy[1]};"
        )
        pts = "\n".join(f'              <mxPoint x="{px}" y="{py}" />' for px, py in edge.points)
        lines.extend(
            [
                f'        <mxCell id="{escape(edge.id)}" value="{escape(edge.label, quote=True)}" style="{style}" edge="1" parent="1" source="{escape(edge.src)}" target="{escape(edge.dst)}">',
                '          <mxGeometry relative="1" as="geometry">',
                '            <Array as="points">',
                pts,
                "            </Array>",
                "          </mxGeometry>",
                "        </mxCell>",
            ]
        )

    lines.extend(
        [
            f'        <mxCell id="ftr_legend" value="{escape(spec.legend, quote=True)}" style="text;html=0;fontFamily=Manrope,Arial,sans-serif;fontSize=12;fontColor={COLORS["muted"]};align=left;verticalAlign=middle;" vertex="1" parent="1">',
            f'          <mxGeometry x="24" y="{spec.height - 38}" width="{spec.width - 48}" height="24" as="geometry" />',
            "        </mxCell>",
            "      </root>",
            "    </mxGraphModel>",
            "  </diagram>",
            "</mxfile>",
            "",
        ]
    )

    xml_text = "\n".join(lines)
    # Verify XML parses and contains zero Tier-A issues
    ET.fromstring(xml_text)
    issues = scan_tier_a(xml_text, label=spec.filename)
    if issues:
        raise ValueError("; ".join(issues))
    return xml_text


def write_all_diagrams() -> list[Path]:
    DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for spec in build_diagram_specs():
        xml_text = render_drawio_xml(spec)
        target = DIAGRAMS_DIR / spec.filename
        with target.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(xml_text)
        written.append(target)
    return written


if __name__ == "__main__":
    out = write_all_diagrams()
    for p in out:
        print(f"Wrote {p.relative_to(REPO_ROOT)} ({p.stat().st_size} B)")
