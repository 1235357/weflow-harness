"""Responsive small-multiple SVG figure specs & generator for Chapters 01..06.

Every panel uses viewBox="0 0 360 H", >=17px body text, >=19px titles, >=16px edge/legend text,
<=22 chars AND <=228px hmtx advance width inside 272px cards, and >=16px/20px pill clearance.
"""
from __future__ import annotations

from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from weflow_site.font_width import FontMetricMeasurer
from weflow_site.sanitization import scan_tier_b

_MEASURER = FontMetricMeasurer()

CHAPTER_PANEL_SPECS: dict[str, dict] = {
    "ch01": {
        "title": "Decoupled 3-tier execution and model failover",
        "legend": "Solid arrows: primary request path across Edge, Hub, and Control Plane. Dashed lines: try the next eligible tier after an error. Pill H links shared PowerContext scope across panels.",
        "panels": [
            {
                "key": "runtime",
                "title": "A. Primary Runtime",
                "nodes": [
                    {"id": "edge", "label": "1. Thin Edge Client", "sub": ["edge_heartbeat.py", "Optional memory trim"], "tone": "emerald", "badge": ""},
                    {"id": "hub", "label": "H. PowerContext Hub", "sub": ["Scoped artifact ledger", "Single-winner lock"], "tone": "cobalt", "badge": "H"},
                    {"id": "ctrl", "label": "3. MCP Control", "sub": ["11 read-only of 34", "Pre-prune allowlist"], "tone": "cobalt", "badge": ""},
                    {"id": "pri", "label": "4. First model tier", "sub": ["Check context size", "Check circuit state"], "tone": "slate", "badge": ""},
                ],
                "edges": [
                    {"id": "e1", "from": "edge", "to": "hub", "label": "Scoped event", "dashed": False},
                    {"id": "e2", "from": "hub", "to": "ctrl", "label": "Verified brief", "dashed": False},
                    {"id": "e3", "from": "ctrl", "to": "pri", "label": "Pruned tool call", "dashed": False},
                ],
            },
            {
                "key": "failover",
                "title": "B. Standby Failover",
                "pills": [{"id": "hub_ref", "ref": "hub", "label": "H. PowerContext Hub"}],
                "nodes": [
                    {"id": "brk", "label": "Circuit Breaker", "sub": ["Tracks call failures", "Halts retries early"], "tone": "danger", "badge": ""},
                    {"id": "bk", "label": "Next eligible tier", "sub": ["Try another model", "Check window again"], "tone": "warm", "badge": ""},
                ],
                "edges": [
                    {"id": "e4", "from": "hub_ref", "to": "brk", "label": "Timeout trip", "dashed": True},
                    {"id": "e5", "from": "brk", "to": "bk", "label": "Failover route", "dashed": True},
                ],
            },
        ],
    },
    "ch02": {
        "title": "Two-way scope isolation and dual-floor abstention",
        "legend": "Solid arrows: intersect up to 40 global FTS matches with authorized IDs before rank fusion. Dashed path: abstention gate when both topVec < 0.64 and topBm25 < 4.5 (or < 0.35 without vectors).",
        "panels": [
            {
                "key": "scope",
                "title": "A. Pre-Rank Isolation",
                "nodes": [
                    {"id": "role", "label": "1. Role Resolver", "sub": ["client / sales / dev", "Unknown fails closed"], "tone": "cobalt", "badge": ""},
                    {"id": "acl", "label": "2. Scope & Provenance", "sub": ["Holds isolated scopes", "user_fact beats AI"], "tone": "warm", "badge": "S"},
                    {"id": "fts", "label": "3. Hybrid Score Matrix", "sub": ["FTS cap: 40 matches", "RRF weighted merge"], "tone": "cobalt", "badge": ""},
                ],
                "edges": [
                    {"id": "e1", "from": "role", "to": "acl", "label": "Allowed domains", "dashed": False},
                    {"id": "e2", "from": "acl", "to": "fts", "label": "Eligible rows", "dashed": False},
                ],
            },
            {
                "key": "abstain",
                "title": "B. Evidence Abstention",
                "pills": [{"id": "acl_ref", "ref": "acl", "label": "S. Eligible Pool"}],
                "nodes": [
                    {"id": "guard", "label": "4. Hard Guardrails", "sub": ["Redacts secrets/hosts", "Verifies numbers"], "tone": "emerald", "badge": ""},
                    {"id": "gate", "label": "5. Abstention Gate", "sub": ["topVec<0.64 + bm25<4.5", "Refuses weak evidence"], "tone": "danger", "badge": ""},
                ],
                "edges": [
                    {"id": "e3", "from": "acl_ref", "to": "guard", "label": "Top-K chunks", "dashed": False},
                    {"id": "e4", "from": "guard", "to": "gate", "label": "Floor miss -> halt", "dashed": True},
                ],
            },
        ],
    },
    "ch03": {
        "title": "Lossless ledger and prefix-stable compaction",
        "legend": "Solid path: raw turns appended losslessly to WAL + JSONL; compiler locks immutable 16-hex prefix_hash while keeping verbatim tail_keep turns.",
        "panels": [
            {
                "key": "ingest",
                "title": "A. Lossless Ledger",
                "nodes": [
                    {"id": "cls", "label": "1. exact is_private", "sub": ["Exact tokens + prefix", "Never bare substring"], "tone": "warm", "badge": "L"},
                    {"id": "wal", "label": "2. SQLite WAL + JSONL", "sub": ["Full raw turns kept", "rsi_eligible = 0 or 1"], "tone": "emerald", "badge": ""},
                    {"id": "cold", "label": "3. Scoped Cold-Read", "sub": ["Queries eligible=1", "Private excluded"], "tone": "danger", "badge": ""},
                ],
                "edges": [
                    {"id": "e1", "from": "cls", "to": "wal", "label": "Append lossless", "dashed": False},
                    {"id": "e2", "from": "wal", "to": "cold", "label": "Only eligible=1", "dashed": True},
                ],
            },
            {
                "key": "compact",
                "title": "B. KV Prefix Stability",
                "pills": [{"id": "wal_ref", "ref": "cls", "label": "L. WAL Window 20..100"}],
                "nodes": [
                    {"id": "hdr", "label": "4. Immutable Header", "sub": ["16-hex prefix_hash", "Cache hits stay high"], "tone": "cobalt", "badge": ""},
                    {"id": "tail", "label": "5. Verbatim Tail Keep", "sub": ["Older -> [system] note", "Recent tail untouched"], "tone": "cobalt", "badge": ""},
                ],
                "edges": [
                    {"id": "e3", "from": "wal_ref", "to": "hdr", "label": "Freeze sys rules", "dashed": False},
                    {"id": "e4", "from": "hdr", "to": "tail", "label": "Keep tail verbatim", "dashed": False},
                ],
            },
        ],
    },
    "ch04": {
        "title": "MCP tool filtering before early returns",
        "legend": "Solid arrows: filter read-only tools BEFORE checking threshold<=20 and BEFORE Agent synthesis. Dashed arrows: echo rejection without retry storms.",
        "panels": [
            {
                "key": "prune",
                "title": "A. Pre-Early-Return Fix",
                "nodes": [
                    {"id": "reg", "label": "1. readOnlyHint Audit", "sub": ["11 read-only of 34", "Unlisted fails closed"], "tone": "cobalt", "badge": "M"},
                    {"id": "flt", "label": "2. Filter BEFORE <=20", "sub": ["Drops write tools 1st", "Neutralizes pool trap"], "tone": "emerald", "badge": ""},
                    {"id": "rle", "label": "3. Role Prefix Match", "sub": ["Keeps CORE + ROLES", "Caps prompt bloat"], "tone": "cobalt", "badge": ""},
                ],
                "edges": [
                    {"id": "e1", "from": "reg", "to": "flt", "label": "RO allowlist", "dashed": False},
                    {"id": "e2", "from": "flt", "to": "rle", "label": "Safe RO pool", "dashed": False},
                ],
            },
            {
                "key": "dispatch",
                "title": "B. Dispatcher & Telemetry",
                "pills": [{"id": "reg_ref", "ref": "reg", "label": "M. Audited RO Only"}],
                "nodes": [
                    {"id": "acl", "label": "4. Pre-Synth ACL", "sub": ["Denies before Agent", "rejects verbatim echo"], "tone": "warm", "badge": ""},
                    {"id": "crm", "label": "5. Telemetry Honesty", "sub": ["Separates demo-* mock", "Scrubs URL & Bearer"], "tone": "danger", "badge": ""},
                ],
                "edges": [
                    {"id": "e3", "from": "reg_ref", "to": "acl", "label": "Synth body", "dashed": False},
                    {"id": "e4", "from": "acl", "to": "crm", "label": "Echo/401 reject", "dashed": True},
                ],
            },
        ],
    },
    "ch05": {
        "title": "Separating readiness FSM, quota locks, and job outcomes",
        "legend": "Solid path: promote readiness, acquire atomic quota, confirm post ID. Dashed paths: EMERGENCY_STOP halt or AMBIGUOUS_MANUAL_CHECK (no blind retry).",
        "panels": [
            {
                "key": "gates",
                "title": "A. Pre-Dispatch Gates",
                "nodes": [
                    {"id": "rdy", "label": "1. Readiness FSM", "sub": ["DOCUMENTED up to", "PRODUCTION_READY"], "tone": "cobalt", "badge": "Q"},
                    {"id": "kill", "label": "2. Kill-Switch + Gate", "sub": ["Checks EMERGENCY_STOP", "Requires approved=True"], "tone": "danger", "badge": ""},
                    {"id": "lock", "label": "3. BEGIN IMMEDIATE", "sub": ["SQLite atomic quota", "Limit 2: 2 win, 3 fail"], "tone": "emerald", "badge": ""},
                ],
                "edges": [
                    {"id": "e1", "from": "rdy", "to": "kill", "label": "Ready check", "dashed": False},
                    {"id": "e2", "from": "kill", "to": "lock", "label": "Switch OFF", "dashed": False},
                ],
            },
            {
                "key": "outcomes",
                "title": "B. Job & Honest Report",
                "pills": [{"id": "q_ref", "ref": "rdy", "label": "Q. Reserved QuotaSlot"}],
                "nodes": [
                    {"id": "amb", "label": "4. Timeout Handler", "sub": ["Empty post_id flags", "AMBIGUOUS_MANUAL"], "tone": "warm", "badge": ""},
                    {"id": "rep", "label": "5. Read-Only Report", "sub": ["NULL maps strictly to", "'N/A' (never fake 0)"], "tone": "slate", "badge": ""},
                ],
                "edges": [
                    {"id": "e3", "from": "q_ref", "to": "amb", "label": "Timeout (no ID)", "dashed": True},
                    {"id": "e4", "from": "amb", "to": "rep", "label": "Honest telemetry", "dashed": False},
                ],
            },
        ],
    },
    "ch06": {
        "title": "Zero-token gates, cold reviews, and cross-OS verification",
        "legend": "Solid path: frozen bytes feed cold reviewers and objective exit_code=0 checks across Windows & Linux. Unanimous agreement without current evidence does not certify.",
        "panels": [
            {
                "key": "egm",
                "title": "A. Frozen EGM Packets",
                "nodes": [
                    {"id": "frz", "label": "1. Manifest SHA-256", "sub": ["Excludes concepts/logs", "Rejects symlinks"], "tone": "cobalt", "badge": "E"},
                    {"id": "rv", "label": "2. Cold Review Roles", "sub": ["Comprehension, Critic", "and Readiness checks"], "tone": "warm", "badge": ""},
                    {"id": "led", "label": "3. Scoped Ledger", "sub": ["Blockers stay open", "Until fixed & re-run"], "tone": "danger", "badge": ""},
                ],
                "edges": [
                    {"id": "e1", "from": "frz", "to": "rv", "label": "Neutral packet", "dashed": False},
                    {"id": "e2", "from": "rv", "to": "led", "label": "Track findings", "dashed": True},
                ],
            },
            {
                "key": "ci",
                "title": "B. Cross-OS 0-Token CI",
                "pills": [{"id": "e_ref", "ref": "frz", "label": "E. Immutable SHA-256"}],
                "nodes": [
                    {"id": "win", "label": "4. Windows + Linux", "sub": ["PYTHONUTF8=1 + LF eol", "Python + Node 24 test"], "tone": "emerald", "badge": ""},
                    {"id": "bqa", "label": "5. Separated QA Scope", "sub": ["Local != CI != Public", "Verified step by step"], "tone": "slate", "badge": ""},
                ],
                "edges": [
                    {"id": "e3", "from": "e_ref", "to": "win", "label": "Run exit-code=0", "dashed": False},
                    {"id": "e4", "from": "win", "to": "bqa", "label": "Record evidence", "dashed": False},
                ],
            },
        ],
    },
}


def _check_panel_text_widths(slug: str, panel: dict) -> None:
    for pill in panel.get("pills", []):
        plbl = pill["label"]
        if len(plbl) > 22:
            raise ValueError(f"{slug}/{panel['key']}: pill label too long ({len(plbl)} > 22): {plbl!r}")
        w_pill = _MEASURER.measure_px(plbl, 17.0)
        if w_pill > 228.0:
            raise ValueError(f"{slug}/{panel['key']}: pill hmtx width {w_pill:.1f}px > 228px: {plbl!r}")
    for node in panel.get("nodes", []):
        lbl = node["label"]
        if len(lbl) > 22:
            raise ValueError(f"{slug}/{panel['key']}: title too long ({len(lbl)} > 22): {lbl!r}")
        w_title = _MEASURER.measure_px(lbl, 19.0)
        if w_title > 228.0:
            raise ValueError(f"{slug}/{panel['key']}: title hmtx width {w_title:.1f}px > 228px: {lbl!r}")
        for line in node.get("sub", []):
            if len(line) > 22:
                raise ValueError(f"{slug}/{panel['key']}: line too long ({len(line)} > 22): {line!r}")
            w_sub = _MEASURER.measure_px(line, 17.0)
            if w_sub > 228.0:
                raise ValueError(f"{slug}/{panel['key']}: line hmtx width {w_sub:.1f}px > 228px: {line!r}")
    for edge in panel.get("edges", []):
        elbl = edge["label"]
        if len(elbl) > 22:
            raise ValueError(f"{slug}/{panel['key']}: edge label too long ({len(elbl)} > 22): {elbl!r}")
        w_edge = _MEASURER.measure_px(elbl, 16.0)
        if w_edge > 210.0:
            raise ValueError(f"{slug}/{panel['key']}: edge hmtx width {w_edge:.1f}px > 210px: {elbl!r}")


def _tone_attrs(tone: str) -> tuple[str, str]:
    return {
        "emerald": ("#edf6f3", "#155e4a"),
        "warm": ("#f8f3e7", "#7d5612"),
        "danger": ("#faf1ef", "#9e3b28"),
        "slate": ("#f3f3ef", "#495163"),
    }.get(tone, ("#ebf0fc", "#002fa7"))


def render_panel_flow_html(slug: str) -> tuple[str, dict]:
    """Return (inline_html_fragment, spec) with responsive small-multiple SVGs (viewBox 360xH)."""
    if slug not in CHAPTER_PANEL_SPECS:
        raise KeyError(f"Unknown chapter panel slug: {slug}")
    spec = CHAPTER_PANEL_SPECS[slug]
    digest = sha256(json.dumps(spec, sort_keys=True).encode("utf-8")).hexdigest()

    panel_svgs: list[str] = []
    for panel in spec["panels"]:
        _check_panel_text_widths(slug, panel)
        body_parts: list[str] = [
            f'<text x="180" y="30" class="vf-title">{escape(panel["title"])}</text>'
        ]
        # Generous vertical pitch so edges + labels have >= 20px clear gap
        y_cursor = 56
        centers: dict[str, tuple[int, int, int]] = {}  # id -> (top_y, bottom_y, cx)

        for pill in panel.get("pills", []):
            px, pw, ph = 44, 272, 60
            body_parts.append(
                f'<g data-reference="{escape(pill["ref"])}">'
                f'<rect class="vf-port" x="{px}" y="{y_cursor}" width="{pw}" height="{ph}" rx="28" />'
                f'<text x="180" y="{y_cursor + 36}" class="vf-label">{escape(pill["label"])}</text>'
                f"</g>"
            )
            centers[pill["id"]] = (y_cursor, y_cursor + ph, 180)
            y_cursor += ph + 62

        for node in panel.get("nodes", []):
            nx, nw, nh = 44, 272, 108
            fill, stroke = _tone_attrs(node["tone"])
            badge_html = ""
            if node.get("badge"):
                badge_html = (
                    f'<circle cx="24" cy="{y_cursor + 24}" r="16" class="vf-badge" />'
                    f'<text x="24" y="{y_cursor + 30}" class="vf-badge-text">{escape(node["badge"])}</text>'
                )
            sub_tspans = "".join(
                f'<tspan x="180" dy="{0 if i == 0 else 23}">{escape(s)}</tspan>'
                for i, s in enumerate(node["sub"])
            )
            body_parts.append(
                f'<g data-node="{escape(node["id"])}">'
                f'<rect class="vf-node" x="{nx}" y="{y_cursor}" width="{nw}" height="{nh}" rx="10" style="fill:{fill};stroke:{stroke}" />'
                f"{badge_html}"
                f'<text x="180" y="{y_cursor + 34}" class="vf-node-title">{escape(node["label"])}</text>'
                f'<text x="180" y="{y_cursor + 64}" class="vf-label">{sub_tspans}</text>'
                f"</g>"
            )
            centers[node["id"]] = (y_cursor, y_cursor + nh, 180)
            y_cursor += nh + 62

        for edge in panel.get("edges", []):
            _, y_start, _ = centers[edge["from"]]
            y_end, _, _ = centers[edge["to"]]
            marker_id = f"{slug}-{panel['key']}-{edge['id']}"
            dash = ' stroke-dasharray="7 5"' if edge.get("dashed") else ""
            col = "#9e3b28" if edge.get("dashed") else "#002fa7"
            mid_y = (y_start + y_end) / 2
            lbl = edge["label"]
            lbl_w = min(220, max(96, len(lbl) * 9.8 + 18))
            body_parts.append(
                f'<g data-edge="{escape(edge["id"])}" data-from="{escape(edge["from"])}" data-to="{escape(edge["to"])}">'
                f'<defs><marker id="{escape(marker_id)}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
                f'<path d="M0 0 L10 5 L0 10 Z" fill="{col}" /></marker></defs>'
                f'<path class="vf-edge"{dash} style="stroke:{col}" marker-end="url(#{escape(marker_id)})" d="M180 {y_start} V{y_end - 8}" />'
                f'<rect x="{180 - lbl_w / 2:.1f}" y="{mid_y - 13:.1f}" width="{lbl_w:.1f}" height="24" rx="5" class="vf-pill-bg" />'
                f'<text x="180" y="{mid_y + 4:.1f}" class="vf-edge-lbl">{escape(lbl)}</text>'
                f"</g>"
            )

        total_h = y_cursor - 42
        svg_id = f"flow-{slug}-{panel['key']}"
        panel_svg = (
            f'<svg class="flow-panel" id="{escape(svg_id)}" viewBox="0 0 360 {total_h}" '
            f'role="img" aria-label="{escape(panel["title"], quote=True)}">'
            + "".join(body_parts)
            + "</svg>"
        )
        panel_svgs.append(panel_svg)

    legend_html = f'<p class="visual-legend">{escape(spec["legend"])}</p>'
    html = f'<div class="visual-flow visual-{escape(slug)}" data-source-digest="{digest}">{"".join(panel_svgs)}{legend_html}</div>'
    issues = scan_tier_b(html, label=f"panel:{slug}")
    if issues:
        raise ValueError("; ".join(issues))
    return html, spec
