"""Render the 6-chapter Field Guide index page (`guide/index.html`)."""
from __future__ import annotations

from html import escape
from typing import Any


DEFAULT_REPO_URL = "https://github.com/Spartina-Technology/weflow-harness"


def render_guide_html(
    chapters: list[dict[str, Any]],
    fixtures: dict[str, Any],
    *,
    repo_url: str = DEFAULT_REPO_URL,
) -> str:
    """Build `<out>/guide/index.html` using unified light chrome and single-identity nav."""
    counts = fixtures["package_counts"]
    mcp = fixtures["mcp_tools"]
    plat_count = len(fixtures["growth_platforms"])

    rows = []
    for ch in chapters:
        slug = escape(ch["slug"])
        title = escape(ch["title"])
        num = escape(ch["chapter"])
        diagram = escape(ch["diagram"])
        arch_link = (
            f'<a class="nav-link" href="../{escape(ch["archify"])}">Interactive figure</a>'
            if ch.get("archify")
            else ""
        )
        rows.append(
            f"""
            <article class="card-tile">
              <div>
                <div class="card-kicker">Chapter {num}</div>
                <h3>{title}</h3>
                <p>Diagram: <code>{diagram}.svg</code> · Responsive panel view &amp; held-out unseen diagnostic included.</p>
              </div>
              <div class="cta-row">
                <a class="primary-link" href="../{slug}.html">Read chapter {num}</a>
                {arch_link}
              </div>
            </article>
            """
        )

    cards_html = "\n".join(rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="theme-color" content="#f7f8fa">
  <title>Field Guide — WeFlow-Harness v{escape(fixtures["weflow_version"])}</title>
  <link rel="stylesheet" href="../style.css">
</head>
<body class="reading-page">
  <header class="site-header">
    <div class="site-header-inner">
      <a class="site-brand" href="../index.html">
        <span class="site-brand-dot" aria-hidden="true"></span>
        <span>WeFlow-Harness</span>
      </a>
      <nav class="site-nav" aria-label="Primary navigation">
        <a class="nav-link" href="../index.html">Overview</a>
        <a class="nav-link" href="../lab/index.html">Interactive lab</a>
        <a class="nav-link" href="{escape(repo_url, quote=True)}">GitHub</a>
      </nav>
    </div>
  </header>

  <main class="site-main reading-main">
    <section class="hero-card">
      <h1>Architecture Field Guide</h1>
      <p class="hero-lead">Six figure-first technical chapters tracing how WeFlow-Harness v{escape(fixtures["weflow_version"])} separates Edge capture, Hub state, and Control-Plane verification across {counts["subpackages"]} subpackages, {counts["top_modules"]} top-level modules, {mcp["total_count"]} MCP tools ({mcp["read_only_count"]} read-only), and {plat_count} distribution platforms.</p>
      <div class="cta-row">
        <a class="primary-link" href="../01-decoupled-harness-topology.html">Start at Chapter 01</a>
        <a class="nav-link" href="../lab/index.html">Open 5-stage Interactive Lab</a>
      </div>
    </section>

    <section aria-label="Chapters">
      <div class="section-head">
        <h2>Progressive Reading Path</h2>
      </div>
      <div class="cards-grid">
        {cards_html}
      </div>
    </section>

    <section class="surface-card" style="margin-top: 24px;">
      <h2>Pedagogical &amp; Verification Design</h2>
      <p>Every chapter opens directly with its system figure, pairs discrimination vs connection mental models with worked calculations and contrastive failure cases, and links formal foundations to Northwestern MSCS coursework (CS 310, CS 381, CS 461, and CS 496-9).</p>
    </section>
  </main>

  <footer class="site-footer">
    <div class="site-footer-inner">
      <span>WeFlow-Harness · Apache-2.0 · Attribution to Yingda Yu &amp; contributors</span>
      <a class="nav-link" href="../SITE-LICENSE.txt">Licenses &amp; Notices</a>
    </div>
  </footer>
</body>
</html>
"""
