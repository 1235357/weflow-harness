"""Render the Local Architecture Reference Appendices index page (`guide/index.html`)."""
from __future__ import annotations

from html import escape
from typing import Any


DEFAULT_REPO_URL = "https://github.com/1235357/weflow-harness"
PORTFOLIO_HOME_URL = "https://1235357.github.io/"
CASE_STUDY_URL = "https://1235357.github.io/projects/weflow-harness.html"
ENGINEERING_NOTES_URL = "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html"
UNIVERSE_URL = "https://1235357.github.io/#universe"


CHAPTER_SUMMARIES: dict[str, str] = {
    "01": "Three-tier edge, hub, and control-plane boundaries, lazy startup footprint, and standby gateway failover.",
    "02": "Role-based candidate selection, two-way scope isolation, hybrid ranking, and zero-token abstention floors.",
    "03": "Exact-token privacy filters, append-only SQLite WAL history, and prefix-stable context compaction.",
    "04": "Fail-closed read-only tool registries, pre-early-return tool pruning, and telemetry scrubbing.",
    "05": "Five-stage platform readiness, atomic SQLite daily quotas, kill-switch halts, and honest N/A reporting.",
    "06": "Frozen SHA-256 verification manifests, cold-read isolation, cross-OS determinism, and offline CI checks.",
}


def render_guide_html(
    chapters: list[dict[str, Any]],
    fixtures: dict[str, Any],
    *,
    repo_url: str = DEFAULT_REPO_URL,
) -> str:
    """Build `<out>/guide/index.html` framing the 6 local pages as appendices to the canonical Engineering Notes."""
    version = escape(fixtures["weflow_version"])

    rows = []
    for ch in chapters:
        slug = escape(ch["slug"])
        title = escape(ch["title"])
        num = escape(ch["chapter"])
        summary = escape(
            CHAPTER_SUMMARIES.get(
                ch["chapter"],
                "Architecture diagram, responsive mobile panel stack, and contrastive failure walkthrough.",
            )
        )
        arch_link = (
            f'<a class="nav-link" href="../{escape(ch["archify"])}">Interactive</a>'
            if ch.get("archify")
            else ""
        )
        rows.append(
            f"""
            <article class="card-tile">
              <div>
                <div class="card-kicker">Appendix {num}</div>
                <h3>{title}</h3>
                <p>{summary}</p>
              </div>
              <div class="cta-row">
                <a class="primary-link" href="../{slug}.html">Open Appendix {num}</a>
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
  <meta name="theme-color" content="#fbfaf8">
  <title>Architecture Reference Appendices — WeFlow-Harness v{version}</title>
  <script>(function(){{try{{var p=new URLSearchParams(location.search);if(p.get("embed")==="1"||p.get("present")==="1"){{document.documentElement.classList.add("embedded-lab");}}if(localStorage.getItem("sunlit-paper-variant")==="forest"){{document.documentElement.setAttribute("data-paper","forest");}}}}catch(e){{}}}})();</script>
  <link rel="stylesheet" href="../style.css">
</head>
<body class="reading-page">
  <header class="site-header">
    <div class="site-header-inner">
      <div class="site-signature">
        <a href="{PORTFOLIO_HOME_URL}" target="_top">Zhentong (Tony) Ye</a>
        <span class="sig-sep" aria-hidden="true">/</span>
        <a class="sig-lab" href="../index.html">WeFlow-Harness Lab</a>
      </div>
      <nav class="site-nav" aria-label="Portfolio ecosystem navigation">
        <a href="{CASE_STUDY_URL}">&larr; Case Study</a>
        <a href="../lab/index.html">5-Stage Lab</a>
        <a href="{ENGINEERING_NOTES_URL}">Engineering Notes &nearr;</a>
        <a href="{UNIVERSE_URL}">3D Universe &nearr;</a>
        <a href="{escape(repo_url, quote=True)}">GitHub &nearr;</a>
        <a class="nav-accent" href="{PORTFOLIO_HOME_URL}" target="_top">Portfolio &rarr;</a>
        <button type="button" class="paper-variant-btn" id="paper-variant-btn" aria-label="Switch paper ink between Sunlit Klein and Forest Ink" aria-pressed="false" title="Paper ink: Sunlit · Klein / Forest"><span class="paper-swatch-dot" aria-hidden="true"></span><span class="paper-swatch-label">Forest</span></button>
      </nav>
    </div>
  </header>

  <main class="site-main reading-main">
    <section class="hero-card">
      <p class="hero-eyebrow">WeFlow-Harness v{version} &middot; Offline Reference Appendices</p>
      <h1>Local Architecture Reference <em class="brush-accent">Appendices<svg class="brush-underline" viewBox="0 0 290 20" preserveAspectRatio="none" aria-hidden="true"><path d="M3 15Q131 -4 286 7 M46 16Q185 2 264 11"/></svg></em></h1>
      <p class="hero-lead">For the full narrative walkthrough and cross-linked systems lessons, start with the canonical Obsidian-style <a href="{ENGINEERING_NOTES_URL}">Engineering Notes (Ch. 15&ndash;24)</a>. These six self-contained pages keep the Draw.io architecture figures, mobile panel stacks, and contrastive failure checks available directly alongside the browser sandbox.</p>
      <p class="hero-attribution">Apache-2.0 open source &middot; Architectural attribution to Yingda Yu &amp; Spartina contributors.</p>
      <div class="cta-row">
        <a class="primary-link" href="{ENGINEERING_NOTES_URL}">Read Canonical Engineering Notes &nearr;</a>
        <a class="nav-link" href="../lab/index.html">Open 5-Stage Sandbox</a>
        <a class="nav-link" href="../01-decoupled-harness-topology.html">Start at Appendix 01</a>
      </div>
    </section>

    <section aria-label="Architecture reference appendices">
      <div class="section-head">
        <h2>Six Figure-First Reference Pages</h2>
      </div>
      <div class="cards-grid">
        {cards_html}
      </div>
    </section>

    <section class="surface-card" style="margin-top: 28px;">
      <h2>How These Appendices Complement the Lab</h2>
      <p>Each appendix opens directly with its verified Draw.io figure, pairs concrete worked calculations with contrastive failure cases, and ties the underlying invariants back to the live controls in the 5-stage browser sandbox.</p>
    </section>
  </main>

  <footer class="site-footer">
    <div class="site-footer-inner">
      <div class="footer-return-row">
        <span class="footer-brand">Zhentong (Tony) Ye &middot; Portfolio Ecosystem</span>
        <div class="footer-links">
          <a class="nav-link" href="{CASE_STUDY_URL}">&larr; Portfolio Case Study</a>
          <a class="nav-link" href="{ENGINEERING_NOTES_URL}">Engineering Notes (Ch. 15&ndash;24) &nearr;</a>
          <a class="nav-link" href="{UNIVERSE_URL}">3D Universe &nearr;</a>
          <a class="nav-link" href="{PORTFOLIO_HOME_URL}" target="_top">Portfolio Home</a>
        </div>
      </div>
      <div class="footer-meta">
        <span>WeFlow-Harness v{version} &middot; Apache-2.0 Open Source &middot; Attribution to Yingda Yu &amp; Spartina contributors</span>
        <span><a href="../SITE-LICENSE.txt">Licenses &amp; Notices</a> &middot; <a href="../index.html">WeFlow-Harness Lab Home</a></span>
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
