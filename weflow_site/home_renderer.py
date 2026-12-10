"""Render the showcase homepage (`index.html`) with single-identity embedded Lab and explorable figures."""
from __future__ import annotations

from html import escape
from typing import Any


DEFAULT_REPO_URL = "https://github.com/Spartina-Technology/weflow-harness"


def render_home_html(
    chapters: list[dict[str, Any]],
    fixtures: dict[str, Any],
    *,
    repo_url: str = DEFAULT_REPO_URL,
) -> str:
    """Build `<out>/index.html` with crisp above-the-fold identity and zero duplicate chrome."""
    counts = fixtures["package_counts"]
    mcp = fixtures["mcp_tools"]
    plat_count = len(fixtures["growth_platforms"])

    chapter_cards = []
    for ch in chapters:
        slug = escape(ch["slug"])
        num = escape(ch["chapter"])
        title = escape(ch["title"])
        chapter_cards.append(
            f"""
            <article class="card-tile">
              <div>
                <div class="card-kicker">Chapter {num}</div>
                <h3>{title}</h3>
                <p>Diagram: <code>{escape(ch["diagram"])}.svg</code></p>
              </div>
              <div class="cta-row">
                <a class="primary-link" href="{slug}.html">Read chapter {num}</a>
                <a class="nav-link" href="figures/drawio/{escape(ch["diagram"])}.svg">View SVG</a>
              </div>
            </article>
            """
        )

    chapter_grid = "\n".join(chapter_cards)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="theme-color" content="#f7f8fa">
  <title>WeFlow-Harness — Fail-Closed Agent Engineering Showcase</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <header class="site-header">
    <div class="site-header-inner">
      <a class="site-brand" href="index.html">
        <span class="site-brand-dot" aria-hidden="true"></span>
        <span>WeFlow-Harness</span>
      </a>
      <nav class="site-nav" aria-label="Primary navigation">
        <a class="nav-link" href="#demo">Interactive lab</a>
        <a class="nav-link" href="guide/index.html">Field guide</a>
        <a class="nav-link" href="#figures">Architecture figures</a>
        <a class="nav-link" href="{escape(repo_url, quote=True)}">GitHub</a>
      </nav>
    </div>
  </header>

  <main class="site-main">
    <section class="hero-card">
      <h1>WeFlow-Harness v{escape(fixtures["weflow_version"])}</h1>
      <p class="hero-lead">Decoupled multi-agent runtime isolating client capture, SQL-first RBAC hybrid RAG, lossless context compaction, read-only MCP pre-pruning, and fail-closed distribution controls across Edge, Hub, and Control Plane boundaries.</p>
      <div class="stat-strip">
        <span class="stat-pill">{counts["subpackages"]} Subpackages · {counts["top_modules"]} Top Modules · {counts["total_py_files"]} Python Files</span>
        <span class="stat-pill">{mcp["total_count"]} MCP Tools ({mcp["read_only_count"]} Read-Only)</span>
        <span class="stat-pill">{plat_count} Growth Platforms</span>
        <span class="stat-pill">{counts["pillars"]} Pillars</span>
      </div>
      <div class="cta-row">
        <a class="primary-link" href="lab/index.html">Open standalone lab</a>
        <a class="nav-link" href="guide/index.html">Read 6-chapter field guide</a>
      </div>
    </section>

    <section class="surface-card" id="demo">
      <div class="section-head">
        <h2>Interactive Harness Workbench</h2>
        <div class="demo-controls">
          <button type="button" id="expand-lab-btn" aria-expanded="false">Expand lab</button>
          <a class="nav-link" href="lab/index.html">Open standalone lab -&gt;</a>
        </div>
      </div>
      <div class="demo-stage" id="demo-stage">
        <div class="expanded-bar">
          <button type="button" id="collapse-lab-btn">Exit fullscreen (Esc)</button>
        </div>
        <iframe id="lab-iframe" src="lab/index.html?embed=1" title="WeFlow Harness Interactive Lab" allowfullscreen></iframe>
      </div>
    </section>

    <section class="surface-card" id="figures">
      <div class="section-head">
        <h2>Explorable Architecture Figures &amp; Source Diagrams</h2>
      </div>
      <div class="cards-grid">
        <article class="card-tile">
          <div>
            <div class="card-kicker">Interactive System Graph</div>
            <h3>Decoupled Harness Architecture</h3>
            <p>Inspect live module boundaries across WeChat Edge, PowerContext Hub, Hybrid RAG, Context Ledger, and Git Coordinator.</p>
          </div>
          <div class="cta-row">
            <a class="primary-link" href="figures/weflow-architecture.archify.html">Open Archify viewer</a>
            <a class="nav-link" href="figures/drawio/01-spartina-org-architecture.svg">Open full SVG</a>
          </div>
        </article>
        <article class="card-tile">
          <div>
            <div class="card-kicker">Interactive Control Flow</div>
            <h3>Growth Fail-Closed Dispatch Pipeline</h3>
            <p>Trace 5-stage readiness verification, owner approval, daily quota reservation, kill-switch halting, and N/A reporting.</p>
          </div>
          <div class="cta-row">
            <a class="primary-link" href="figures/growth-dispatch.archify.html">Open Archify viewer</a>
            <a class="nav-link" href="figures/drawio/06-spartina-ecosystem-and-growth-engine-v630.svg">Open full SVG</a>
          </div>
        </article>
      </div>
    </section>

    <section id="chapters">
      <div class="section-head">
        <h2>6-Chapter Engineering Field Guide</h2>
        <a class="nav-link" href="guide/index.html">View guide index -&gt;</a>
      </div>
      <div class="cards-grid">
        {chapter_grid}
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="site-footer-inner">
      <span>WeFlow-Harness v{escape(fixtures["weflow_version"])} · Apache-2.0 Open Source · Attribution to Yingda Yu &amp; contributors</span>
      <div class="cta-row">
        <a class="nav-link" href="SITE-LICENSE.txt">Licenses</a>
        <a class="nav-link" href="guide/index.html">Field guide</a>
      </div>
    </div>
  </footer>

  <script>
    (function () {{
      var stage = document.getElementById("demo-stage");
      var expandBtn = document.getElementById("expand-lab-btn");
      var collapseBtn = document.getElementById("collapse-lab-btn");
      if (!stage || !expandBtn || !collapseBtn) return;

      function setExpanded(on) {{
        stage.classList.toggle("is-expanded", on);
        document.body.classList.toggle("demo-scroll-locked", on);
        expandBtn.setAttribute("aria-expanded", on ? "true" : "false");
        expandBtn.textContent = on ? "Collapse lab" : "Expand lab";
      }}

      expandBtn.addEventListener("click", function () {{
        if (stage.classList.contains("is-expanded")) {{
          if (document.fullscreenElement && document.exitFullscreen) {{
            document.exitFullscreen().catch(function () {{ setExpanded(false); }});
          }} else {{
            setExpanded(false);
          }}
          return;
        }}
        setExpanded(true);
        if (stage.requestFullscreen) {{
          stage.requestFullscreen().then(function () {{ setExpanded(true); }}).catch(function () {{ setExpanded(true); }});
        }}
      }});

      collapseBtn.addEventListener("click", function () {{
        if (document.fullscreenElement && document.exitFullscreen) {{
          document.exitFullscreen().catch(function () {{ setExpanded(false); }});
        }} else {{
          setExpanded(false);
        }}
      }});

      document.addEventListener("fullscreenchange", function () {{
        if (document.fullscreenElement === stage) {{
          setExpanded(true);
        }} else if (!document.fullscreenElement) {{
          setExpanded(false);
        }}
      }});

      document.addEventListener("keydown", function (ev) {{
        if (ev.key === "Escape" && stage.classList.contains("is-expanded")) {{
          if (document.fullscreenElement && document.exitFullscreen) {{
            document.exitFullscreen().catch(function () {{ setExpanded(false); }});
          }} else {{
            setExpanded(false);
          }}
        }}
      }});
    }})();
  </script>
</body>
</html>
"""
