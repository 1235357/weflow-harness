"""Accessible structured HTML node-and-edge reader for panel diagrams."""
from __future__ import annotations

from html import escape
from weflow_site.visual_panels import CHAPTER_PANEL_SPECS


def render_accessible_panel_list(slug: str) -> str:
    """Build a structured HTML fallback list describing panels, nodes, and edges."""
    spec = CHAPTER_PANEL_SPECS[slug]
    items: list[str] = []
    for panel in spec["panels"]:
        node_map = {n["id"]: n["label"] for n in panel.get("nodes", [])}
        for pill in panel.get("pills", []):
            node_map[pill["id"]] = pill["label"]
        node_rows = "".join(
            f'<li><strong>{escape(n["label"])}</strong> — {escape("; ".join(n["sub"]))}</li>'
            for n in panel.get("nodes", [])
        )
        edge_rows = "".join(
            f'<li>{escape(node_map.get(e["from"], e["from"]))} -&gt; {escape(node_map.get(e["to"], e["to"]))} '
            f'({escape(e["label"])}{"; dashed/fallback" if e.get("dashed") else ""})</li>'
            for e in panel.get("edges", [])
        )
        items.append(
            f'<section class="accessible-panel"><h3>{escape(panel["title"])}</h3>'
            f'<ul>{node_rows}</ul>'
            + (f'<ol class="accessible-edges">{edge_rows}</ol>' if edge_rows else "")
            + "</section>"
        )
    return '<div class="relationship-map">' + "".join(items) + "</div>"
