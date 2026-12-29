"""Render the showcase homepage (`index.html`) with Sunlit Paper 2.0 styling and Portfolio Ecosystem Spine."""
from __future__ import annotations

from html import escape
from typing import Any

from examples.receipt_replay import chat_replay
from weflow.orchestration.team_workflow import last_verified_cut, replay
from weflow_site.reading_guide import CHAPTER_SUMMARIES, PROJECT_NOTICE


DEFAULT_REPO_URL = "https://github.com/1235357/weflow-harness"
PORTFOLIO_HOME_URL = "https://1235357.github.io/"
CASE_STUDY_URL = "https://1235357.github.io/projects/weflow-harness.html"
ENGINEERING_NOTES_URL = "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html"
UNIVERSE_URL = "https://1235357.github.io/#universe"


def _review_strip() -> str:
    """Render the actual offline catalog and verify the winning cut against its reply."""
    trace = replay()
    picked = last_verified_cut(trace["catalog"], trace["reviews"])
    newest = max(trace["catalog"], key=lambda c: c["version"])
    if (picked is None or newest["review"] is not None or
            trace["internal"]["body"] != f"Demo cut v{picked['version']}. Reference: {picked['review']}."):
        raise ValueError("Update the review comparison to match the team replay")
    return f"""
      <figure class="cut-comparison">
        <figcaption>“Which cut did the team last approve?”</figcaption>
        <div class="film-pair">
          <div><b>v{int(newest['version'])}</b><span>Newest export<small>No review</small></span></div>
          <div><b>v{int(picked['version'])}</b><span>Approved<small>{escape(picked['review'])}</small></span></div>
        </div>
      </figure>"""


def _reply_replay() -> str:
    """Bake three observations of the same in-memory attempt into the static page."""
    chat = chat_replay()
    attempt = chat["attempt"]
    request = escape(attempt["request_id"])
    controls = []
    for key in ("timeout", "other_request", "match"):
        observation = chat["observations"][key]
        seen = escape(observation["attempt"]["request_id"])
        status = escape(observation["status"])
        label = "Timeout" if status == "unknown" else f"{seen} &middot; {status}"
        verdict, reason = {
            "unconfirmed": (
                f"Wait for {request}.", "The reply may have gone through. Sending it again could post it twice."
            ),
            "mismatch": (
                f"Check {request} first.", f"{seen} is a different request. Resending {request} could post the reply twice."
            ),
            "send_recorded": (
                "No need to resend.", "The ID, room and text match. The send is recorded. Who read it is still unknown."
            ),
        }[observation["decision"]]
        if key == "timeout":
            initial = f"<strong>{verdict}</strong> {reason}"
        controls.append(
            f'<label><input type="radio" name="receipt" id="receipt-{key}" value="{key}"'
            f' data-verdict="{verdict}" data-reason="{reason}" aria-controls="reply-result"'
            f'{" checked" if key == "timeout" else ""}><span>{label}</span></label>'
        )
    return f"""
      <section class="reply-replay" id="reply-replay" aria-labelledby="reply-title">
        <p class="replay-kicker">Grass &middot; Simulated chat &middot; Nothing is sent</p>
        <h2 id="reply-title">Connection lost. Send it again?</h2>
        <p class="reply-bubble"><strong>{escape(attempt["room"].capitalize())} room &middot; {request} queued</strong> “{escape(attempt["body"])}”</p>
        <fieldset hidden>
          <legend>Change the receipt</legend>
          <div class="reply-choices">{"".join(controls)}</div>
        </fieldset>
        <output id="reply-result" aria-live="polite" aria-atomic="true">{initial}</output>
      </section>
      <script>
        (function () {{
          const choices = document.querySelector("#reply-replay fieldset");
          const result = document.getElementById("reply-result");
          function showReceipt() {{
            const receipt = choices.querySelector("input:checked");
            const verdict = document.createElement("strong");
            verdict.textContent = receipt.dataset.verdict;
            result.replaceChildren(verdict, " " + receipt.dataset.reason);
          }}
          choices.addEventListener("change", showReceipt);
          window.addEventListener("pageshow", showReceipt);
          choices.hidden = false;
        }})();
      </script>"""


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
                <a class="card-visual" href="{slug}.html" aria-hidden="true" tabindex="-1">
                  <img class="card-thumb" loading="lazy" decoding="async" src="figures/drawio/{escape(ch["diagram"])}.svg" alt="">
                </a>
                <div class="card-kicker">Appendix {num}</div>
                <h3>{title}</h3>
                <p>{summary}</p>
              </div>
              <div class="cta-row">
                <a class="primary-link" href="{slug}.html">Open Appendix {num}</a>
                <a class="nav-link" href="figures/drawio/{escape(ch["diagram"])}.svg">Full SVG</a>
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
  <title>WeFlow Harness · From a team message to a reviewed result</title>
  <script>(function(){{try{{var p=new URLSearchParams(location.search);if(p.get("embed")==="1"||p.get("present")==="1"){{document.documentElement.classList.add("embedded-lab");}}if(localStorage.getItem("sunlit-paper-variant")==="forest"){{document.documentElement.setAttribute("data-paper","forest");}}}}catch(e){{}}}})();</script>
  <link rel="stylesheet" href="style.css">
</head>
<body class="showcase-home">
  <header class="site-header">
    <div class="site-header-inner">
      <div class="site-signature">
        <a href="{PORTFOLIO_HOME_URL}" target="_top">Zhentong (Tony) Ye</a>
        <span class="sig-sep" aria-hidden="true">/</span>
        <a class="sig-lab" href="lab/index.html">WeFlow lab</a>
      </div>
      <nav class="site-nav" aria-label="Portfolio ecosystem navigation">
        <a href="{CASE_STUDY_URL}">&larr; Case study</a>
        <a href="{ENGINEERING_NOTES_URL}">Engineering Notes</a>
        <a href="{UNIVERSE_URL}">3D Universe &nearr;</a>
        <a href="{escape(repo_url, quote=True)}">GitHub &nearr;</a>
        <a class="nav-accent" href="{PORTFOLIO_HOME_URL}" target="_top">Portfolio &rarr;</a>
        <button type="button" class="paper-variant-btn" id="paper-variant-btn" aria-label="Switch paper ink between Sunlit Klein and Forest Ink" aria-pressed="false" title="Paper ink: Sunlit · Klein / Forest"><span class="paper-swatch-dot" aria-hidden="true"></span><span class="paper-swatch-label">Forest</span></button>
      </nav>
    </div>
  </header>

  <main class="site-main">
    <section class="hero-card scope-intro">
      <div>
      <p class="hero-eyebrow">WeFlow Harness &middot; Engine v{version} &middot; Sample chats</p>
      <h1>From a team message to a <em class="brush-accent">reviewed result<svg class="brush-underline" viewBox="0 0 290 20" preserveAspectRatio="none" aria-hidden="true"><path d="M3 15Q131 -4 286 7 M46 16Q185 2 264 11"/></svg></em></h1>
      {_review_strip()}
      <p class="hero-attribution">Grass checks who asked. Forge tracks the job. The review ID tells Grass which file to send back.</p>
      <nav class="deployment-links" aria-label="Self-hosting and deployment example">
        <a href="team.html">Trace the job &rarr;</a>
        <a href="{escape(repo_url.rstrip('/'), quote=True)}/blob/main/DEPLOY.md">Deploy on Linux &nearr;</a>
        <a href="pickup.html">Replay a lookup &rarr;</a>
        <a href="{CASE_STUDY_URL}#deployment-replay">Grass case study &nearr;</a>
      </nav>
      </div>
      {_reply_replay()}
    </section>

    <section class="workbench-card" id="demo">
      <div class="section-head">
        <h2>Switch chats to compare the notes</h2>
        <div class="demo-controls">
          <button type="button" id="expand-lab-btn" aria-expanded="false" aria-controls="demo-stage" aria-haspopup="dialog">Expand lab</button>
          <a class="nav-link" id="open-lab" href="lab/index.html?stage=chats#stage-switcher">Open Chats &nearr;</a>
        </div>
      </div>
      <div class="demo-stage" id="demo-stage" aria-label="WeFlow sample lab" role="group">
        <div class="expanded-bar">
          <button type="button" id="collapse-lab-btn">Exit fullscreen (Esc)</button>
        </div>
        <iframe id="lab-iframe" src="lab/index.html?embed=1" title="WeFlow Harness Interactive Lab" allowfullscreen></iframe>
      </div>
      <p class="hero-attribution">The agent checks which notes the chat can read before searching. All messages here are fictional.</p>
    </section>

    <section class="surface-card" id="figures">
      <div class="section-head">
        <h2>Three visual boundaries in one request</h2>
      </div>
      <div class="cards-grid">
        <article class="card-tile">
          <div>
            <div class="card-visual" aria-hidden="true">
              <svg viewBox="0 0 320 116" fill="none" text-anchor="middle" font-size="13">
                <rect x="3" y="12" width="92" height="92" rx="6" fill="#ebf0fc" stroke="#002fa7" stroke-width="1.5"/>
                <text x="49" y="42" font-weight="700" fill="#002fa7">Role scope</text>
                <text x="49" y="62" fill="#181715">Filter first</text>
                <text x="49" y="80" fill="#585653">before top-k</text>
                <path d="M97 58h14" stroke="#002fa7" stroke-width="1.8"/><polygon points="106,53 114,58 106,63" fill="#002fa7"/>
                <rect x="116" y="12" width="92" height="92" rx="6" fill="#fffefa" stroke="#181715" stroke-width="1.4"/>
                <text x="162" y="42" font-weight="700" fill="#181715">FTS5 + RRF</text>
                <text x="162" y="62" fill="#155e4a">Rank up to</text>
                <text x="162" y="80" fill="#585653">40 hits</text>
                <path d="M210 58h14" stroke="#155e4a" stroke-width="1.8"/><polygon points="219,53 227,58 219,63" fill="#155e4a"/>
                <rect x="229" y="12" width="88" height="92" rx="6" fill="#edf6f3" stroke="#155e4a" stroke-width="1.5"/>
                <text x="273" y="42" font-weight="700" fill="#155e4a">Visible</text>
                <text x="273" y="62" fill="#181715">Public</text>
                <text x="273" y="80" fill="#181715">notice</text>
              </svg>
            </div>
            <div class="card-kicker">01 &middot; Search &amp; RBAC</div>
            <h3>Filter access before ranking</h3>
            <p>Forty private memos fill the search results. Where did the public notice go?</p>
          </div>
          <div class="cta-row">
            <a class="primary-link" href="figures/weflow-architecture.archify.html">Explore diagram</a>
            <a class="nav-link" href="figures/drawio/01-spartina-org-architecture.svg">Open full SVG</a>
          </div>
        </article>
        <article class="card-tile">
          <div>
            <div class="card-visual" aria-hidden="true">
              <svg viewBox="0 0 320 116" fill="none" text-anchor="middle" font-size="13">
                <rect x="3" y="12" width="92" height="92" rx="6" fill="#f8f3e7" stroke="#7d5612" stroke-width="1.5"/>
                <text x="49" y="42" font-weight="700" fill="#7d5612">Shared link</text>
                <text x="49" y="62" fill="#181715">Long quote</text>
                <text x="49" y="80" fill="#181715">at the end</text>
                <path d="M97 58h14" stroke="#7d5612" stroke-width="1.8"/><polygon points="106,53 114,58 106,63" fill="#7d5612"/>
                <rect x="116" y="12" width="92" height="92" rx="6" fill="#ebf0fc" stroke="#002fa7" stroke-width="1.5"/>
                <text x="162" y="42" font-weight="700" fill="#002fa7">Read gate</text>
                <text x="162" y="62" fill="#181715">#js_content</text>
                <text x="162" y="80" fill="#585653">Source URL</text>
                <path d="M210 58h14" stroke="#155e4a" stroke-width="1.8"/><polygon points="219,53 227,58 219,63" fill="#155e4a"/>
                <rect x="229" y="12" width="88" height="92" rx="6" fill="#edf6f3" stroke="#155e4a" stroke-width="1.5"/>
                <text x="273" y="54" font-weight="700" fill="#155e4a">Grounded</text>
                <text x="273" y="74" fill="#181715">Reply draft</text>
              </svg>
            </div>
            <div class="card-kicker">02 &middot; Deep Reading (v1.3.9)</div>
            <h3>Read the article before replying</h3>
            <p>Follow a shared link past the headline. Check which article text and references make it into the draft.</p>
          </div>
          <div class="cta-row">
            <a class="primary-link" href="{escape(repo_url.rstrip('/'), quote=True)}/tree/self-host-v1.3.9">v1.3.9 source &nearr;</a>
            <a class="nav-link" href="reconnect.html">Reconnect replay</a>
          </div>
        </article>
        <article class="card-tile">
          <div>
            <div class="card-visual" aria-hidden="true">
              <svg viewBox="0 0 320 116" fill="none" text-anchor="middle" font-size="13">
                <rect x="3" y="12" width="92" height="92" rx="6" fill="#fffefa" stroke="#181715" stroke-width="1.4"/>
                <text x="49" y="42" font-weight="700" fill="#181715">SQLite quota</text>
                <text x="49" y="62" fill="#585653">BEGIN</text>
                <text x="49" y="80" fill="#585653">IMMEDIATE</text>
                <path d="M97 58h14" stroke="#181715" stroke-width="1.8"/><polygon points="106,53 114,58 106,63" fill="#181715"/>
                <rect x="116" y="12" width="92" height="92" rx="6" fill="#faf1ef" stroke="#9e3b28" stroke-width="1.5"/>
                <text x="162" y="54" font-weight="700" fill="#9e3b28">Timeout?</text>
                <text x="162" y="74" fill="#181715">No receipt</text>
                <path d="M210 58h14" stroke="#9e3b28" stroke-width="1.8"/><polygon points="219,53 227,58 219,63" fill="#9e3b28"/>
                <rect x="229" y="12" width="88" height="92" rx="6" fill="#f8f3e7" stroke="#7d5612" stroke-width="1.5"/>
                <text x="273" y="42" font-weight="700" fill="#7d5612">Hold</text>
                <text x="273" y="62" fill="#181715">Manual</text>
                <text x="273" y="80" fill="#181715">check</text>
              </svg>
            </div>
            <div class="card-kicker">03 &middot; Publishing &amp; Receipts</div>
            <h3>A send times out</h3>
            <p>Check the original request before spending another slot in the daily quota.</p>
          </div>
          <div class="cta-row">
            <a class="primary-link" href="figures/growth-dispatch.archify.html">Explore diagram</a>
            <a class="nav-link" href="figures/drawio/06-spartina-ecosystem-and-growth-engine-v630.svg">Open full SVG</a>
          </div>
        </article>
      </div>
    </section>

    <section id="chapters">
      <div class="section-head">
        <h2>How the checks work</h2>
        <a class="nav-link" href="guide/index.html">Appendix index &rarr;</a>
      </div>
      <div class="appendix-callout">
        <p>What happens when the assistant misses a public answer? The first WeFlow note follows one such search. The six appendices below explain the code behind the examples.</p>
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
        <span class="footer-brand">Zhentong (Tony) Ye &middot; WeFlow</span>
        <div class="footer-links">
          <a class="nav-link" href="{CASE_STUDY_URL}">&larr; Portfolio Case Study</a>
          <a class="nav-link" href="{ENGINEERING_NOTES_URL}">WeFlow notes</a>
          <a class="nav-link" href="{UNIVERSE_URL}">3D Universe &nearr;</a>
          <a class="nav-link" href="{PORTFOLIO_HOME_URL}" target="_top">Portfolio Home</a>
        </div>
      </div>
      <div class="footer-meta">
        <span>WeFlow Harness (Core v{version}) &middot; Apache-2.0 &middot; {escape(PROJECT_NOTICE)}</span>
        <span><a href="SITE-LICENSE.txt">Licenses &amp; Notices</a> &middot; <a href="guide/index.html">Local Appendices</a></span>
      </div>
    </div>
  </footer>

  <script>
    (function () {{
      var PAPER_KEY = "sunlit-paper-variant";
      var paperBtn = document.getElementById("paper-variant-btn");
      var stage = document.getElementById("demo-stage");
      var iframe = document.getElementById("lab-iframe");
      var expandBtn = document.getElementById("expand-lab-btn");
      var collapseBtn = document.getElementById("collapse-lab-btn");
      var openLink = document.getElementById("open-lab");
      var samples = ["chats", "search", "memory", "tools", "send"];

      function syncIframePaper(variant) {{
        if (!iframe) return;
        try {{
          var doc = iframe.contentDocument;
          if (doc && doc.documentElement) {{
            if (variant === "forest") doc.documentElement.setAttribute("data-paper", "forest");
            else doc.documentElement.removeAttribute("data-paper");
          }}
        }} catch (_) {{}}
        try {{
          if (iframe.contentWindow) {{
            iframe.contentWindow.postMessage({{ type: "sunlit-paper-variant", variant: variant }}, window.location.origin);
          }}
        }} catch (_) {{}}
      }}

      function applyPaper(variant) {{
        var norm = variant === "forest" ? "forest" : "klein";
        if (norm === "forest") document.documentElement.setAttribute("data-paper", "forest");
        else document.documentElement.removeAttribute("data-paper");
        if (paperBtn) {{
          paperBtn.setAttribute("aria-pressed", norm === "forest" ? "true" : "false");
          var lbl = paperBtn.querySelector(".paper-swatch-label");
          if (lbl) lbl.textContent = norm === "forest" ? "Klein" : "Forest";
        }}
        syncIframePaper(norm);
      }}

      var initialPaper = "klein";
      try {{
        if (localStorage.getItem(PAPER_KEY) === "forest") initialPaper = "forest";
      }} catch (_) {{}}
      applyPaper(initialPaper);

      if (paperBtn) {{
        paperBtn.addEventListener("click", function () {{
          var next = document.documentElement.getAttribute("data-paper") === "forest" ? "klein" : "forest";
          try {{ localStorage.setItem(PAPER_KEY, next); }} catch (_) {{}}
          applyPaper(next);
        }});
      }}

      window.addEventListener("storage", function (ev) {{
        if (ev.key === PAPER_KEY) applyPaper(ev.newValue === "forest" ? "forest" : "klein");
      }});

      if (!stage || !expandBtn || !collapseBtn) return;

      function applyEmbeddedHeight(h) {{
        if (!iframe || stage.classList.contains("is-expanded")) return;
        var num = Number(h);
        if (Number.isFinite(num) && num >= 200 && num <= 12000) {{
          var target = Math.ceil(num) + "px";
          if (iframe.style.height !== target) iframe.style.height = target;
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
        if (ev.origin !== window.location.origin || ev.source !== iframe.contentWindow) return;
        if (!ev.data) return;
        if (ev.data.type === "weflow-lab-height") {{
          applyEmbeddedHeight(ev.data.height);
        }} else if (ev.data.type === "weflow-lab-stage" && samples.includes(ev.data.key)) {{
          var name = ev.data.key;
          openLink.href = "lab/index.html?stage=" + name + "#stage-switcher";
          openLink.textContent = "Open " + name[0].toUpperCase() + name.slice(1) + " ↗";
        }} else if (ev.data.type === "weflow-lab-escape") {{
          closeExpanded();
        }}
      }});

      if (iframe) {{
        iframe.addEventListener("load", function () {{
          syncIframePaper(document.documentElement.getAttribute("data-paper") === "forest" ? "forest" : "klein");
          measureSameOriginIframe();
          setTimeout(measureSameOriginIframe, 250);
        }});
        window.addEventListener("resize", measureSameOriginIframe);
      }}

      function setExpanded(on) {{
        if (on === stage.classList.contains("is-expanded")) return;
        stage.classList.toggle("is-expanded", on);
        document.body.classList.toggle("demo-scroll-locked", on);
        expandBtn.setAttribute("aria-expanded", String(on));
        stage.setAttribute("role", on ? "dialog" : "group");
        document.querySelectorAll(".site-header, .site-footer, .site-main > :not(#demo), #demo > :not(#demo-stage)")
          .forEach(function (el) {{ el.inert = on; }});
        if (on) {{
          stage.setAttribute("aria-modal", "true");
          collapseBtn.focus();
        }} else {{
          stage.removeAttribute("aria-modal");
          expandBtn.focus();
          setTimeout(measureSameOriginIframe, 60);
        }}
      }}

      function closeExpanded() {{
        if (!stage.classList.contains("is-expanded")) return;
        if (document.fullscreenElement === stage && document.exitFullscreen) {{
          document.exitFullscreen().catch(function () {{ setExpanded(false); }});
        }} else {{
          setExpanded(false);
        }}
      }}

      expandBtn.addEventListener("click", function () {{
        setExpanded(true);
        if (stage.requestFullscreen) {{
          // Browsers without fullscreen permission keep the same in-page dialog.
          stage.requestFullscreen().catch(function () {{}});
        }}
      }});
      collapseBtn.addEventListener("click", closeExpanded);
      document.addEventListener("fullscreenchange", function () {{
        if (!document.fullscreenElement) setExpanded(false);
      }});
      document.addEventListener("keydown", function (ev) {{
        if (ev.key === "Escape" && !ev.defaultPrevented) closeExpanded();
      }});
    }})();
  </script>
</body>
</html>
"""
