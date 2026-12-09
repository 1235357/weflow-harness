"""Version-bound static SVG exports of responsive small-multiple panels."""
from __future__ import annotations

from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import textwrap
from xml.etree import ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from weflow_site.sanitization import scan_tier_b
from weflow_site.visual_panels import CHAPTER_PANEL_SPECS, render_panel_flow_html

PANELS_OUT_DIR = Path(__file__).resolve().parent / "figures" / "panels"

PORTABLE_PANEL_CSS = (
    "svg{background:#ffffff;font-family:Arial,sans-serif;}"
    ".vf-title{font-family:Arial,sans-serif;font-size:19px;font-weight:700;fill:#172033;text-anchor:middle;}"
    ".vf-node-title{font-family:Arial,sans-serif;font-size:19px;font-weight:700;fill:#172033;text-anchor:middle;}"
    ".vf-label{font-family:Arial,sans-serif;font-size:17px;font-weight:500;fill:#172033;text-anchor:middle;}"
    ".vf-edge{fill:none;stroke-width:2.5;}"
    ".vf-pill-bg{fill:#ffffff;stroke:#d8dfeb;stroke-width:1;}"
    ".vf-edge-lbl{font-family:Arial,sans-serif;font-size:16px;font-weight:600;fill:#172033;text-anchor:middle;}"
    ".vf-port{fill:#eef2f8;stroke:#234ccf;stroke-width:2;}"
    ".vf-node{stroke-width:2;}"
    ".vf-badge{fill:#eef2f8;stroke:#234ccf;stroke-width:1.8;}"
    ".vf-badge-text{font-family:Arial,sans-serif;font-size:16px;font-weight:700;fill:#234ccf;text-anchor:middle;}"
)


class _LegendExtractor(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.depth = 0
        self.parts: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.depth:
            self.depth += 1
        elif "visual-legend" in (dict(attrs).get("class") or "").split():
            self.depth = 1

    def handle_endtag(self, tag: str) -> None:
        if self.depth:
            self.depth -= 1
            if not self.depth:
                self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.parts.append(data)


def write_panel_exports(html: str, slug: str, spec: dict, output_dir: Path) -> list[dict]:
    """Extract each inline panel SVG into a self-contained portable SVG + JSON manifest."""
    if "var(" in PORTABLE_PANEL_CSS or "@import" in PORTABLE_PANEL_CSS or "@font-face" in PORTABLE_PANEL_CSS:
        raise ValueError("Export CSS must use explicit portable values")
    output_dir.mkdir(parents=True, exist_ok=True)
    source_digest = sha256(json.dumps(spec, sort_keys=True).encode("utf-8")).hexdigest()
    style_digest = sha256(PORTABLE_PANEL_CSS.encode("utf-8")).hexdigest()
    panels = re.findall(r"<svg\b.*?</svg>", html, re.S)
    context = " ".join("".join(_LegendExtractor(html).parts).split())
    entries: list[dict] = []

    for index, panel in enumerate(panels, 1):
        layout_digest = sha256(panel.encode("utf-8")).hexdigest()
        vb = re.search(r'viewBox="0 0 (\d+) (\d+)"', panel)
        if not vb:
            raise ValueError(f"Panel {slug} #{index} missing viewBox")
        width, height = map(int, vb.groups())
        original_height = height
        root = ET.fromstring(panel)
        root.set("xmlns", "http://www.w3.org/2000/svg")

        if context:
            lines = textwrap.wrap(context, max(20, (width - 28) // 8), break_long_words=False, break_on_hyphens=False)
            height += 30 + 22 * len(lines)
            root.set("viewBox", f"0 0 {width} {height}")
            desc = ET.SubElement(root, "desc", {"id": f"{slug}-export-context-{index}"})
            desc.text = context
            root.set("aria-describedby", desc.get("id") or "")
            footer = ET.SubElement(root, "g", {"data-export-context": "true"})
            ET.SubElement(
                footer,
                "rect",
                {"x": "0", "y": str(original_height), "width": str(width), "height": str(height - original_height), "fill": "#f7f8fa"},
            )
            caption = ET.SubElement(
                footer,
                "text",
                {"x": "14", "y": str(original_height + 24), "style": "font-family:Arial,sans-serif;font-size:16px;font-weight:400;fill:#172033;text-anchor:start"},
            )
            for li, line in enumerate(lines):
                ET.SubElement(caption, "tspan", {"x": "14", "dy": str(0 if li == 0 else 22)}).text = line

        root.set("width", str(width))
        root.set("height", str(height))
        inline_style = (root.get("style") or "").strip().rstrip(";")
        root.set("style", (inline_style + ";" if inline_style else "") + f"width:{width}px;height:{height}px;max-width:none")
        exported_style = ET.Element("style")
        exported_style.text = PORTABLE_PANEL_CSS
        root.insert(0, exported_style)

        svg_str = ET.tostring(root, encoding="unicode")
        # Round-trip XML check
        ET.fromstring(svg_str)
        issues = scan_tier_b(svg_str, label=f"{slug}-panel-{index}")
        if issues:
            raise ValueError("; ".join(issues))

        svg_bytes = (svg_str + "\n").encode("utf-8")
        svg_sha = sha256(svg_bytes).hexdigest()
        filename = f"{slug}-panel-{index}-{layout_digest[:10]}-{svg_sha[:10]}.svg"
        (output_dir / filename).write_bytes(svg_bytes)
        entries.append(
            {
                "file": filename,
                "slug": slug,
                "panel_index": index,
                "source_digest": source_digest,
                "layout_digest": layout_digest,
                "svg_sha256": svg_sha,
                "width": width,
                "height": height,
                "panel_height": original_height,
                "export_context": context,
                "style_digest": style_digest,
            }
        )

    manifest_path = output_dir / f"{slug}-exports.json"
    manifest_text = json.dumps(entries, indent=2) + "\n"
    with manifest_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(manifest_text)
    return entries


def build_all_panel_exports() -> dict[str, list[dict]]:
    if PANELS_OUT_DIR.exists():
        for stale in PANELS_OUT_DIR.iterdir():
            if stale.is_file():
                stale.unlink()
    PANELS_OUT_DIR.mkdir(parents=True, exist_ok=True)
    results: dict[str, list[dict]] = {}
    for slug in sorted(CHAPTER_PANEL_SPECS):
        html, spec = render_panel_flow_html(slug)
        results[slug] = write_panel_exports(html, slug, spec, PANELS_OUT_DIR)
    return results


if __name__ == "__main__":
    res = build_all_panel_exports()
    for slug, entries in res.items():
        print(f"{slug}: exported {len(entries)} panels -> {PANELS_OUT_DIR.relative_to(REPO_ROOT)}")
