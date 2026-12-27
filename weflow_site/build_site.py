"""Build the static WeFlow-Harness documentation site, responsive figures, and interactive Lab bundle.

Usage:
    python weflow_site/build_site.py --out dist --public
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SITE_SRC = Path(__file__).resolve().parent
ARTICLES_DIR = SITE_SRC / "articles"
FIGURES_SRC = SITE_SRC / "figures"
LAB_SRC = SITE_SRC / "lab"
ASSETS_SRC = SITE_SRC / "assets"
DIAGRAMS_SRC = REPO_ROOT / "docs" / "diagrams"

from weflow_site.home_renderer import render_home_html
from weflow_site.pickup import render_pickup
from weflow_site.readable_architecture import render_accessible_panel_list
from weflow_site.reading_guide import PROJECT_NOTICE, render_guide_html
from weflow_site.sanitization import scan_tier_b
from weflow_site.visual_panels import render_panel_flow_html

SITE_LICENSE_TEXT = f"""WeFlow-Harness Documentation Showcase & Interactive Lab Notices
====================================================================

1. Code, documentation prose, diagrams, and static site tooling:
   Apache License 2.0 (see repository LICENSE).
   {PROJECT_NOTICE}
   Original WeFlow-Harness & Spartina Forge architectural credit: Yingda Yu & Spartina contributors.

2. Typography (assets/typography/):
   - Newsreader (newsreader-normal.woff2, newsreader-italic.woff2):
     SIL Open Font License 1.1 (see assets/typography/Newsreader-OFL.txt).
   - Atkinson Hyperlegible Next & Mono (AtkinsonHyperlegibleNext-Variable.woff2,
     AtkinsonHyperlegibleMono-Variable.woff2):
     SIL Open Font License 1.1 (see assets/typography/AtkinsonHyperlegibleNext-OFL.txt
     and assets/typography/AtkinsonHyperlegibleMono-OFL.txt).
   - Manrope (Manrope-Variable.ttf):
     SIL Open Font License 1.1 (see assets/typography/Manrope-OFL.txt).

3. Interactive Archify architecture viewers (figures/*.archify.html):
   MIT License (see figures/ARCHIFY-LICENSE.txt and figures/ARCHIFY-THIRD-PARTY-NOTICES.txt).
"""


def _slugify(text: str, seen: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"
    cand = base
    n = 2
    while cand in seen:
        cand = f"{base}-{n}"
        n += 1
    seen.add(cand)
    return cand


def _parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, raw
    meta: dict[str, str] = {}
    end_idx = 0
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
        if ":" in lines[idx]:
            k, v = lines[idx].split(":", 1)
            meta[k.strip()] = v.strip()
    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    return meta, body


def _render_inline(text: str) -> str:
    placeholders: list[str] = []

    def _stash(html_fragment: str) -> str:
        token = f"\x00PH{len(placeholders)}\x00"
        placeholders.append(html_fragment)
        return token

    # Stash inline code spans first so asterisks/brackets inside code stay literal
    def _code_repl(match: re.Match[str]) -> str:
        return _stash(f"<code>{escape(match.group(1))}</code>")

    step = re.sub(r"`([^`]+)`", _code_repl, text)

    # Stash Markdown links
    def _link_repl(match: re.Match[str]) -> str:
        label = escape(match.group(1))
        url = escape(match.group(2), quote=True)
        return _stash(f'<a href="{url}">{label}</a>')

    step = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_repl, step)
    step = escape(step)
    step = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", step)
    step = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", step)

    for idx, frag in enumerate(placeholders):
        step = step.replace(f"\x00PH{idx}\x00", frag)
    return step


def _render_figure_block(meta: dict[str, str], panel_slug: str, panel_counts: dict[str, int]) -> str:
    diagram = meta["diagram"]
    ch_num = meta["chapter"]
    title = meta["title"]
    panel_html, spec = render_panel_flow_html(panel_slug)
    panel_total = len(spec["panels"])
    panel_counts[panel_slug] = panel_total

    panel_entries = json.loads((FIGURES_SRC / "panels" / f"{panel_slug}-exports.json").read_text(encoding="utf-8"))
    panel_links = "".join(
        f'<a class="nav-link" href="figures/panels/{escape(entry["file"])}">Panel {int(entry["panel_index"])} SVG</a>'
        for entry in panel_entries
    )
    archify_link = (
        f'<a class="nav-link" href="{escape(meta["archify"])}">Interactive Archify viewer</a>'
        if meta.get("archify")
        else ""
    )

    return f"""
<figure class="architecture-figure" id="figure-{escape(panel_slug)}">
  <img class="figure-wide-svg" src="figures/drawio/{escape(diagram)}.svg" alt="Figure {escape(ch_num)}: {escape(title)}">
  {panel_html}
  <figcaption>
    <strong>Figure {escape(ch_num)}:</strong> {escape(title)}. Responsive panel stacks replace the wide swimlane diagram automatically below 760px.
    <div class="figure-actions">
      <a class="nav-link" href="figures/drawio/{escape(diagram)}.svg">Full Draw.io SVG</a>
      <a class="nav-link" href="figures/drawio/{escape(diagram)}.drawio">Source .drawio</a>
      {panel_links}
      {archify_link}
    </div>
  </figcaption>
  <details class="accessible-diagram">
    <summary>Structured text view of diagram nodes and edges</summary>
    {render_accessible_panel_list(panel_slug)}
  </details>
</figure>
"""


def _compile_markdown(body: str, meta: dict[str, str]) -> tuple[str, list[tuple[str, str]], dict[str, int]]:
    lines = body.splitlines()
    out: list[str] = []
    toc: list[tuple[str, str]] = []
    used_ids: set[str] = {f"figure-{meta.get('panel_slug', '')}"}
    panel_counts: dict[str, int] = {}

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Raw <details ...>...</details> block passthrough
        if stripped.startswith("<details"):
            buf = [line]
            while i + 1 < len(lines) and "</details>" not in lines[i]:
                i += 1
                buf.append(lines[i])
            out.append("\n".join(buf))
            i += 1
            continue

        # Figure placeholder
        fig_match = re.fullmatch(r"\{\{FIGURE:([a-zA-Z0-9_-]+)\}\}", stripped)
        if fig_match:
            out.append(_render_figure_block(meta, fig_match.group(1), panel_counts))
            i += 1
            continue

        # Editorial Engineering Notes bridge callout
        if stripped == "{{NOTES_BRIDGE}}":
            out.append(_render_notes_bridge(meta))
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            cls = f' class="language-{escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{escape(chr(10).join(code_lines))}</code></pre>")
            i += 1
            continue

        # Headings
        if stripped.startswith("#"):
            hashes = len(stripped) - len(stripped.lstrip("#"))
            text = stripped[hashes:].strip()
            if hashes == 1:
                out.append(f"<h1>{_render_inline(text)}</h1>")
            elif hashes == 2:
                # Preserve published fragments when an editor changes a heading.
                label, _, anchor = text.rpartition(" {#")
                if label and re.fullmatch(r"[a-z0-9-]+}", anchor):
                    text = label
                    hid = _slugify(anchor[:-1], used_ids)
                else:
                    hid = _slugify(text, used_ids)
                toc.append((hid, text))
                out.append(f'<h2 id="{escape(hid)}">{_render_inline(text)}</h2>')
            else:
                hid = _slugify(text, used_ids)
                out.append(f'<h3 id="{escape(hid)}">{_render_inline(text)}</h3>')
            i += 1
            continue

        # Markdown table
        if stripped.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|") and "---" in lines[i + 1]:
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows_html: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if len(cells) != len(headers):
                    raise ValueError(f"Uneven table in {meta.get('slug')} near line {i + 1}")
                fields = (
                    f'<td role="cell"><span class="field-caption" aria-hidden="true">{_render_inline(h)}</span>{_render_inline(c)}</td>'
                    for h, c in zip(headers, cells)
                )
                rows_html.append('<tr role="row">' + "".join(fields) + "</tr>")
                i += 1
            th_html = "".join(f'<th role="columnheader" scope="col">{_render_inline(h)}</th>' for h in headers)
            out.append(
                f'<div class="table-wrap"><table role="table"><thead role="rowgroup"><tr role="row">{th_html}</tr></thead>'
                f'<tbody role="rowgroup">{"".join(rows_html)}</tbody></table></div>'
            )
            continue

        # Unordered list
        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                item_txt = re.sub(r"^\s*[-*]\s+", "", lines[i]).strip()
                items.append(f"<li>{_render_inline(item_txt)}</li>")
                i += 1
            out.append(f"<ul>{''.join(items)}</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items_ol: list[str] = []
            while i < len(lines) and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_txt = re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip()
                items_ol.append(f"<li>{_render_inline(item_txt)}</li>")
                i += 1
            out.append(f"<ol>{''.join(items_ol)}</ol>")
            continue

        # Paragraph
        para_lines = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith("```")
                or nxt.startswith("<details")
                or nxt.startswith("{{FIGURE:")
                or nxt == "{{NOTES_BRIDGE}}"
                or nxt.startswith("|")
                or re.match(r"^[-*]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        out.append(f"<p>{_render_inline(' '.join(para_lines))}</p>")

    return "\n".join(out), toc, panel_counts


def _plain_toc_label(text: str) -> str:
    """Strip inline Markdown formatting so TOC links display clean readable labels."""
    clean = re.sub(r"`([^`]+)`", r"\1", text)
    clean = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean)
    return clean


DEFAULT_REPO_URL = "https://github.com/1235357/weflow-harness"
PORTFOLIO_HOME_URL = "https://1235357.github.io/"
CASE_STUDY_URL = "https://1235357.github.io/projects/weflow-harness.html"
NOTES_BASE_URL = "https://1235357.github.io/agent-delivery-handbook/notes"
ENGINEERING_NOTES_URL = f"{NOTES_BASE_URL}/blog-weflow-harness.html"
UNIVERSE_URL = "https://1235357.github.io/#universe"

CHAPTER_NOTES_BRIDGE: dict[str, dict[str, str]] = {
    "01": {
        "note_file": "blog-weflow-harness.html",
        "note_title": "Engineering Notes: Decoupled Harness Topology",
        "summary": (
            "Continue into the narrative architecture overview covering the three-tier boundary, "
            "PEP 562 lazy startup footprint, and hot-standby gateway failover."
        ),
    },
    "02": {
        "note_file": "blog-weflow-02-rbac-ledger.html",
        "note_title": "Engineering Notes: RBAC Hybrid RAG & Context Ledger",
        "summary": (
            "Read the companion engineering narrative on role-based retrieval, "
            "two-way scope isolation, and zero-token abstention floors."
        ),
    },
    "03": {
        "note_file": "blog-weflow-02-rbac-ledger.html",
        "note_title": "Engineering Notes: RBAC Hybrid RAG & Context Ledger",
        "summary": (
            "Read the companion engineering narrative on exact-token privacy firewalls, "
            "append-only SQLite WAL ledgers, and prefix-stable history compaction."
        ),
    },
    "04": {
        "note_file": "blog-weflow-03-mcp-pruner-ast.html",
        "note_title": "Engineering Notes: MCP Governance, Pruner & AST Gates",
        "summary": (
            "Continue into the full design narrative on fail-closed readOnlyHint registries, "
            "pre-early-return tool pruning, and CRM telemetry scrubbing."
        ),
    },
    "05": {
        "note_file": "blog-weflow-04-production-ops.html",
        "note_title": "Engineering Notes: Production Ops, Quotas & Kill-Switch",
        "summary": (
            "Continue into the production-ops chapter on five-stage platform readiness, "
            "BEGIN IMMEDIATE daily quotas, ambiguous timeouts, and honest N/A reporting."
        ),
    },
    "06": {
        "note_file": "blog-weflow-05-evidence-and-completion.html",
        "note_title": "Engineering Notes: Zero-Token Gates & Frozen Evidence",
        "summary": (
            "Continue into the verification chapter covering frozen SHA-256 manifests, "
            "cold-read isolation, cross-OS determinism, and zero-token CI gates."
        ),
    },
}


def _render_notes_bridge(meta: dict[str, str]) -> str:
    ch_num = meta["chapter"]
    bridge = CHAPTER_NOTES_BRIDGE[ch_num]
    note_url = f"{NOTES_BASE_URL}/{bridge['note_file']}"
    return (
        '<aside class="notes-bridge" aria-label="Continue in Engineering Notes">\n'
        '  <h3 class="notes-bridge-title">Continue in Engineering Notes</h3>\n'
        f'  <p>{escape(bridge["summary"])}</p>\n'
        '  <div class="notes-bridge-links">\n'
        f'    <a class="notes-bridge-primary" href="{escape(note_url, quote=True)}">{escape(bridge["note_title"])} &nearr;</a>\n'
        f'    <a class="notes-bridge-link" href="{CASE_STUDY_URL}">&larr; Case Study</a>\n'
        '  </div>\n'
        '</aside>'
    )


def _render_article_page(
    meta: dict[str, str],
    raw_body: str,
    prev_ch: dict[str, str] | None,
    next_ch: dict[str, str] | None,
    version: str,
    *,
    repo_url: str = DEFAULT_REPO_URL,
) -> str:
    content_html, toc, _ = _compile_markdown(raw_body, meta)
    toc_links = "\n".join(
        f'<li><a href="#{escape(hid)}">{escape(_plain_toc_label(txt))}</a></li>'
        for hid, txt in toc
    )

    prev_link = (
        f'<a class="nav-link" href="{escape(prev_ch["slug"])}.html">&larr; Appendix {escape(prev_ch["chapter"])}</a>'
        if prev_ch
        else '<a class="nav-link" href="guide/index.html">&larr; Appendix index</a>'
    )
    next_link = (
        f'<a class="primary-link" href="{escape(next_ch["slug"])}.html">Appendix {escape(next_ch["chapter"])} &rarr;</a>'
        if next_ch
        else '<a class="primary-link" href="guide/index.html">All six chapters &rarr;</a>'
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="theme-color" content="#fbfaf8">
  <title>Appendix {escape(meta["chapter"])}: {escape(meta["title"])} — WeFlow-Harness v{escape(version)}</title>
  <script>(function(){{try{{var p=new URLSearchParams(location.search);if(p.get("embed")==="1"||p.get("present")==="1"){{document.documentElement.classList.add("embedded-lab");}}if(localStorage.getItem("sunlit-paper-variant")==="forest"){{document.documentElement.setAttribute("data-paper","forest");}}}}catch(e){{}}}})();</script>
  <link rel="stylesheet" href="style.css">
</head>
<body class="reading-page">
  <header class="site-header">
    <div class="site-header-inner">
      <div class="site-signature">
        <a href="{PORTFOLIO_HOME_URL}" target="_top">Zhentong (Tony) Ye</a>
        <span class="sig-sep" aria-hidden="true">/</span>
        <a class="sig-lab" href="index.html">WeFlow overview</a>
      </div>
      <nav class="site-nav" aria-label="Portfolio ecosystem navigation">
        <a href="{CASE_STUDY_URL}">&larr; Case Study</a>
        <a href="lab/index.html">Open lab</a>
        <a href="{ENGINEERING_NOTES_URL}">Engineering Notes &nearr;</a>
        <a href="{UNIVERSE_URL}">3D Universe &nearr;</a>
        <a href="{escape(repo_url, quote=True)}">GitHub &nearr;</a>
        <button type="button" class="paper-variant-btn" id="paper-variant-btn" aria-label="Switch paper ink between Sunlit Klein and Forest Ink" aria-pressed="false" title="Paper ink: Sunlit · Klein / Forest"><span class="paper-swatch-dot" aria-hidden="true"></span><span class="paper-swatch-label">Forest</span></button>
      </nav>
    </div>
  </header>

  <main class="site-main reading-main">
    <details class="mobile-outline">
      <summary>Appendix {escape(meta["chapter"])} outline</summary>
      <ul>
        {toc_links}
      </ul>
    </details>

    <div class="reading-layout">
      <aside class="article-toc" aria-label="On this page">
        <h2>Appendix {escape(meta["chapter"])} Contents</h2>
        <ul>
          {toc_links}
        </ul>
      </aside>

      <article class="article-body">
        <a class="chapter-index" href="guide/index.html">WeFlow / Appendix {escape(meta["chapter"])} of 06</a>
        {content_html}
        <nav class="chapter-pager" aria-label="Read another appendix">
          {prev_link}
          {next_link}
        </nav>
      </article>
    </div>
  </main>

  <footer class="site-footer">
    <div class="site-footer-inner">
      <div class="footer-return-row">
        <span class="footer-brand">Zhentong (Tony) Ye &middot; WeFlow</span>
        <div class="footer-links">
          <a class="nav-link" href="{CASE_STUDY_URL}">&larr; Portfolio Case Study</a>
          <a class="nav-link" href="{ENGINEERING_NOTES_URL}">WeFlow notes</a>
          <a class="nav-link" href="{UNIVERSE_URL}">3D Universe &nearr;</a>
          <a class="nav-link" href="{PORTFOLIO_HOME_URL}" target="_top">Portfolio Home</a>
        </div>
      </div>
      <div class="footer-meta">
        <span>WeFlow-Harness v{escape(version)} &middot; Apache-2.0 &middot; {escape(PROJECT_NOTICE)}</span>
        <span><a href="SITE-LICENSE.txt">Licenses &amp; Notices</a> &middot; <a href="guide/index.html">All Appendices</a></span>
      </div>
    </div>
  </footer>
  <script>
    (function () {{
      var KEY = "sunlit-paper-variant";
      var btn = document.getElementById("paper-variant-btn");
      function applyPaper(v) {{
        var isForest = v === "forest";
        if (isForest) document.documentElement.setAttribute("data-paper", "forest");
        else document.documentElement.removeAttribute("data-paper");
        if (btn) {{
          btn.setAttribute("aria-pressed", isForest ? "true" : "false");
          var lbl = btn.querySelector(".paper-swatch-label");
          if (lbl) lbl.textContent = isForest ? "Klein" : "Forest";
        }}
      }}
      try {{ applyPaper(localStorage.getItem(KEY) === "forest" ? "forest" : "klein"); }} catch (_) {{ applyPaper("klein"); }}
      if (btn) {{
        btn.addEventListener("click", function () {{
          var next = document.documentElement.getAttribute("data-paper") === "forest" ? "klein" : "forest";
          try {{ localStorage.setItem(KEY, next); }} catch (_) {{}}
          applyPaper(next);
        }});
      }}
      window.addEventListener("storage", function (ev) {{
        if (ev.key === KEY) applyPaper(ev.newValue === "forest" ? "forest" : "klein");
      }});
    }})();
  </script>
</body>
</html>
"""


class _LinkAndIdAudit(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.refs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if attr_map.get("id"):
            self.ids.append(attr_map["id"])
        for key in ("href", "src"):
            val = attr_map.get(key)
            if val:
                self.refs.append(val)


def validate_built_site(out_dir: Path, *, public_mode: bool) -> list[str]:
    """Verify unique DOM IDs, zero broken local links/anchors, and Tier-B/CJK sanitization."""
    errors: list[str] = []
    if (out_dir / "lab" / "tests").exists() and public_mode:
        errors.append("public build must not include lab/tests")

    html_files = sorted(out_dir.rglob("*.html"))
    ids_by_file: dict[Path, set[str]] = {}
    refs_by_file: dict[Path, list[str]] = {}

    for path in html_files:
        raw = path.read_text(encoding="utf-8")
        if '<meta name="color-scheme" content="light">' not in raw:
            errors.append(f"{path.relative_to(out_dir)}: missing light color-scheme meta")
        auditor = _LinkAndIdAudit()
        auditor.feed(raw)
        seen: set[str] = set()
        for dom_id in auditor.ids:
            if dom_id in seen:
                errors.append(f"{path.relative_to(out_dir)}: duplicate id {dom_id!r}")
            seen.add(dom_id)
        ids_by_file[path] = seen
        refs_by_file[path] = auditor.refs

    for path, refs in refs_by_file.items():
        for ref in refs:
            if ref.startswith(("http://", "https://", "data:", "mailto:", "javascript:", "blob:")):
                continue
            target_part, _, frag = ref.partition("#")
            clean_target = target_part.partition("?")[0]
            target_path = path if not clean_target else (path.parent / clean_target).resolve()
            if not target_path.exists():
                errors.append(f"{path.relative_to(out_dir)}: broken link {ref!r}")
                continue
            if frag and target_path in ids_by_file and frag not in ids_by_file[target_path]:
                errors.append(f"{path.relative_to(out_dir)}: broken fragment {ref!r}")

    scan_exts = {".html", ".svg", ".json", ".drawio", ".md", ".txt", ".mjs", ".css", ".js"}
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file() or path.name == "release-manifest.json":
            continue
        if path.suffix.lower() not in scan_exts:
            continue
        raw = path.read_text(encoding="utf-8", errors="replace")
        rel = str(path.relative_to(out_dir).as_posix())
        # Skip third-party notices for CJK false positives; always enforce strict scan across site artifacts
        for issue in scan_tier_b(raw, label=rel, forbid_cjk_home=True):
            errors.append(issue)

    return errors


def build_site(
    out_dir: Path,
    *,
    public_mode: bool = False,
    repo_url: str = DEFAULT_REPO_URL,
) -> dict[str, Any]:
    """Clean-build static site into `out_dir`, validate integrity, and write release-manifest.json."""
    fixtures = json.loads((LAB_SRC / "fixtures" / "verified-weflow-fixtures.json").read_text(encoding="utf-8"))
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Copy static styles, fonts, figures, diagrams, and interactive Lab (excluding tests when --public)
    shutil.copy2(SITE_SRC / "style.css", out_dir / "style.css")
    shutil.copytree(ASSETS_SRC, out_dir / "assets")
    shutil.copytree(FIGURES_SRC, out_dir / "figures")
    shutil.copytree(
        LAB_SRC,
        out_dir / "lab",
        ignore=shutil.ignore_patterns("tests") if public_mode else None,
    )
    (out_dir / "figures" / "drawio").mkdir(parents=True, exist_ok=True)
    for drawio in sorted(DIAGRAMS_SRC.glob("*.drawio")):
        shutil.copy2(drawio, out_dir / "figures" / "drawio" / drawio.name)

    (out_dir / "SITE-LICENSE.txt").write_text(SITE_LICENSE_TEXT, encoding="utf-8", newline="\n")

    # Parse & render the 6 chapters
    parsed_chapters: list[tuple[dict[str, str], str]] = []
    for md_path in sorted(ARTICLES_DIR.glob("*.md")):
        meta, body = _parse_frontmatter(md_path.read_text(encoding="utf-8"))
        parsed_chapters.append((meta, body))

    chapter_metas = [m for m, _ in parsed_chapters]
    for idx, (meta, body) in enumerate(parsed_chapters):
        prev_ch = chapter_metas[idx - 1] if idx > 0 else None
        next_ch = chapter_metas[idx + 1] if idx + 1 < len(parsed_chapters) else None
        html = _render_article_page(meta, body, prev_ch, next_ch, fixtures["weflow_version"], repo_url=repo_url)
        (out_dir / f"{meta['slug']}.html").write_text(html, encoding="utf-8", newline="\n")

    # Render Field Guide and Homepage
    (out_dir / "guide").mkdir(parents=True, exist_ok=True)
    (out_dir / "guide" / "index.html").write_text(
        render_guide_html(chapter_metas, fixtures, repo_url=repo_url),
        encoding="utf-8",
        newline="\n",
    )
    (out_dir / "index.html").write_text(
        render_home_html(chapter_metas, fixtures, repo_url=repo_url),
        encoding="utf-8",
        newline="\n",
    )

    from weflow.orchestration.team_service import render_team
    from weflow.orchestration.reconnect_trace import render_reconnect
    (out_dir / "reconnect.html").write_text(
        render_reconnect((REPO_ROOT / "deploy/reconnect.html").read_text(encoding="utf8"), hosted=True),
        encoding="utf8", newline="\n")
    (out_dir / "team.html").write_text(
        render_team((REPO_ROOT / "deploy/team.html").read_text(encoding="utf8"), hosted=True),
        encoding="utf8", newline="\n")
    (out_dir / "pickup.html").write_text(render_pickup(repo_url), encoding="utf-8", newline="\n")

    errors = validate_built_site(out_dir, public_mode=public_mode)
    if errors:
        raise RuntimeError("Site validation failed:\n" + "\n".join(errors))

    # Build deterministic self-excluded release-manifest.json
    entries: dict[str, dict[str, Any]] = {}
    for file_path in sorted(out_dir.rglob("*")):
        if not file_path.is_file() or file_path.name == "release-manifest.json":
            continue
        rel = file_path.relative_to(out_dir).as_posix()
        data = file_path.read_bytes()
        entries[rel] = {
            "bytes": len(data),
            "sha256": sha256(data).hexdigest(),
        }

    manifest = {
        "weflow_version": fixtures["weflow_version"],
        "public_mode": public_mode,
        "file_count": len(entries),
        "files": entries,
    }
    (out_dir / "release-manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the WeFlow-Harness static site.")
    parser.add_argument("--out", default="dist", help="Output directory (relative to repo root or absolute)")
    parser.add_argument("--public", action="store_true", help="Exclude test suites and enforce strict public sanitization")
    parser.add_argument("--repo-url", default=DEFAULT_REPO_URL, help="GitHub repository URL for header navigation links")
    args = parser.parse_args()

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = REPO_ROOT / out_path
    manifest = build_site(out_path, public_mode=args.public, repo_url=args.repo_url)
    print(f"Built WeFlow-Harness static site at {out_path} ({manifest['file_count']} files, public={manifest['public_mode']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
