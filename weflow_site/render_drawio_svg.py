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
        item = item.strip()
        if not item:
            continue
        if "=" in item:
            k, v = item.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            out[item] = "1"
    return out


def _color_id(hex_color: str) -> str:
    return re.sub(r"[^0-9a-zA-Z]", "", hex_color or "334155")


def _rects_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    pad: float = 0.0,
) -> bool:
    return (
        a[0] < b[2] + pad
        and a[2] > b[0] - pad
        and a[1] < b[3] + pad
        and a[3] > b[1] - pad
    )


def _clamp_pill_center(
    cx: float,
    cy: float,
    lbl_w: float,
    lbl_h: float,
    width: int,
    height: int,
) -> tuple[float, float]:
    min_x = 72.0 + lbl_w / 2.0
    max_x = float(width) - 24.0 - lbl_w / 2.0
    min_y = 76.0 + lbl_h / 2.0
    max_y = float(height) - 40.0 - lbl_h / 2.0
    clamped_x = min(max(cx, min_x), max_x) if min_x <= max_x else cx
    clamped_y = min(max(cy, min_y), max_y) if min_y <= max_y else cy
    return clamped_x, clamped_y


def _choose_edge_pill(
    mx: float,
    my: float,
    lbl_w: float,
    lbl_h: float,
    width: int,
    height: int,
    vertex_rects: list[tuple[float, float, float, float]],
    placed_pills: list[tuple[float, float, float, float]],
) -> tuple[float, float]:
    def _pill_for(cx: float, cy: float) -> tuple[float, float, float, float]:
        return (cx - lbl_w / 2.0, cy - lbl_h / 2.0, cx + lbl_w / 2.0, cy + lbl_h / 2.0)

    candidates: list[tuple[float, float]] = [(mx, my)]
    mid_pill = _pill_for(mx, my)
    hit_boxes = [r for r in vertex_rects if _rects_overlap(mid_pill, r, pad=1.0)]
    if hit_boxes:
        top_y = min(r[1] for r in hit_boxes)
        bot_y = max(r[3] for r in hit_boxes)
        top_cy = top_y - lbl_h / 2.0 - 2.0
        bot_cy = bot_y + lbl_h / 2.0 + 2.0
        candidates.extend(
            [
                (mx, top_cy),
                (mx, bot_cy),
                (mx - 120.0, top_cy),
                (mx + 120.0, top_cy),
                (mx - 120.0, bot_cy),
                (mx + 120.0, bot_cy),
            ]
        )

    candidates.extend(
        [
            (mx, my - 21.0),
            (mx, my + 21.0),
            (mx - lbl_w * 0.85, my),
            (mx + lbl_w * 0.85, my),
            (mx - lbl_w * 1.15, my),
            (mx + lbl_w * 1.15, my),
        ]
    )

    for raw_cx, raw_cy in candidates:
        cx, cy = _clamp_pill_center(raw_cx, raw_cy, lbl_w, lbl_h, width, height)
        pill = _pill_for(cx, cy)
        if any(_rects_overlap(pill, vr, pad=0.5) for vr in vertex_rects):
            continue
        if any(_rects_overlap(pill, pr, pad=1.0) for pr in placed_pills):
            continue
        return cx, cy

    return _clamp_pill_center(mx, my, lbl_w, lbl_h, width, height)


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

        card_lines = [ln for ln in val.split("\n") if ln.strip()]
        title_line = card_lines[0] if card_lines else ""
        body_lines = card_lines[1:]
        shape_attr = style.get("shape", "")
        is_rhombus = "rhombus" in style or shape_attr == "rhombus"
        is_block_arrow = "blockArrow" in style or shape_attr == "flexArrow"
        is_cyl = shape_attr == "cylinder3"
        is_hex = shape_attr == "hexagon"
        is_doc = shape_attr == "document"
        is_proc = shape_attr == "process"

        if is_block_arrow:
            sx1, sx2, hy = x + 0.28 * w, x + 0.72 * w, y + 0.54 * h
            pts = f"{sx1:.1f},{y:.1f} {sx2:.1f},{y:.1f} {sx2:.1f},{hy:.1f} {x + w:.1f},{hy:.1f} {x + w / 2:.1f},{y + h:.1f} {x:.1f},{hy:.1f} {sx1:.1f},{hy:.1f}"
            shape_el = f'<polygon points="{pts}" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="2" stroke-linejoin="round" />'
            text_nodes = []
        elif is_rhombus:
            cx, cy = x + w / 2, y + h / 2
            pts = f"{cx:.1f},{y:.1f} {x + w:.1f},{cy:.1f} {cx:.1f},{y + h:.1f} {x:.1f},{cy:.1f}"
            shape_el = f'<polygon points="{pts}" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="2" stroke-linejoin="round" />'
            all_lines = [title_line, *body_lines] if title_line else body_lines
            start_y = cy - (len(all_lines) - 1) * 8.5 + 3.0
            text_nodes = [
                f'<text x="{cx:.1f}" y="{start_y + i * 17:.1f}" text-anchor="middle" class="{"wf-card-title" if i == 0 else "wf-card-line"}" fill="{escape(ink)}">{escape(ln)}</text>'
                for i, ln in enumerate(all_lines)
            ]
        elif is_cyl:
            cap_h = 16.0
            ry, rx = cap_h / 2.0, w / 2.0
            cy_top, cy_bot = y + ry, y + h - ry
            outer = f"M {x:.1f},{cy_top:.1f} A {rx:.1f},{ry:.1f} 0 0,1 {x + w:.1f},{cy_top:.1f} L {x + w:.1f},{cy_bot:.1f} A {rx:.1f},{ry:.1f} 0 0,1 {x:.1f},{cy_bot:.1f} Z"
            lip = f"M {x:.1f},{cy_top:.1f} A {rx:.1f},{ry:.1f} 0 0,0 {x + w:.1f},{cy_top:.1f}"
            shape_el = f'<path d="{outer}" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="2" /><path d="{lip}" fill="none" stroke="{escape(stroke)}" stroke-width="2" />'
            text_nodes = [f'<text x="{x + 14:.0f}" y="{y + 38:.0f}" class="wf-card-title" fill="{escape(ink)}">{escape(title_line)}</text>']
            for idx, bl in enumerate(body_lines):
                text_nodes.append(f'<text x="{x + 14:.0f}" y="{y + 58 + idx * 17:.0f}" class="wf-card-line" fill="{escape(ink)}">{escape(bl)}</text>')
        elif is_hex:
            ind = min(20.0, w * 0.14)
            cy = y + h / 2.0
            pts = f"{x + ind:.1f},{y:.1f} {x + w - ind:.1f},{y:.1f} {x + w:.1f},{cy:.1f} {x + w - ind:.1f},{y + h:.1f} {x + ind:.1f},{y + h:.1f} {x:.1f},{cy:.1f}"
            shape_el = f'<polygon points="{pts}" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="2" stroke-linejoin="round" />'
            px = x + ind + 8.0
            text_nodes = [f'<text x="{px:.0f}" y="{y + 26:.0f}" class="wf-card-title" fill="{escape(ink)}">{escape(title_line)}</text>']
            for idx, bl in enumerate(body_lines):
                text_nodes.append(f'<text x="{px:.0f}" y="{y + 46 + idx * 17:.0f}" class="wf-card-line" fill="{escape(ink)}">{escape(bl)}</text>')
        elif is_doc:
            wh = min(14.0, h * 0.2)
            by = y + h - wh * 0.55
            d = f"M {x:.1f},{y:.1f} L {x + w:.1f},{y:.1f} L {x + w:.1f},{by:.1f} Q {x + w * 0.75:.1f},{by - wh:.1f} {x + w * 0.5:.1f},{by:.1f} Q {x + w * 0.25:.1f},{by + wh:.1f} {x:.1f},{by:.1f} Z"
            shape_el = f'<path d="{d}" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="2" stroke-linejoin="round" />'
            text_nodes = [f'<text x="{x + 12:.0f}" y="{y + 24:.0f}" class="wf-card-title" fill="{escape(ink)}">{escape(title_line)}</text>']
            for idx, bl in enumerate(body_lines):
                text_nodes.append(f'<text x="{x + 12:.0f}" y="{y + 44 + idx * 17:.0f}" class="wf-card-line" fill="{escape(ink)}">{escape(bl)}</text>')
        elif is_proc:
            bar = 10.0
            shape_el = (
                f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="4" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="2" />'
                f'<line x1="{x + bar:.1f}" y1="{y:.1f}" x2="{x + bar:.1f}" y2="{y + h:.1f}" stroke="{escape(stroke)}" stroke-width="1.6" />'
                f'<line x1="{x + w - bar:.1f}" y1="{y:.1f}" x2="{x + w - bar:.1f}" y2="{y + h:.1f}" stroke="{escape(stroke)}" stroke-width="1.6" />'
            )
            text_nodes = [f'<text x="{x + bar + 10:.0f}" y="{y + 24:.0f}" class="wf-card-title" fill="{escape(ink)}">{escape(title_line)}</text>']
            for idx, bl in enumerate(body_lines):
                text_nodes.append(f'<text x="{x + bar + 10:.0f}" y="{y + 44 + idx * 17:.0f}" class="wf-card-line" fill="{escape(ink)}">{escape(bl)}</text>')
        else:
            shape_el = f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="8" fill="{escape(fill)}" stroke="{escape(stroke)}" stroke-width="2" />'
            text_nodes = [f'<text x="{x + 12:.0f}" y="{y + 24:.0f}" class="wf-card-title" fill="{escape(ink)}">{escape(title_line)}</text>']
            for idx, bl in enumerate(body_lines):
                text_nodes.append(f'<text x="{x + 12:.0f}" y="{y + 44 + idx * 17:.0f}" class="wf-card-line" fill="{escape(ink)}">{escape(bl)}</text>')

        hitbox = "" if (is_proc or shape_el.startswith("<rect")) else f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" fill="none" stroke="none" />'
        svg_parts.append(f'  <g data-vertex="{escape(cid)}">{hitbox}{shape_el}' + "".join(text_nodes) + "</g>")

    vertex_rects: list[tuple[float, float, float, float]] = [
        (vx, vy, vx + vw, vy + vh) for _, _, _, vx, vy, vw, vh in vertices
    ]
    placed_pills: list[tuple[float, float, float, float]] = []

    for cid, val, style, pts in edges:
        if len(pts) < 2:
            continue
        col = style.get("strokeColor", "#334155")
        dash = ' stroke-dasharray="8 4"' if style.get("dashed") == "1" else ""
        pts_str = " ".join(f"{px:.0f},{py:.0f}" for px, py in pts)
        # Position label near longest segment midpoint with collision-free white pill behind it
        best_mid = ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
        best_len = -1.0
        for p1, p2 in zip(pts, pts[1:]):
            seg = abs(p2[0] - p1[0]) + abs(p2[1] - p1[1])
            if seg > best_len:
                best_len = seg
                best_mid = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        mx, my = best_mid
        lbl_w = max(56.0, len(val) * 6.8 + 12.0)
        lbl_h = 18.0
        pill_fragment = ""
        if val:
            cx, cy = _choose_edge_pill(
                mx, my, lbl_w, lbl_h, width, height, vertex_rects, placed_pills
            )
            placed_pills.append(
                (cx - lbl_w / 2.0, cy - lbl_h / 2.0, cx + lbl_w / 2.0, cy + lbl_h / 2.0)
            )
            leader = (
                f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{mx:.1f}" y2="{my:.1f}" '
                f'stroke="{escape(col)}" stroke-width="1" stroke-dasharray="2 2" opacity="0.65" />'
                if abs(cx - mx) > 2.0 or abs(cy - my) > 2.0
                else ""
            )
            pill_fragment = (
                leader
                + f'<rect x="{cx - lbl_w / 2:.1f}" y="{cy - lbl_h / 2:.1f}" width="{lbl_w:.1f}" height="{lbl_h:.0f}" rx="4" fill="#ffffff" stroke="#d8dfeb" stroke-width="1" />'
                + f'<text x="{cx:.1f}" y="{cy + 3:.1f}" class="wf-edge-lbl" fill="#172033">{escape(val)}</text>'
            )
        svg_parts.append(
            f'  <g data-edge="{escape(cid)}">'
            f'<polyline points="{pts_str}" fill="none" stroke="{escape(col)}" stroke-width="2.5"{dash} marker-end="url(#arrow-{_color_id(col)})" />'
            + pill_fragment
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
