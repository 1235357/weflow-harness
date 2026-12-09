"""Deterministic stdlib Draw.io XML -> standalone portable SVG renderer with embedded pinned Manrope."""
from __future__ import annotations

from html import escape
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from weflow_site.sanitization import scan_tier_b
from weflow_site.typography_assets import manrope_data_uri

DIAGRAMS_DIR = REPO_ROOT / "docs" / "diagrams"
OUT_SVG_DIR = Path(__file__).resolve().parent / "figures" / "drawio"


def _parse_style(style_str: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in (style_str or "").split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _color_id(hex_color: str) -> str:
    return re.sub(r"[^0-9a-zA-Z]", "", hex_color or "334155")


def render_drawio_file_to_svg(drawio_path: Path, data_uri: str, ofl_text: str) -> str:
    root = ET.fromstring(drawio_path.read_text(encoding="utf-8"))
    model = root.find(".//mxGraphModel")
    if model is None:
        raise ValueError(f"Missing mxGraphModel in {drawio_path}")
    width = int(float(model.attrib.get("pageWidth", "1160")))
    height = int(float(model.attrib.get("pageHeight", "740")))
    bg = model.attrib.get("background", "#f7f8fa")

    vertices: list[tuple[str, str, dict[str, str], float, float, float, float]] = []
    edges: list[tuple[str, str, dict[str, str], list[tuple[float, float]]]] = []

    for cell in root.findall(".//mxCell"):
        cid = cell.attrib.get("id", "")
        style = _parse_style(cell.attrib.get("style", ""))
        val = cell.attrib.get("value", "")
        geo = cell.find("mxGeometry")
        if cell.attrib.get("vertex") == "1" and geo is not None:
            vertices.append(
                (
                    cid,
                    val,
                    style,
                    float(geo.attrib["x"]),
                    float(geo.attrib["y"]),
                    float(geo.attrib["width"]),
                    float(geo.attrib["height"]),
                )
            )
        elif cell.attrib.get("edge") == "1" and geo is not None:
            pts: list[tuple[float, float]] = []
            arr = geo.find("Array[@as='points']")
            if arr is not None:
                for pt in arr.findall("mxPoint"):
                    pts.append((float(pt.attrib["x"]), float(pt.attrib["y"])))
            edges.append((cid, val, style, pts))

    # Build marker defs per unique stroke color
    edge_colors = sorted({s.get("strokeColor", "#334155") for _, _, s, _ in edges})
    defs_lines = [
        f'    <marker id="arrow-{_color_id(col)}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        f'<path d="M0 0 L10 5 L0 10 Z" fill="{escape(col)}" /></marker>'
        for col in edge_colors
    ]

    svg_parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(drawio_path.stem)}">',
        "  <style>",
        f"    @font-face {{ font-family: Manrope; src: url('{data_uri}') format('truetype'); font-weight: 200 800; font-style: normal; }}",
        "    text { font-family: Manrope, Arial, sans-serif; }",
        "    .wf-title { font-size: 19px; font-weight: 700; }",
        "    .wf-sub { font-size: 13px; font-weight: 500; }",
        "    .wf-lane { font-size: 12px; font-weight: 700; text-anchor: middle; dominant-baseline: middle; }",
        "    .wf-card-title { font-size: 13px; font-weight: 700; }",
        "    .wf-card-line { font-size: 12px; font-weight: 500; }",
        "    .wf-edge-lbl { font-size: 11px; font-weight: 700; text-anchor: middle; }",
        "  </style>",
        f"  <metadata>{escape(ofl_text)}</metadata>",
        f"  <defs>\n" + "\n".join(defs_lines) + "\n  </defs>",
        f'  <rect x="0" y="0" width="{width}" height="{height}" fill="{escape(bg)}" />',
    ]

    # Subtle lane guide dividers (purely visual SVG guides inside gaps, zero effect on .drawio vertices)
    lane_ys = sorted([y for cid, _, _, _, y, _, _ in vertices if cid.startswith("lane_")])
    for ly in lane_ys[1:]:
        div_y = ly - 9
        svg_parts.append(f'  <line x1="72" y1="{div_y:.0f}" x2="{width - 36}" y2="{div_y:.0f}" stroke="#d8dfeb" stroke-width="1.5" stroke-dasharray="6 4" />')

    for cid, val, style, x, y, w, h in vertices:
        fill = style.get("fillColor", "#ffffff")
        stroke = style.get("strokeColor", "#234ccf")
        ink = style.get("fontColor", "#172033")
        if cid in ("hdr_title", "hdr_sub", "ftr_legend"):
            cls = "wf-title" if cid == "hdr_title" else "wf-sub"
            svg_parts.append(
                f'  <text x="{x:.0f}" y="{y + h * 0.65:.0f}" class="{cls}" fill="{escape(ink)}">{escape(val)}</text>'
            )
            continue

        if style.get("horizontal") == "0":
            cx, cy = x + w / 2, y + h / 2
            svg_parts.append(
                f'  <g data-vertex="{escape(cid)}">'
                f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="6" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="1.5" />'
                f'<text x="{cx:.1f}" y="{cy:.1f}" class="wf-lane" fill="{escape(ink)}" transform="rotate(-90 {cx:.1f} {cy:.1f})">{escape(val)}</text>'
                f"</g>"
            )
            continue

        card_lines = val.split("\n")
        title_line = card_lines[0] if card_lines else ""
        body_lines = card_lines[1:]
        text_nodes = [
            f'<text x="{x + 12:.0f}" y="{y + 24:.0f}" class="wf-card-title" fill="{escape(ink)}">{escape(title_line)}</text>'
        ]
        for idx, bl in enumerate(body_lines):
            text_nodes.append(
                f'<text x="{x + 12:.0f}" y="{y + 44 + idx * 17:.0f}" class="wf-card-line" fill="{escape(ink)}">{escape(bl)}</text>'
            )
        svg_parts.append(
            f'  <g data-vertex="{escape(cid)}">'
            f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="8" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="2" />'
            + "".join(text_nodes)
            + "</g>"
        )

    for cid, val, style, pts in edges:
        if len(pts) < 2:
            continue
        col = style.get("strokeColor", "#334155")
        dash = ' stroke-dasharray="8 4"' if style.get("dashed") == "1" else ""
        pts_str = " ".join(f"{px:.0f},{py:.0f}" for px, py in pts)
        # Position label near longest segment midpoint with crisp white pill behind it
        best_mid = ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
        best_len = -1.0
        for p1, p2 in zip(pts, pts[1:]):
            seg = abs(p2[0] - p1[0]) + abs(p2[1] - p1[1])
            if seg > best_len:
                best_len = seg
                best_mid = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        mx, my = best_mid
        lbl_w = max(56, len(val) * 6.8 + 12)
        svg_parts.append(
            f'  <g data-edge="{escape(cid)}">'
            f'<polyline points="{pts_str}" fill="none" stroke="{escape(col)}" stroke-width="2.5"{dash} marker-end="url(#arrow-{_color_id(col)})" />'
            + (
                f'<rect x="{mx - lbl_w / 2:.1f}" y="{my - 10:.1f}" width="{lbl_w:.1f}" height="18" rx="4" fill="#ffffff" stroke="#d8dfeb" stroke-width="1" />'
                f'<text x="{mx:.1f}" y="{my + 3:.1f}" class="wf-edge-lbl" fill="#172033">{escape(val)}</text>'
                if val
                else ""
            )
            + "</g>"
        )

    svg_parts.append("</svg>")
    svg_text = "\n".join(svg_parts) + "\n"
    ET.fromstring(svg_text)
    issues = scan_tier_b(svg_text, label=f"{drawio_path.stem}.svg")
    if issues:
        raise ValueError("; ".join(issues))
    return svg_text


def render_all_drawio_svgs() -> list[Path]:
    data_uri, ofl_text = manrope_data_uri()
    OUT_SVG_DIR.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for drawio_path in sorted(DIAGRAMS_DIR.glob("*.drawio")):
        svg_text = render_drawio_file_to_svg(drawio_path, data_uri, ofl_text)
        target = OUT_SVG_DIR / f"{drawio_path.stem}.svg"
        with target.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(svg_text)
        written.append(target)
    return written


if __name__ == "__main__":
    files = render_all_drawio_svgs()
    for p in files:
        print(f"Rendered {p.relative_to(REPO_ROOT)} ({p.stat().st_size} B)")
