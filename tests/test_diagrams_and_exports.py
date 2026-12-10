"""Tests verifying sanitized Draw.io XML geometry, embedded Manrope full SVGs, and responsive panel exports (AC-02, AC-03)."""
from __future__ import annotations

import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from weflow_site.font_width import FontMetricMeasurer
from weflow_site.sanitization import scan_tier_a, scan_tier_b
from weflow_site.typography_assets import manrope_data_uri, verify_typography_assets
from weflow_site.visual_panels import CHAPTER_PANEL_SPECS

REPO_ROOT = Path(__file__).resolve().parents[1]
DIAGRAMS_DIR = REPO_ROOT / "docs" / "diagrams"
DRAWIO_SVG_DIR = REPO_ROOT / "weflow_site" / "figures" / "drawio"
PANELS_DIR = REPO_ROOT / "weflow_site" / "figures" / "panels"

EXPECTED_DIAGRAMS = (
    "01-spartina-org-architecture",
    "02-grass-forge-powercontext-dataflow",
    "03-weflow-harness-decoupling-patterns",
    "04-multimodal-sticker-memory-transport",
    "05-agent-first-mcp-readonly-and-scheduler",
    "06-spartina-ecosystem-and-growth-engine-v630",
)


def _boxes_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    return ax1 < bx2 and ax2 > bx1 and ay1 < by2 and ay2 > by1


def test_drawio_files_ascii_waypoints_and_zero_overlap() -> None:
    """Verify all 6 .drawio files are LF printable ASCII, >= 12 vertices (>= 16 on 05), explicit orthogonal waypoints, and 0 overlaps."""
    drawio_files = sorted(DIAGRAMS_DIR.glob("*.drawio"))
    assert [p.stem for p in drawio_files] == list(EXPECTED_DIAGRAMS)

    for path in drawio_files:
        raw_bytes = path.read_bytes()
        assert b"\r\n" not in raw_bytes, f"{path.name}: expected LF line endings"
        raw_text = raw_bytes.decode("utf-8")
        assert scan_tier_a(raw_text, label=path.name) == []

        root = ET.fromstring(raw_text)
        cells = root.findall(".//mxCell")
        vertices: list[tuple[str, tuple[float, float, float, float]]] = []
        edges: list[ET.Element] = []

        for cell in cells:
            if cell.get("vertex") == "1":
                geom = cell.find("mxGeometry")
                assert geom is not None, f"{path.name}: vertex {cell.get('id')} missing mxGeometry"
                x = float(geom.get("x", "0"))
                y = float(geom.get("y", "0"))
                w = float(geom.get("width", "0"))
                h = float(geom.get("height", "0"))
                assert w > 0 and h > 0
                vertices.append((str(cell.get("id")), (x, y, x + w, y + h)))
            elif cell.get("edge") == "1":
                edges.append(cell)

        min_vertices = 16 if path.name.startswith("05-") else 12
        assert len(vertices) >= min_vertices, f"{path.name}: {len(vertices)} < {min_vertices}"
        assert len(edges) > 0, f"{path.name}: expected at least one edge"

        for i in range(len(vertices)):
            id_a, box_a = vertices[i]
            for j in range(i + 1, len(vertices)):
                id_b, box_b = vertices[j]
                assert not _boxes_overlap(box_a, box_b), f"{path.name}: vertices {id_a} and {id_b} overlap: {box_a} vs {box_b}"

        for edge in edges:
            geom = edge.find("mxGeometry")
            assert geom is not None
            arr = geom.find("Array[@as='points']")
            assert arr is not None, f"{path.name}: edge {edge.get('id')} missing explicit Array[as='points']"
            pts = arr.findall("mxPoint")
            assert len(pts) >= 2, f"{path.name}: edge {edge.get('id')} needs >= 2 orthogonal waypoints"


def test_full_drawio_svgs_embed_pinned_manrope_and_ofl() -> None:
    """Verify full Draw.io SVG exports embed pinned Manrope-Variable.ttf + Manrope-OFL.txt and zero external refs."""
    verify_typography_assets()
    font_uri, ofl_text = manrope_data_uri()
    assert len(font_uri) > 1000

    for stem in EXPECTED_DIAGRAMS:
        svg_path = DRAWIO_SVG_DIR / f"{stem}.svg"
        assert svg_path.exists(), f"Missing exported SVG {svg_path}"
        raw = svg_path.read_text(encoding="utf-8")
        assert scan_tier_b(raw, label=svg_path.name, forbid_cjk_home=True) == []
        svg_root = ET.fromstring(raw)
        assert font_uri in raw, f"{svg_path.name}: missing pinned Manrope-Variable.ttf base64 embed"
        meta_el = svg_root.find("{http://www.w3.org/2000/svg}metadata")
        assert meta_el is not None and meta_el.text is not None
        assert meta_el.text.strip() == ofl_text.strip(), f"{svg_path.name}: <metadata> must match verbatim Manrope-OFL.txt"
        assert "@import" not in raw
        assert not re.search(r"url\(\s*['\"]?https?://", raw, re.IGNORECASE)
        vb_parts = [float(x) for x in svg_root.get("viewBox", "0 0 0 0").split()]
        assert len(vb_parts) == 4
        vb_w, vb_h = vb_parts[2], vb_parts[3]
        for tnode in svg_root.findall(".//{http://www.w3.org/2000/svg}text"):
            y_val = float(tnode.get("y", "0"))
            assert 0 <= y_val <= vb_h, f"{svg_path.name}: text node y={y_val} outside viewBox height {vb_h}"

        svg_ns = "{http://www.w3.org/2000/svg}"
        v_boxes: list[tuple[str, tuple[float, float, float, float]]] = []
        p_boxes: list[tuple[str, tuple[float, float, float, float]]] = []
        for g_node in svg_root.findall(f".//{svg_ns}g"):
            rect_el = g_node.find(f"{svg_ns}rect")
            if rect_el is None:
                continue
            rx = float(rect_el.get("x", "0"))
            ry = float(rect_el.get("y", "0"))
            rw = float(rect_el.get("width", "0"))
            rh = float(rect_el.get("height", "0"))
            box = (rx, ry, rx + rw, ry + rh)
            if g_node.get("data-vertex"):
                v_boxes.append((str(g_node.get("data-vertex")), box))
            elif g_node.get("data-edge"):
                eid = str(g_node.get("data-edge"))
                assert 0 <= box[0] and box[2] <= vb_w and 0 <= box[1] and box[3] <= vb_h, (
                    f"{svg_path.name}: edge pill {eid} {box} outside viewBox (0, 0, {vb_w}, {vb_h})"
                )
                p_boxes.append((eid, box))

        for eid, pbox in p_boxes:
            for vid, vbox in v_boxes:
                assert not _boxes_overlap(pbox, vbox), (
                    f"{svg_path.name}: edge pill {eid} {pbox} overlaps vertex {vid} {vbox}"
                )
        for i in range(len(p_boxes)):
            eid_a, pbox_a = p_boxes[i]
            for j in range(i + 1, len(p_boxes)):
                eid_b, pbox_b = p_boxes[j]
                assert not _boxes_overlap(pbox_a, pbox_b), (
                    f"{svg_path.name}: edge pills {eid_a} {pbox_a} and {eid_b} {pbox_b} overlap"
                )


def test_panel_svgs_match_exports_manifest_and_typography() -> None:
    """Verify responsive panel SVGs, hmtx glyph advance limits (<= 228px / <= 22 chars), portable CSS, and SHA-256 manifests."""
    from hashlib import sha256

    measurer = FontMetricMeasurer()
    assert sorted(CHAPTER_PANEL_SPECS.keys()) == [f"ch0{i}" for i in range(1, 7)]

    for slug, spec in CHAPTER_PANEL_SPECS.items():
        manifest_path = PANELS_DIR / f"{slug}-exports.json"
        assert manifest_path.exists()
        entries = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert len(entries) == len(spec["panels"])

        for panel in spec["panels"]:
            for pill in panel.get("pills", []):
                assert len(pill["label"]) <= 22
                assert measurer.measure_px(pill["label"], 17.0) <= 228.0
            for node in panel.get("nodes", []):
                assert len(node["label"]) <= 22
                assert measurer.measure_px(node["label"], 19.0) <= 228.0
                for line in node.get("sub", []):
                    assert len(line) <= 22
                    assert measurer.measure_px(line, 17.0) <= 228.0
            for edge in panel.get("edges", []):
                assert len(edge["label"]) <= 22
                assert measurer.measure_px(edge["label"], 16.0) <= 210.0

        for entry in entries:
            svg_path = PANELS_DIR / entry["file"]
            assert svg_path.exists()
            raw_bytes = svg_path.read_bytes()
            assert sha256(raw_bytes).hexdigest() == entry["svg_sha256"]
            raw = raw_bytes.decode("utf-8")
            assert scan_tier_b(raw, label=entry["file"], forbid_cjk_home=True) == []
            root = ET.fromstring(raw)
            vb = root.get("viewBox", "")
            assert vb.startswith("0 0 360 "), f"{entry['file']}: unexpected viewBox {vb!r}"
            assert "var(" not in raw and "@import" not in raw
            assert "font-size:17px" in raw and "font-size:19px" in raw and "font-size:16px" in raw

    # Verify committed .drawio and full SVGs match current generators cleanly
    from weflow_site.generate_diagrams import build_diagram_specs, render_drawio_xml, validate_spec
    from weflow_site.render_drawio_svg import render_drawio_file_to_svg

    font_uri, ofl_text = manrope_data_uri()
    for diag_spec in build_diagram_specs():
        validate_spec(diag_spec)
        expected_xml = render_drawio_xml(diag_spec)
        drawio_path = DIAGRAMS_DIR / diag_spec.filename
        assert drawio_path.read_text(encoding="utf-8") == expected_xml
        expected_svg = render_drawio_file_to_svg(drawio_path, font_uri, ofl_text)
        assert (DRAWIO_SVG_DIR / f"{drawio_path.stem}.svg").read_text(encoding="utf-8") == expected_svg
