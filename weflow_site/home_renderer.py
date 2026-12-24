"""Render the showcase homepage (`index.html`) with Sunlit Paper 2.0 styling and Portfolio Ecosystem Spine."""
from __future__ import annotations

from html import escape
from typing import Any


from weflow_site.reading_guide import CHAPTER_SUMMARIES


DEFAULT_REPO_URL = "https://github.com/1235357/weflow-harness"
PORTFOLIO_HOME_URL = "https://1235357.github.io/"
CASE_STUDY_URL = "https://1235357.github.io/projects/weflow-harness.html"
ENGINEERING_NOTES_URL = "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html"
UNIVERSE_URL = "https://1235357.github.io/#universe"


def render_home_html(
    chapters: list[dict[str, Any]],
    fixtures: dict[str, Any],
    *,
    repo_url: str = DEFAULT_REPO_URL,
) -> str:
    """Build `<out>/index.html` on Sunlit Paper 2.0 with problem-first copy and Portfolio Ecosystem Spine."""
    version = escape(fixtures["weflow_version"])

    chapter_cards = []
    for ch in chapters:
        slug = escape(ch["slug"])
        num = escape(ch["chapter"])
        title = escape(ch["title"])
        summary = escape(
            CHAPTER_SUMMARIES.get(
                ch["chapter"],
                "Architecture diagram, responsive panel stack, and contrastive failure walkthrough.",
            )
        )
        chapter_cards.append(
            f"""
            <article class="card-tile">
              <div>
                <div class="card-kicker">Appendix {num}</div>
                <h3>{title}</h3>
                <p>{summary}</p>
              </div>
              <div class="cta-row">
                <a class="primary-link" href="{slug}.html">Open Appendix {num}</a>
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
  <meta name="theme-color" content="#fbfaf8">
  <title>WeFlow-Harness Lab — How WeFlow Keeps Private Chats Out of Team AI Answers</title>
  <script>(function(){{try{{var p=new URLSearchParams(location.search);if(p.get("embed")==="1"||p.get("present")==="1"){{document.documentElement.classList.add("embedded-lab");}}}}catch(e){{}}}})();</script>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <header class="site-header">
    <div class="site-header-inner">
      <div class="site-signature">
        <a href="{PORTFOLIO_HOME_URL}" target="_top">Zhentong (Tony) Ye</a>
        <span class="sig-sep" aria-hidden="true">/</span>
        <a class="sig-lab" href="index.html">WeFlow-Harness Lab</a>
      </div>
      <nav class="site-nav" aria-label="Portfolio ecosystem navigation">
        <a href="{CASE_STUDY_URL}">&larr; Case Study</a>
        <a href="#demo">5-Stage Lab</a>
        <a href="{ENGINEERING_NOTES_URL}">Engineering Notes &nearr;</a>
        <a href="{UNIVERSE_URL}">3D Universe &nearr;</a>
        <a href="{escape(repo_url, quote=True)}">GitHub &nearr;</a>
        <a class="nav-accent" href="{PORTFOLIO_HOME_URL}" target="_top">Portfolio &rarr;</a>
      </nav>
    </div>
  </header>

  <main class="site-main">
    <section class="hero-card">
      <p class="hero-eyebrow">WeFlow-Harness v{version} &middot; Browser-Runnable Safety Sandbox</p>
      <h1>How WeFlow keeps private chats out of team AI answers</h1>
      <p class="hero-lead">When an assistant searches workplace chats and calls external tools, one leaked scope or unpruned write tool can expose private messages or trigger unintended actions. Switch caller roles, inspect retrieval and memory, filter the tool list and try scheduling without approval. Five JavaScript simulations use examples exported from Python. The lab runs locally in your browser without accessing chats or publishing posts.</p>
      <p class="hero-attribution">Apache-2.0 open source &middot; Architectural attribution to Yingda Yu &amp; Spartina contributors.</p>
      <div class="cta-row">
        <a class="primary-link" href="#demo">Try 5-Stage Sandbox</a>
        <a class="nav-link" href="{ENGINEERING_NOTES_URL}">Read Engineering Notes &nearr;</a>
        <a class="nav-link" href="{CASE_STUDY_URL}">&larr; Portfolio Case Study</a>
      </div>
    </section>

    <section class="workbench-card" id="demo">
      <div class="section-head">
        <h2>Interactive 5-Stage Harness Sandbox</h2>
        <div class="demo-controls">
          <button type="button" id="expand-lab-btn" aria-expanded="false">Expand lab</button>
          <a class="nav-link" href="lab/index.html">Open standalone lab &nearr;</a>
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
        <h2>Interactive Architecture Figures &amp; Source Diagrams</h2>
      </div>
      <p class="section-lead">Explore how capture boundaries, SQLite storage, MCP tool selection, and fail-closed approval locks connect end to end.</p>
      <div class="cards-grid">
        <article class="card-tile">
          <div>
            <div class="card-kicker">Interactive System Graph</div>
            <h3>Decoupled Harness Architecture</h3>
            <p>Trace module boundaries across thin client capture, PowerContext Hub, SQL RBAC hybrid RAG, lossless ledger, and tool pruner.</p>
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
            <p>Follow 5-stage readiness promotion, explicit owner approval, atomic SQLite quota locks, kill-switch halts, and honest N/A reporting.</p>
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
        <h2>Local Architecture Reference Appendices</h2>
        <a class="nav-link" href="guide/index.html">Appendix index &rarr;</a>
      </div>
      <div class="appendix-callout">
        <p><strong>Canonical reading path:</strong> For the full narrative walkthrough and cross-linked design lessons (Ch. 15&ndash;24), read the Obsidian-style <a href="{ENGINEERING_NOTES_URL}">Engineering Notes</a>. The six local reference appendices below mirror the diagrams, responsive mobile panels, and worked diagnostic checks offline.</p>
        <a class="primary-link" href="{ENGINEERING_NOTES_URL}">Open Engineering Notes &nearr;</a>
      </div>
      <div class="cards-grid">
        {chapter_grid}
      </div>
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
        <span><a href="SITE-LICENSE.txt">Licenses &amp; Notices</a> &middot; <a href="guide/index.html">Local Appendices</a></span>
      </div>
    </div>
  </footer>

  <script>
    (function () {{
      var stage = document.getElementById("demo-stage");
      var iframe = document.getElementById("lab-iframe");
      var expandBtn = document.getElementById("expand-lab-btn");
      var collapseBtn = document.getElementById("collapse-lab-btn");
      if (!stage || !expandBtn || !collapseBtn) return;

      function applyEmbeddedHeight(h) {{
        if (!iframe || stage.classList.contains("is-expanded")) return;
        var num = Number(h);
        if (Number.isFinite(num) && num >= 360 && num <= 4000) {{
          iframe.style.height = Math.ceil(num) + "px";
        }}
      }}

      function measureSameOriginIframe() {{
        if (!iframe || stage.classList.contains("is-expanded")) return;
        try {{
          var doc = iframe.contentDocument;
          if (!doc) return;
          var shell = doc.querySelector(".lab-shell");
          var h = shell ? shell.getBoundingClientRect().bottom + 12 : doc.documentElement.scrollHeight;
          applyEmbeddedHeight(h);
        }} catch (_) {{}}
      }}

      window.addEventListener("message", function (ev) {{
        if (ev.origin !== window.location.origin) return;
        if (ev.data && ev.data.type === "weflow-lab-height") {{
          applyEmbeddedHeight(ev.data.height);
        }}
      }});

      if (iframe) {{
        iframe.addEventListener("load", function () {{
          measureSameOriginIframe();
          setTimeout(measureSameOriginIframe, 250);
        }});
        window.addEventListener("resize", measureSameOriginIframe);
      }}

      function setExpanded(on) {{
        stage.classList.toggle("is-expanded", on);
        document.body.classList.toggle("demo-scroll-locked", on);
        expandBtn.setAttribute("aria-expanded", on ? "true" : "false");
        expandBtn.textContent = on ? "Collapse lab" : "Expand lab";
        if (!on) {{
          setTimeout(measureSameOriginIframe, 60);
        }}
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
