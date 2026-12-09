"""Enforce WeFlow unified light palette & Manrope typography on Archify 3.0.1 HTML outputs."""
from __future__ import annotations

from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SITE_LIGHT_POLICY_CSS = """  <style id="site-light-policy">
    :root { color-scheme: light; }
    [data-theme="light"],
    [data-preset="classic"][data-theme="light"],
    [data-preset="signal-flow"][data-theme="light"],
    [data-preset="blueprint"][data-theme="light"],
    [data-preset="editorial"][data-theme="light"] {
      --bg: #f7f8fa;
      --panel: #ffffff;
      --text: #172033;
      --text-muted: #46536b;
      --arrow-emphasis: #234ccf;
      --panel-border: #d8dfeb;
    }
    #btn-theme,
    [data-format="svg-dark"],
    .diagram-guide-shortcuts span:nth-child(2) {
      display: none !important;
    }
  </style>"""

SITE_FIGURE_TYPOGRAPHY_CSS = """  <style id="site-figure-typography">
    @font-face {
      font-family: Manrope;
      src: url('../assets/typography/Manrope-Variable.ttf') format('truetype');
      font-style: normal;
      font-weight: 200 800;
      font-display: swap;
    }
    body,
    html[data-preset] h1,
    html[data-preset] .card h3 {
      font-family: Manrope, 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', 'Segoe UI', sans-serif;
    }
    .card { overflow-wrap: anywhere; }
  </style>"""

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
    """Patch Archify 3.0.1 HTML output to enforce light theme, light SVG exports, and Manrope."""
    patched = re.sub(
        r'(<html\b[^>]*\bdata-theme=)["\']dark["\']',
        r'\1"light"',
        html,
        count=1,
    )

    meta_block = (
        '  <meta name="color-scheme" content="light">\n'
        '  <meta name="theme-color" content="#f7f8fa">\n'
    )
    if '<meta name="color-scheme"' not in patched:
        patched = patched.replace('  <meta name="viewport"', meta_block + '  <meta name="viewport"', 1)

    patched, n_script = re.subn(
        r"  <script>\s*// Resolve the theme before first paint[\s\S]*?  </script>",
        FIRST_PAINT_SCRIPT,
        patched,
        count=1,
    )
    if n_script != 1:
        raise ValueError("Could not locate Archify first-paint theme script block")

    if 'id="site-light-policy"' not in patched:
        patched = patched.replace("</head>", f"{SITE_LIGHT_POLICY_CSS}\n{SITE_FIGURE_TYPOGRAPHY_CSS}\n</head>", 1)

    patched, n_theme = re.subn(
        r"    Archify\.theme = \(function \(\) \{[\s\S]*?\n    \}\)\(\);",
        lambda _m: ARCHIFY_THEME_LIGHT_IIFE,
        patched,
        count=1,
    )
    if n_theme != 1:
        raise ValueError("Could not locate Archify.theme IIFE")

    # Lock serializeSvg(scale, opts) to always emit light theme (#f7f8fa) and expose _testSerializeSvg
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
        'bgRect.setAttribute(\'fill\', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue(\'--bg\').trim()) || \'#ffffff\');',
        'bgRect.setAttribute(\'fill\', (resolvedTheme ? resolvedTheme.background : computed.getPropertyValue(\'--bg\').trim()) || \'#f7f8fa\');',
        1,
    )
    # Remove prefers-color-scheme dark/light block inside serializeSvg autoTheme dead branch so static scan stays clean
    patched = patched.replace(
        'if (autoTheme) {',
        'if (false) {',
        1,
    )
    patched = patched.replace(
        '"@media (prefers-color-scheme: light) { :root, svg { " + lightTheme.vars + " } }\\n" +',
        '"/* light locked */"',
        1,
    )

    # Expose serializeSvg safely on Archify namespace for Node vm testing
    if "      Archify.exportMenu = {" not in patched:
        raise ValueError("Could not locate Archify.exportMenu assignment")
    patched = patched.replace(
        "      Archify.exportMenu = {",
        "      Archify._testSerializeSvg = serializeSvg;\n      Archify.exportMenu = {",
        1,
    )
    assert "id=\"site-light-policy\"" in patched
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
    print(f"Patched light Archify HTML -> {out}")
