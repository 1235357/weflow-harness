"""Enforce WeFlow Sunlit Paper 2.0 palette, typography, and Portfolio Ecosystem return strip on Archify 3.0.1 HTML outputs."""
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
      --sp-paper: #fafaf8;
      --sp-panel: #fdfdfb;
      --sp-surface: #f3f3ef;
      --sp-ink: #121417;
      --sp-body: #252830;
      --sp-muted: #555b68;
      --sp-line: #d5d5ce;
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
      --bg: #fafaf8;
      --panel: #fdfdfb;
      --surface: #f3f3ef;
      --text: #121417;
      --text-muted: #555b68;
      --arrow-emphasis: #002fa7;
      --panel-border: #d5d5ce;
      --edge-color: #495163;
      --backend-stroke: #002fa7;
      --database-stroke: #155e4a;
      --external-stroke: #7d5612;
      --danger-stroke: #9e3b28;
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
    .sp-ecosystem-bar {
      position: relative;
      z-index: 60;
      margin: 0 -2rem 1.5rem;
      padding: 8px 24px;
      background: var(--sp-panel);
      border-bottom: 1px solid var(--sp-line);
      color: var(--sp-body);
    }
    .sp-ecosystem-bar-inner {
      max-width: 1440px;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px 18px;
    }
    .sp-eco-sig {
      display: inline-flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      font-family: "Newsreader", Georgia, serif;
      font-size: 19px;
      font-weight: 560;
      letter-spacing: -0.02em;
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
      color: var(--sp-accent);
    }
    .sp-eco-sep {
      color: #9e9e96;
      user-select: none;
    }
    .sp-eco-links {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 4px 16px;
    }
    .sp-eco-links a {
      display: inline-flex;
      align-items: center;
      min-height: 44px;
      font-size: 16px;
      font-weight: 520;
      color: var(--sp-body);
      text-decoration: none;
      border-bottom: 2px solid transparent;
      transition: color 140ms var(--sp-ease-out), border-color 140ms var(--sp-ease-out), transform 120ms var(--sp-ease-out);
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
        color: var(--sp-accent);
        border-bottom-color: var(--sp-accent);
      }
    }
    @media (max-width: 720px) {
      .sp-ecosystem-bar {
        margin: 0 -1.25rem 1rem;
        padding: 8px 14px;
      }
      html:not([data-embed="true"]):not([data-present="true"]) .toolbar {
        position: static;
        justify-content: flex-end;
        margin: 0 0 0.75rem;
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
        <a href="https://1235357.github.io/" target="_top">Zhentong (Tony) Ye</a>
        <span class="sp-eco-sep" aria-hidden="true">/</span>
        <a class="sp-eco-lab" href="../index.html">WeFlow-Harness Lab</a>
      </div>
      <div class="sp-eco-links">
        <a href="https://1235357.github.io/projects/weflow-harness.html">&larr; Case Study</a>
        <a href="../lab/index.html">5-Stage Lab</a>
        <a href="../index.html#figures">Architecture</a>
        <a href="https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html">Engineering Notes &nearr;</a>
        <a href="https://1235357.github.io/#universe">3D Universe &nearr;</a>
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
        var media = window.matchMedia('(prefers-color-scheme: light)');
        var keepLight = function () { applyLight(); };
        if (media && media.addEventListener) media.addEventListener('change', keepLight);
        else if (media && media.addListener) media.addListener(keepLight);
      } catch (_) {}

      return { toggle: function () { applyLight(); return 'light'; } };
    })();"""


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
            '  <meta name="theme-color" content="#fafaf8">\n'
        )
        patched = patched.replace('  <meta name="viewport"', meta_block + '  <meta name="viewport"', 1)
    else:
        patched = re.sub(
            r'<meta name="theme-color" content="[^"]*">',
            '<meta name="theme-color" content="#fafaf8">',
            patched,
            count=1,
        )

    if "document.documentElement.setAttribute('data-theme', 'light');" not in patched:
        patched, n_script = re.subn(
            r"  <script>\s*// Resolve the theme before first paint[\s\S]*?  </script>",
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

    # Lock serializeSvg(scale, opts) to always emit light theme (#fafaf8) and expose _testSerializeSvg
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
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#fafaf8');",
        1,
    )
    patched = patched.replace(
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#f7f8fa');",
        "bgRect.setAttribute('fill', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue('--bg').trim()) || '#fafaf8');",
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
    return patched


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
