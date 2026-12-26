"""Adapt Archify 3.0.1 to WeFlow's typography, navigation and phone reader."""
from __future__ import annotations

from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SITE_LIGHT_POLICY_CSS = """  <style id="site-light-policy">
    :root {
      color-scheme: light;
      --sp-paper: #fbfaf8;
      --sp-panel: #fffefa;
      --sp-surface: #f5f4f1;
      --sp-ink: #181715;
      --sp-body: #2b2926;
      --sp-muted: #585653;
      --sp-line: #c7c4c0;
      --sp-accent: #002fa7;
      --sp-accent-deep: #001f75;
      --sp-accent-wash: #ebf0fc;
      --sp-cinnabar: #9e3b28;
      --sp-celadon: #155e4a;
      --sp-brass: #7d5612;
      --sp-graphite: #495163;
      --sp-ease-out: cubic-bezier(0.23, 1, 0.32, 1);
    }
    [data-theme="light"],
    [data-preset="classic"][data-theme="light"],
    [data-preset="signal-flow"][data-theme="light"],
    [data-preset="blueprint"][data-theme="light"],
    [data-preset="editorial"][data-theme="light"] {
      --bg: #fbfaf8;
      --panel: #fffefa;
      --surface: #f5f4f1;
      --text: #181715;
      --text-muted: #585653;
      --arrow-emphasis: #002fa7;
      --panel-border: #c7c4c0;
      --edge-color: #495163;
      --backend-stroke: #002fa7;
      --database-stroke: #155e4a;
      --external-stroke: #7d5612;
      --danger-stroke: #9e3b28;
    }
    html[data-paper="forest"],
    html[data-paper="forest"][data-theme="light"],
    html[data-paper="forest"][data-preset="classic"][data-theme="light"],
    html[data-paper="forest"][data-preset="signal-flow"][data-theme="light"],
    html[data-paper="forest"][data-preset="blueprint"][data-theme="light"],
    html[data-paper="forest"][data-preset="editorial"][data-theme="light"] {
      color-scheme: light;
      --sheet: #f8f9f5;
      --paper: #f8f9f5;
      --elevated: #ffffff;
      --sp-paper: #f8f9f5;
      --sp-panel: #ffffff;
      --sp-surface: #f3f6f0;
      --sp-ink: #18261d;
      --sp-body: #223529;
      --sp-muted: #5b6d62;
      --sp-line: #dce3da;
      --sp-accent: #1d3b2a;
      --sp-accent-deep: #13281c;
      --sp-accent-wash: #e8efe6;
      --bg: #f8f9f5;
      --panel: #ffffff;
      --surface: #f3f6f0;
      --text: #18261d;
      --text-muted: #5b6d62;
      --arrow-emphasis: #1d3b2a;
      --panel-border: #dce3da;
      --backend-stroke: #1d3b2a;
    }
    #btn-theme,
    [data-format="svg-dark"],
    .diagram-guide-shortcuts span:nth-child(2),
    .source-evidence-beacon,
    svg [data-source-evidence-beacon] {
      display: none !important;
    }
    html[data-embed="true"] .sp-ecosystem-bar,
    html[data-present="true"] .sp-ecosystem-bar {
      display: none !important;
    }
    html:not([data-embed="true"]):not([data-present="true"]) body {
      padding-top: 0;
    }
    html:not([data-embed="true"]):not([data-present="true"]) .toolbar {
      top: calc(var(--archify-page-top, 2rem) + 3.75rem);
    }
    html, body {
      overflow-x: clip;
    }
    .sp-ecosystem-bar {
      position: relative;
      z-index: 60;
      margin: 0 -2rem 1.5rem;
      padding: 0.52rem clamp(0.9rem, 2.4vw, 3rem);
      background: var(--sp-paper);
      border-bottom: 1px solid var(--sp-line);
      color: var(--sp-body);
    }
    .sp-ecosystem-bar-inner {
      max-width: 100rem;
      min-height: 3.9rem;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.45rem 1.25rem;
    }
    .sp-eco-sig {
      display: inline-flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.45rem;
      font-family: "Newsreader", Georgia, serif;
      font-size: clamp(1.08rem, 1.45vw, 1.32rem);
      font-weight: 560;
      letter-spacing: -0.035em;
      color: var(--sp-ink);
    }
    .sp-eco-sig a {
      display: inline-flex;
      align-items: center;
      min-height: 44px;
      color: var(--sp-ink);
      text-decoration: none;
    }
    .sp-eco-sig .sp-eco-lab {
      color: var(--sp-ink);
    }
    .sp-eco-sep {
      color: #aba9a4;
      user-select: none;
    }
    .sp-eco-links {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.2rem clamp(0.65rem, 1.5vw, 1.55rem);
    }
    .sp-eco-links a {
      display: inline-flex;
      align-items: center;
      min-height: 44px;
      font-size: 0.94rem;
      font-weight: 530;
      color: var(--sp-muted);
      text-decoration: none;
      white-space: nowrap;
      border-bottom: 0;
      transition: color 140ms var(--sp-ease-out), transform 120ms var(--sp-ease-out);
    }
    .sp-eco-links a:last-of-type {
      color: var(--sp-accent);
      font-weight: 560;
    }
    .paper-variant-btn {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      min-height: 40px;
      padding: 0 0.72rem;
      border-radius: 999px;
      border: 1px solid var(--sp-line);
      background: var(--sp-panel);
      color: var(--sp-muted);
      font-family: "Atkinson Hyperlegible Mono", ui-monospace, monospace;
      font-size: 0.82rem;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      transition: border-color 140ms var(--sp-ease-out), color 140ms var(--sp-ease-out), background-color 140ms var(--sp-ease-out), transform 120ms var(--sp-ease-out);
    }
    .paper-variant-btn .paper-swatch-dot {
      width: 0.62rem;
      height: 0.62rem;
      border-radius: 50%;
      background: #1d3b2a;
      box-shadow: inset 0 0 0 1px rgba(24, 23, 21, 0.16);
      flex-shrink: 0;
    }
    html[data-paper="forest"] .paper-variant-btn .paper-swatch-dot {
      background: #002fa7;
    }
    .sp-eco-links a:active,
    .sp-eco-sig a:active {
      transform: scale(0.97);
    }
    @media (hover: hover) and (pointer: fine) {
      .sp-eco-sig a:hover {
        color: var(--sp-accent);
        text-decoration: underline;
        text-underline-offset: 0.22em;
      }
      .sp-eco-links a:hover {
        color: var(--sp-ink);
        text-decoration: underline;
        text-underline-offset: 0.21em;
      }
    }
    .sp-diagram-tools { display: contents; }
    .sp-short { display: none; }
    @media (max-width: 720px) {
      .sp-ecosystem-bar {
        margin: 0 -1rem 0.5rem;
        padding: 0 0.5rem;
      }
      .sp-ecosystem-bar-inner {
        display: grid;
        grid-template-columns: minmax(0, 1fr);
        gap: 0;
      }
      .sp-long { display: none; }
      .sp-short { display: inline; }
      .sp-eco-sig {
        font-size: clamp(0.96rem, 4.8vw, 1.12rem);
        justify-content: center;
        gap: 0 0.45rem;
      }
      .sp-eco-links {
        display: grid;
        grid-template-columns: repeat(5, minmax(44px, 1fr)) auto;
        gap: 0;
      }
      .sp-eco-links a {
        justify-content: center;
        font-size: 0.875rem;
      }
      .sp-eco-links .paper-variant-btn { min-height: 44px; padding-inline: 0.5rem; }
      html:not([data-embed="true"]):not([data-present="true"]) .toolbar {
        position: static;
        justify-content: flex-end;
        margin: 0 0 0.5rem;
      }
      html:not([data-present="true"]) .header { margin-bottom: 0.75rem; }
      html:not([data-present="true"]) .header-row { min-height: 0; gap: 0.5rem; }
      html:not([data-present="true"]) .pulse-dot { margin-top: 0.4rem; }
      html:not([data-present="true"]) .subtitle { font-size: 0.9375rem; line-height: 1.35; }
    }
    @media (max-width: 359px) {
      .sp-eco-links .paper-variant-btn { width: 44px; padding: 0; justify-content: center; }
      .paper-variant-btn .paper-swatch-label { display: none; }
      .paper-variant-btn .paper-swatch-dot { width: 1rem; height: 1rem; }
    }
    @media screen and (max-width: 720px) {
      html:not([data-embed="true"]) .toolbar :is(#btn-present, #btn-preset, #btn-export) {
        min-width: 44px;
        min-height: 44px;
      }
      html:not([data-embed="true"]) .diagram-container,
      html[data-present="true"]:not([data-embed="true"]) .diagram-container {
        --sp-target: max(44px, 2.75rem);
        /* Two rows, gap and borders, dock padding and clearance on both sides. */
        --sp-dock-space: calc(2 * var(--sp-target) + 4px + 1.5rem);
        padding: 0.5rem 0.5rem var(--sp-dock-space);
        overflow: clip;
      }
      html[data-present="true"]:not([data-embed="true"]) .diagram-container > svg {
        height: auto;
        max-height: 100%;
      }
      /* The SVG camera owns panning. Leave page scrolling and pinch zoom
         available at overview, and keep the controls outside that gesture. */
      .diagram-container.is-pannable > svg { touch-action: pinch-zoom; }
      html:not([data-embed="true"]) .diagram-nav {
        display: grid;
        grid-template-columns: minmax(44px, 1fr) minmax(5.75rem, 1fr) minmax(44px, 1fr);
        inset: auto 0.5rem 0.5rem;
        max-width: none;
        gap: 2px 0;
        overflow: visible;
      }
      .sp-diagram-tools {
        grid-column: 1 / -1;
        display: grid;
        grid-auto-flow: column;
        grid-auto-columns: minmax(44px, 1fr);
      }
      .diagram-nav :is(#btn-route-probe, #btn-overview-map, #btn-semantic-lens, #btn-node-finder, [data-view]) {
        justify-content: center;
        height: var(--sp-target);
        min-width: 44px;
        margin: 0;
        padding-inline: 0.125rem;
        gap: 0.2rem;
      }
      .diagram-nav #btn-node-finder::before { display: none; }
      .diagram-nav .diagram-nav-icon { width: 1.125rem; height: 1.125rem; }
      .diagram-nav .diagram-nav-detail {
        padding-inline-end: 0.375rem;
        margin-inline-end: 0.1875rem;
        border-inline-end: 1px solid var(--sp-line);
        font-size: 0.6875rem;
        color: var(--sp-muted);
        letter-spacing: 0.03em;
      }
      .diagram-nav .diagram-nav-percent { font-size: 0.875rem; }
      .diagram-nav button:focus-visible { outline-offset: -2px; }
      .diagram-container :is(.route-probe:not([data-route-dock="top"]), .semantic-lens, .overview-map-feedback) {
        bottom: var(--sp-dock-space);
      }
      .diagram-container :is(.route-probe, .semantic-lens, .focus-chip) {
        max-height: calc(100% - var(--sp-dock-space) - 0.5rem);
        overflow-y: auto;
      }
      /* Keep the diagram and controls in their original positions while
         the picker, route or node details expand in their own row below. */
      html:not([data-present="true"]):not([data-embed="true"]) .diagram-container {
        display: grid;
        grid-template-columns: minmax(0, 1fr);
        row-gap: 0.5rem;
        padding-bottom: 0.5rem;
      }
      html:not([data-present="true"]):not([data-embed="true"]) .diagram-nav {
        position: static;
        grid-row: 2;
      }
      html:not([data-present="true"]):not([data-embed="true"]) .diagram-container
        > :is(.route-probe, .node-finder, .semantic-lens, .focus-chip) {
        position: static;
        width: 100%;
        max-height: min(22rem, 52dvh);
        min-width: 0;
      }
      html:not([data-present="true"]):not([data-embed="true"]) .diagram-container > .route-probe {
        max-height: none;
      }
      .route-probe[data-finder-open="true"] { display: none; }
      .route-probe-head { grid-template-columns: minmax(0, 1fr); gap: 0.375rem; padding: 0.5rem; }
      .route-probe-eyebrow { display: none; }
      .route-probe-title, .node-finder-result :is(strong, small) {
        overflow: visible;
        white-space: normal;
        overflow-wrap: anywhere;
        text-overflow: clip;
      }
      .route-probe-title { font-size: 1rem; line-height: 1.2; margin: 0; }
      .route-probe-actions { display: grid; grid-template-columns: 1.4fr 1fr; gap: 0.375rem; }
      .route-probe-actions button, .route-journey-controls button {
        min-height: var(--sp-target);
        min-width: 44px;
        padding-inline: 0.15rem;
        font-size: 0.875rem;
        font-weight: 600;
        background: var(--sp-surface);
        border: 1px solid var(--sp-line);
      }
      .route-probe-actions button:first-child, .route-probe-copy-link {
        background: var(--sp-accent-wash);
      }
      /* The target prompt already names the chosen start. Keep the full
         interactive node list when both ends are known. */
      .route-probe[data-state="target"] .route-probe-path { display: none; }
      .route-probe-path { position: relative; padding: 0.25rem 0.5rem; }
      .route-probe .route-probe-node, .route-probe button.route-probe-node {
        min-height: var(--sp-target) !important;
        min-width: 44px;
        max-width: calc(50% - 0.75rem);
        font-size: 0.8125rem;
        line-height: 1.15;
        white-space: normal;
        overflow-wrap: anywhere;
        text-overflow: clip;
        border-radius: 0.5rem;
      }
      .route-probe-status, .node-finder-status { font-size: 0.8125rem; line-height: 1.25; padding: 0.375rem 0.5rem; }
      .route-journey-controls { grid-template-columns: 44px minmax(0, 1fr) 44px minmax(0, 1.2fr); }
      .route-journey-controls button { font-size: 0.8125rem; }
      #route-journey-play-icon { display: none; }
      .node-finder-head { gap: 0.25rem; padding: 0.125rem 0.375rem 0.125rem 0.625rem; }
      .node-finder-head strong {
        font-size: 0.9375rem;
        letter-spacing: 0;
        text-transform: none;
        overflow-wrap: anywhere;
      }
      .node-finder-close { width: 44px; height: 44px; flex: none; font-size: 1.375rem; }
      .node-finder-search { grid-template-columns: minmax(0, 1fr); padding: 0 0.5rem; }
      .node-finder-search :is(span, kbd) { display: none; }
      .node-finder-input { min-height: 44px; font-size: 1rem; }
      /* Only the list scrolls. Each button grows with its wrapped text
         instead of sharing a fixed grid height with the other results. */
      .node-finder-results { display: block; }
      .node-finder-result {
        height: auto;
        min-height: var(--sp-target);
        grid-template-rows: max-content max-content;
        gap: 0.125rem 0.25rem;
        padding: 0.5rem;
      }
      .node-finder-result strong { font-size: 0.875rem; }
      .node-finder-result small { font-size: 0.75rem; line-height: 1.25; color: var(--sp-muted); }
      .node-finder[data-context^="route-"] .node-finder-result em {
        font-size: 0.6875rem;
        text-transform: none;
        letter-spacing: 0;
      }
    }
    @media (prefers-reduced-motion: reduce) {
      .sp-eco-links a,
      .sp-eco-sig a {
        transition-duration: 0.01ms !important;
      }
      .sp-eco-links a:active,
      .sp-eco-sig a:active {
        transform: none !important;
      }
    }
  </style>"""

SITE_FIGURE_TYPOGRAPHY_CSS = """  <style id="site-figure-typography">
    @font-face {
      font-family: "Newsreader";
      src: url('../assets/typography/newsreader-normal.woff2') format('woff2');
      font-style: normal;
      font-weight: 200 800;
      font-display: swap;
    }
    @font-face {
      font-family: "Newsreader";
      src: url('../assets/typography/newsreader-italic.woff2') format('woff2');
      font-style: italic;
      font-weight: 200 800;
      font-display: swap;
    }
    @font-face {
      font-family: "Atkinson Hyperlegible Next";
      src: url('../assets/typography/AtkinsonHyperlegibleNext-Variable.woff2') format('woff2');
      font-style: normal;
      font-weight: 200 800;
      font-display: swap;
    }
    @font-face {
      font-family: "Atkinson Hyperlegible Mono";
      src: url('../assets/typography/AtkinsonHyperlegibleMono-Variable.woff2') format('woff2');
      font-style: normal;
      font-weight: 200 800;
      font-display: swap;
    }
    @font-face {
      font-family: Manrope;
      src: url('../assets/typography/Manrope-Variable.ttf') format('truetype');
      font-style: normal;
      font-weight: 200 800;
      font-display: swap;
    }
    body,
    html[data-preset] .card h3 {
      font-family: "Atkinson Hyperlegible Next", Manrope, 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', 'Segoe UI', sans-serif;
    }
    html[data-preset] h1 {
      font-family: "Newsreader", Georgia, serif;
      letter-spacing: -0.02em;
    }
    .card { overflow-wrap: anywhere; }
  </style>"""

SP_ECOSYSTEM_BAR_HTML = """  <nav class="sp-ecosystem-bar" aria-label="Portfolio ecosystem return navigation">
    <div class="sp-ecosystem-bar-inner">
      <div class="sp-eco-sig">
        <a href="https://1235357.github.io/" target="_top" title="Portfolio home">Zhentong (Tony) Ye</a>
        <span class="sp-eco-sep" aria-hidden="true">/</span>
        <a class="sp-eco-lab" href="../index.html" title="WeFlow overview"><span class="sp-long">WeFlow-Harness Lab</span><span class="sp-short">WeFlow Lab</span></a>
      </div>
      <div class="sp-eco-links">
        <a href="https://1235357.github.io/projects/weflow-harness.html" title="WeFlow case study"><span class="sp-long">&larr; Case Study</span><span class="sp-short">Case</span></a>
        <a href="../lab/index.html" title="Open the five-stage lab"><span class="sp-long">5-Stage Lab</span><span class="sp-short">Lab</span></a>
        <a href="https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html" title="Engineering Notes"><span class="sp-long">Engineering Notes &nearr;</span><span class="sp-short">Notes</span></a>
        <a href="https://1235357.github.io/#universe" title="3D project map"><span class="sp-long">3D Universe &nearr;</span><span class="sp-short">Map</span></a>
        <a href="https://1235357.github.io/" target="_top" title="Portfolio home"><span class="sp-long">Portfolio &rarr;</span><span class="sp-short">Home</span></a>
        <button type="button" class="paper-variant-btn" id="paper-variant-btn" aria-label="Switch paper ink between Sunlit Klein and Forest Ink" aria-pressed="false" title="Paper ink: Sunlit · Klein / Forest"><span class="paper-swatch-dot" aria-hidden="true"></span><span class="paper-swatch-label">Forest</span></button>
      </div>
    </div>
  </nav>"""

FIRST_PAINT_SCRIPT = """  <script>
    (function () {
      try {
        var params = new URLSearchParams(window.location.search);
        if (params.get('embed') === '1') {
          document.documentElement.setAttribute('data-embed', 'true');
        }
        if (params.get('present') === '1') {
          document.documentElement.setAttribute('data-present', 'true');
        }
        if (typeof localStorage !== 'undefined' && localStorage.getItem('sunlit-paper-variant') === 'forest') {
          document.documentElement.setAttribute('data-paper', 'forest');
        }
      } catch (_) {}
      document.documentElement.setAttribute('data-theme', 'light');
    })();
  </script>"""

ARCHIFY_THEME_LIGHT_IIFE = """    Archify.theme = (function () {
      var html = document.documentElement;
      var btn = document.getElementById('btn-theme');
      var label = document.getElementById('theme-label');

      function applyLight() {
        html.setAttribute('data-theme', 'light');
        if (label) label.textContent = typeof viewerText === 'function' ? viewerText('viewer.theme.light') : 'Light';
        if (btn) {
          btn.hidden = true;
          btn.disabled = true;
          btn.setAttribute('tabindex', '-1');
          btn.setAttribute('aria-hidden', 'true');
          btn.setAttribute('aria-pressed', 'true');
        }
      }

      applyLight();
      try {
        var PAPER_KEY = 'sunlit-paper-variant';
        var pBtn = document.getElementById('paper-variant-btn');
        function applyPaper(v) {
          var isForest = v === 'forest';
          if (isForest) html.setAttribute('data-paper', 'forest');
          else html.removeAttribute('data-paper');
          if (pBtn) {
            pBtn.setAttribute('aria-pressed', isForest ? 'true' : 'false');
            var lbl = pBtn.querySelector('.paper-swatch-label');
            if (lbl) lbl.textContent = isForest ? 'Klein' : 'Forest';
          }
        }
        if (typeof localStorage !== 'undefined') {
          applyPaper(localStorage.getItem(PAPER_KEY) === 'forest' ? 'forest' : 'klein');
        }
        if (pBtn) {
          pBtn.addEventListener('click', function () {
            var next = html.getAttribute('data-paper') === 'forest' ? 'klein' : 'forest';
            try { if (typeof localStorage !== 'undefined') localStorage.setItem(PAPER_KEY, next); } catch (_) {}
            applyPaper(next);
          });
        }
        window.addEventListener('storage', function (ev) {
          if (ev.key === PAPER_KEY) applyPaper(ev.newValue === 'forest' ? 'forest' : 'klein');
        });
      } catch (_) {}
      try {
        var media = window.matchMedia('(prefers-color-scheme: light)');
        var keepLight = function () { applyLight(); };
        if (media && media.addEventListener) media.addEventListener('change', keepLight);
        else if (media && media.addListener) media.addListener(keepLight);
      } catch (_) {}

      return { toggle: function () { applyLight(); return 'light'; } };
    })();"""


PHONE_CAMERA = """      function zoomLimit() {
        // At 320px, full-size labels need more than the desktop 3x ceiling.
        return window.innerWidth <= 720 ? 6 : 3;
      }
      function zoomStep(direction) {
        var coarse = window.innerWidth <= 720 && (state.scale > 2 || (state.scale === 2 && direction > 0));
        zoom(state.scale + direction * (coarse ? 0.5 : 0.25));
      }
      // Keep node and dialog arrow keys intact. Pan from the zoom buttons.
      container.querySelector('.diagram-nav').addEventListener('keydown', function (event) {
        if (state.scale <= 1 || !event.target.hasAttribute('data-view') ||
            event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
        var dx = event.key === 'ArrowLeft' ? 1 : event.key === 'ArrowRight' ? -1 : 0;
        var dy = event.key === 'ArrowUp' ? 1 : event.key === 'ArrowDown' ? -1 : 0;
        if (!dx && !dy) return;
        event.preventDefault();
        interruptCamera();
        state.x += dx * svg.clientWidth / 4;
        state.y += dy * svg.clientHeight / 4;
        apply();
      });"""


def _fit_diagram_reader(html: str) -> str:
    """Adapt the existing camera and buttons without duplicating their event handlers."""
    html = re.sub(r"<title>([^<]+[?]) Diagram</title>", r"<title>\1 · WeFlow Lab</title>", html, count=1)
    if 'class="sp-diagram-tools"' not in html:
        # Keep the built-in order for Tab. MAP joins the tools row only while
        # zoomed or requested, so the zoom row never moves off-screen.
        first = html.index('        <button id="btn-route-probe"')
        end = html.index('        <button data-view="out"', first)
        tools = ''.join('  ' + line for line in html[first:end].splitlines(keepends=True))
        html = html[:first] + '        <div class="sp-diagram-tools">\n' + tools + '        </div>\n' + html[end:]

    # The Archify wide flag forces a 720px minimum and a separate scroll
    # camera that ignores zoom. Keep its shape metadata and use the fitted
    # camera, including for radar navigation and presentation mode.
    changes = (
        ("Click where the path starts", "Where does the path start?"),
        ("Next, pick the end. Only nodes you can reach will light up.", "Pick a node or use Find start."),
        ("Where does the path from {label} end?", "Where can you go from {label}?"),
        ("{count} reachable node is highlighted. Click it.", "Select the highlighted destination."),
        ("{count} reachable nodes are highlighted. Click one.", "Choose one of {count} highlighted destinations."),
        ("Choose route start", "Choose a starting point"),
        ("Search route sources", "Search starting points"),
        ("Destination from {label}", "Destinations from {label}"),
        ("Search reachable destinations", "Search destinations"),
        ("requestAnimationFrame(function () { input.focus(); });",
         "requestAnimationFrame(function () {\n"
         "          if (panel.hidden) return;\n"
         "          input.focus();\n"
         "          if (window.innerWidth <= 720) panel.scrollIntoView({ block: 'nearest' });\n"
         "        });"),
        ("diagram.setAttribute('data-wide-diagram', 'true');",
         "// Fit the full diagram at 100%. The SVG camera handles zoom and pan."),
        ("      function clamp() {\n        var width = svg.clientWidth || 1;",
         PHONE_CAMERA + "\n      function clamp() {\n        state.scale = Math.min(zoomLimit(), state.scale);\n"
         "        var width = svg.clientWidth || 1;"),
        ("inBtn.disabled = state.scale >= 3;", "inBtn.disabled = state.scale >= zoomLimit();"),
        ("Math.min(3, Math.round(next * 4) / 4)", "Math.min(zoomLimit(), Math.round(next * 4) / 4)"),
        ("Math.min(3, Number.isFinite(requestedScale)", "Math.min(zoomLimit(), Number.isFinite(requestedScale)"),
        ("zoom(state.scale + 0.25);", "zoomStep(1);"),
        ("zoom(state.scale - 0.25);", "zoomStep(-1);"),
        ("resetBtn.setAttribute('aria-label', viewerText('viewer.nav.camera', { hint: detailHint }));",
         "resetBtn.setAttribute('aria-label', percent + '. ' + viewerText('viewer.nav.camera', { hint: detailHint }));"),
    )
    for old, new in changes:
        if old not in html and new not in html:
            raise ValueError(f"Archify reader changed, check the phone adaptation at {old!r}")
        html = html.replace(old, new)
    return html


def apply_light_policy_to_html(html: str) -> str:
    """Idempotently patch Archify 3.0.1 HTML output for Sunlit Paper 2.0 light policy and ecosystem return bar."""
    patched = re.sub(
        r'(<html\b[^>]*\bdata-theme=)["\']dark["\']',
        r'\1"light"',
        html,
        count=1,
    )

    if '<meta name="color-scheme"' not in patched:
        meta_block = (
            '  <meta name="color-scheme" content="light">\n'
            '  <meta name="theme-color" content="#fbfaf8">\n'
        )
        patched = patched.replace('  <meta name="viewport"', meta_block + '  <meta name="viewport"', 1)
    else:
        patched = re.sub(
            r'<meta name="theme-color" content="[^"]*">',
            '<meta name="theme-color" content="#fbfaf8">',
            patched,
            count=1,
        )

    if "sunlit-paper-variant" not in patched:
        patched, n_script = re.subn(
            r"  <script>\s*(?:// Resolve the theme before first paint|\(function \(\) \{\s*try \{\s*var params = new URLSearchParams)[\s\S]*?  </script>",
            FIRST_PAINT_SCRIPT,
            patched,
            count=1,
        )
        if n_script != 1:
            raise ValueError("Could not locate Archify first-paint theme script block")

    if 'id="site-light-policy"' in patched:
        patched, n_policy = re.subn(
            r'  <style id="site-light-policy">[\s\S]*?</style>',
            lambda _m: SITE_LIGHT_POLICY_CSS,
            patched,
            count=1,
        )
        if n_policy != 1:
            raise ValueError("Could not replace existing site-light-policy style block")
    else:
        patched = patched.replace("</head>", f"{SITE_LIGHT_POLICY_CSS}\n</head>", 1)

    if 'id="site-figure-typography"' in patched:
        patched, n_typo = re.subn(
            r'  <style id="site-figure-typography">[\s\S]*?</style>',
            lambda _m: SITE_FIGURE_TYPOGRAPHY_CSS,
            patched,
            count=1,
        )
        if n_typo != 1:
            raise ValueError("Could not replace existing site-figure-typography style block")
    else:
        patched = patched.replace("</head>", f"{SITE_FIGURE_TYPOGRAPHY_CSS}\n</head>", 1)

    if 'class="sp-ecosystem-bar"' in patched:
        patched, n_bar = re.subn(
            r'  <nav class="sp-ecosystem-bar"[\s\S]*?</nav>',
            lambda _m: SP_ECOSYSTEM_BAR_HTML,
            patched,
            count=1,
        )
        if n_bar != 1:
            raise ValueError("Could not replace existing sp-ecosystem-bar nav")
    else:
        patched, n_body = re.subn(
            r"<body>",
            lambda _m: f"<body>\n{SP_ECOSYSTEM_BAR_HTML}",
            patched,
            count=1,
        )
        if n_body != 1:
            raise ValueError("Could not locate <body> tag to insert sp-ecosystem-bar")

    patched, n_theme = re.subn(
        r"    Archify\.theme = \(function \(\) \{[\s\S]*?\n    \}\)\(\);",
        lambda _m: ARCHIFY_THEME_LIGHT_IIFE,
        patched,
        count=1,
    )
    if n_theme != 1:
        raise ValueError("Could not locate Archify.theme IIFE")

    # Lock serializeSvg(scale, opts) to always emit light theme (#fbfaf8) and expose _testSerializeSvg
    patched = patched.replace(
        "var requestedTheme = opts.theme || (opts.autoTheme === true ? 'auto' : null);",
        "opts = Object.assign({}, opts || {}, { theme: 'light', autoTheme: false });\n"
        "        var requestedTheme = 'light';",
        1,
    )
    patched = patched.replace(
        "var lockedTheme = requestedTheme || document.documentElement.getAttribute('data-theme') || 'dark';",
        "var lockedTheme = 'light';",
        1,
    )
    patched = patched.replace(
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#ffffff');",
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#fbfaf8');",
        1,
    )
    patched = patched.replace(
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#f7f8fa');",
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#fbfaf8');",
        1,
    )
    patched = patched.replace(
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#fafaf8');",
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#fbfaf8');",
        1,
    )
    patched = patched.replace("if (autoTheme) {", "if (false) {", 1)
    patched = patched.replace(
        '"@media (prefers-color-scheme: light) { :root, svg { " + lightTheme.vars + " } }\\n" +',
        '"/* light locked */"',
        1,
    )

    if "Archify._testSerializeSvg = serializeSvg;" not in patched:
        if "      Archify.exportMenu = {" not in patched:
            raise ValueError("Could not locate Archify.exportMenu assignment")
        patched = patched.replace(
            "      Archify.exportMenu = {",
            "      Archify._testSerializeSvg = serializeSvg;\n      Archify.exportMenu = {",
            1,
        )

    assert 'id="site-light-policy"' in patched
    assert 'class="sp-ecosystem-bar"' in patched
    assert "Archify._testSerializeSvg = serializeSvg" in patched
    assert "@media (prefers-color-scheme: light)" not in patched

    # Neutralize 't'/'T' theme toggle in guide & global keydown handler
    patched = patched.replace(
        "if (action === 'theme') return Archify.theme.toggle();",
        "if (action === 'theme') return false;",
        1,
    )
    patched = patched.replace(
        "} else if (e.key === 't' || e.key === 'T') {\n        e.preventDefault();\n        Archify.theme.toggle();",
        "} else if (e.key === 't' || e.key === 'T') {\n        return;",
        1,
    )
    return _fit_diagram_reader(patched)


def patch_archify_file(src_html: Path, dst_html: Path) -> Path:
    raw = src_html.read_text(encoding="utf-8")
    out = apply_light_policy_to_html(raw)
    dst_html.parent.mkdir(parents=True, exist_ok=True)
    with dst_html.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(out)
    return dst_html


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python apply_archify_light_policy.py <src_html> <dst_html>")
        raise SystemExit(2)
    out = patch_archify_file(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"Patched Sunlit Paper 2.0 light Archify HTML -> {out}")
