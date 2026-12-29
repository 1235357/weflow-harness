"""Tests verifying static build manifest, links, light-theme policy, PEP 562 lazy import, and public docs (AC-01, AC-04)."""
from __future__ import annotations

from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import subprocess
import sys

from weflow_site.apply_archify_light_policy import apply_light_policy_to_html
from weflow_site.build_site import build_site, validate_built_site
from weflow_site.sanitization import scan_tier_b

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_public_site_build_manifest_links_light_theme_and_sanitization(tmp_path: Path) -> None:
    """Build --public into isolated tmp_path and assert strict static/link/light/sanitization contracts."""
    out_dir = tmp_path / "dist_public"
    manifest = build_site(out_dir, public_mode=True)

    assert not (out_dir / "lab" / "tests").exists()
    manifest_path = out_dir / "release-manifest.json"
    assert manifest_path.exists()
    loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert "release-manifest.json" not in loaded["files"]
    assert loaded["file_count"] == len(loaded["files"]) == manifest["file_count"]

    for rel, info in loaded["files"].items():
        fp = out_dir / rel
        assert fp.exists(), f"Missing manifest file {rel}"
        data = fp.read_bytes()
        assert len(data) == info["bytes"]
        assert sha256(data).hexdigest() == info["sha256"]

    copied_drawios = sorted((out_dir / "figures" / "drawio").glob("*.drawio"))
    assert len(copied_drawios) == 6

    html_files = sorted(out_dir.rglob("*.html"))
    assert len(html_files) >= 11
    notice = next(line for line in (REPO_ROOT / "LICENSE").read_text(encoding="utf-8").splitlines()
                  if line.startswith("Copyright "))
    assert notice in (out_dir / "SITE-LICENSE.txt").read_text(encoding="utf-8")
    for html_path in html_files:
        raw = html_path.read_text(encoding="utf-8")
        if html_path.parent.name != "figures":
            assert notice in unescape(raw), f"Check joint project credit in {html_path.name}"
        assert '<meta name="color-scheme" content="light">' in raw, f"{html_path.name}: missing light meta"
        assert '<meta name="theme-color" content="#fbfaf8">' in raw, f"{html_path.name}: missing Sunlit Paper 2.0 theme-color"
        assert "https://1235357.github.io/" in raw, f"{html_path.name}: missing Portfolio Ecosystem return link"
        assert "https://1235357.github.io/projects/weflow-harness.html" in raw, f"{html_path.name}: missing Case Study return link"

    lab_html = (out_dir / "lab" / "index.html").read_text(encoding="utf-8")
    assert re.search(r"<head>[\s\S]*?<script src=\"lab-presentation\.js\"></script>[\s\S]*?</head>", lab_html)
    for stage_pill in ("01 Caller Scope", "02 SQL Pre-Filter RAG", "03 Context Ledger", "04 MCP Tool Pruner", "05 Approval Gate"):
        assert stage_pill in lab_html

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert '<iframe id="lab-iframe" src="lab/index.html?embed=1"' in home_html
    assert 'id="open-lab" href="lab/index.html?stage=chats#stage-switcher"' in home_html
    assert 'aria-controls="demo-stage"' in home_html
    assert 'WeFlow <em class="brush-accent">playground' in lab_html
    assert "<select" not in home_html
    assert 'href="team.html"' in home_html
    assert "From a team message to a " in home_html
    assert "v3</b><span>Newest export<small>No review" in home_html
    assert "v2</b><span>Approved<small>sample-02" in home_html
    assert "/tree/self-host-v1.3.9" in home_html
    assert (out_dir / "team.html").is_file()
    assert 'href="reconnect.html"' in (out_dir / "team.html").read_text(encoding="utf8")
    reconnect = (out_dir / "reconnect.html").read_text(encoding="utf8")
    assert 'href="team.html"' in reconnect and "M6" in reconnect
    assert "__TRACE__" not in reconnect and "__NONCE__" not in reconnect
    assert '<em class="brush-accent">reviewed result<svg class="brush-underline"' in home_html
    assert "sunlit-paper-variant" in home_html
    assert "paper-variant-btn" in home_html
    assert "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html" in home_html
    assert "https://1235357.github.io/#universe" in home_html
    assert 'class="stat-strip"' not in home_html

    expected_note_targets = {
        1: "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html",
        2: "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-02-rbac-ledger.html",
        3: "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-02-rbac-ledger.html",
        4: "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-03-mcp-pruner-ast.html",
        5: "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-04-production-ops.html",
        6: "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-05-evidence-and-completion.html",
    }
    exercise_count = 0
    for ch in range(1, 7):
        ch_files = list(out_dir.glob(f"0{ch}-*.html"))
        assert len(ch_files) == 1
        ch_html = ch_files[0].read_text(encoding="utf-8")
        exercise_count += ch_html.count('<details class="exercise-check">')
        assert 'class="notes-bridge"' in ch_html
        assert ch_html.count('class="notes-bridge"') == 1
        assert 'class="chapter-pager" aria-label="Read another appendix"' in ch_html
        assert "Learning goal." not in ch_html
        assert "{#" not in ch_html
        if ch <= 5:
            stage = ("chats", "search", "memory", "tools", "send")[ch - 1]
            assert ch_html.count(f'href="lab/index.html?stage={stage}#stage-switcher"') == 1
        if ch == 3:
            assert 'id="prefix-stable-compaction-calculation-compiler-segment-compactor"' in ch_html
            assert 'class="field-caption" aria-hidden="true">Messages in the chat' in ch_html
        assert "Continue in Engineering Notes" in ch_html
        assert expected_note_targets[ch] in ch_html
        assert 'href="lab/index.html"' in ch_html
        assert "https://1235357.github.io/projects/weflow-harness.html" in ch_html
        assert "学习观" not in ch_html
        assert "`" not in re.search(r'<aside class="article-toc"[\s\S]*?</aside>', ch_html).group(0)
    assert exercise_count == 0

    # Assert Sunlit Paper 2.0 tokens, mobile inset (<= 38px), >=16px floor, >=44px touch targets, and Emil press/motion craft
    style_css = (out_dir / "style.css").read_text(encoding="utf-8")
    assert re.search(r"\.chapter-pager a\.primary-link\s*\{\s*color: var\(--accent-on\)", style_css)
    lab_css = (out_dir / "lab" / "lab.css").read_text(encoding="utf-8")
    for css_text in (style_css, lab_css):
        assert "--paper: #fbfaf8" in css_text
        assert 'html[data-paper="forest"]' in css_text
        assert "h1 em.brush-accent" in css_text
        assert "prefers-color-scheme: dark" not in css_text
        assert "--panel: #fffefa" in css_text
        assert "--ink: #181715" in css_text
        assert "--accent: #002fa7" in css_text
        assert "font-size: 16px" in css_text
        assert "min-height: 44px" in css_text
        assert "scale(0.97)" in css_text
        assert "prefers-reduced-motion: reduce" in css_text
    assert "padding: 14px 0" in style_css
    assert "padding: 10px" in style_css
    assert "border: 0;" in style_css
    assert "align-items: end;" in lab_css

    guide_html = (out_dir / "guide" / "index.html").read_text(encoding="utf-8")
    assert ".svg</code>" not in guide_html

    arch_html = (out_dir / "figures" / "weflow-architecture.archify.html").read_text(encoding="utf-8")
    assert "Manifest Verification Gate" in arch_html
    assert "Frozen SHA-256 + Offline CI" in arch_html
    assert "Eligibility filter" in arch_html
    assert "EGM Manifest Gate" not in arch_html
    assert "0-token CI" not in arch_html
    assert "rsi_eligible gate" not in arch_html

    growth_html = (out_dir / "figures" / "growth-dispatch.archify.html").read_text(encoding="utf-8")
    assert "1. Platform Readiness Stages" in growth_html
    assert "The platform must be ready for this project" in growth_html
    assert "Five workers, two slots" in growth_html
    assert "human signoff" in growth_html
    assert "Manual Check Required" in growth_html
    assert "Without one, it flags the job for review." in growth_html
    assert "timeout without post ID" in growth_html
    assert "missing metrics shown as N/A" in growth_html
    assert "Platform Readiness FSM" not in growth_html
    assert "AMBIGUOUS_MANUAL_CHECK" not in growth_html
    assert "timeout w/o post_id" not in growth_html
    assert "NULL metrics -&gt; N/A" not in growth_html
    assert ">HITL<" not in growth_html

    for fig_name in ("weflow-architecture.archify.html", "growth-dispatch.archify.html"):
        fig_html = (out_dir / "figures" / fig_name).read_text(encoding="utf-8")
        assert ".source-evidence-beacon" in fig_html
        assert "svg [data-source-evidence-beacon]" in fig_html
        assert "Spartina-Technology/weflow-harness" not in fig_html
        assert "https://github.com/1235357/weflow-harness" in fig_html
    for json_name in ("weflow-architecture.archify.json", "growth-dispatch.archify.json"):
        fig_json = (out_dir / "figures" / json_name).read_text(encoding="utf-8")
        assert "Spartina-Technology/weflow-harness" not in fig_json
        assert "https://github.com/1235357/weflow-harness" in fig_json

    assert validate_built_site(out_dir, public_mode=True) == []


def test_archify_reader_matches_source_and_keeps_zoom_separate_from_tools() -> None:
    """Pages copies these files verbatim. Reapplying the adapter must be a no-op."""
    for stem in ("growth-dispatch", "weflow-architecture"):
        viewer = REPO_ROOT / "weflow_site" / "figures" / f"{stem}.archify.html"
        html = viewer.read_text(encoding="utf-8")
        source = json.loads(viewer.with_suffix(".json").read_text(encoding="utf-8"))
        assert html == apply_light_policy_to_html(html)
        title = source["meta"]["title"]
        subtitle = source["meta"]["subtitle"]
        decoded = unescape(html)
        assert f"<h1>{title}</h1>" in decoded
        assert f'<title id="archify-diagram-title">{title}</title>' in decoded
        assert f'<p class="subtitle">{subtitle}</p>' in decoded
        assert f'<desc id="archify-diagram-description">{subtitle}</desc>' in decoded
        for card in source["cards"]:
            assert f'<h3>{card["title"]}</h3>' in decoded
            for item in card["items"]:
                assert f"<li>{item}</li>" in decoded
        header = html.split('<nav class="sp-ecosystem-bar"')[1].split("</nav>", 1)[0]
        assert re.findall(r'<span class="sp-short">([^<]+)</span>', header) == [
            "WeFlow Lab", "Case", "Lab", "Notes", "Map", "Home",
        ]
        assert re.findall(r'href="([^"]+)"', header) == [
            "https://1235357.github.io/", "../index.html",
            "https://1235357.github.io/projects/weflow-harness.html", "../lab/index.html",
            "https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html",
            "https://1235357.github.io/#universe", "https://1235357.github.io/",
        ]
        assert "diagram.setAttribute('data-wide-diagram', 'true')" not in html
        tools, zoom = html.split('<div class="sp-diagram-tools">')[1].split("</div>", 1)
        assert re.findall(r'id="btn-([^"]+)"', tools) == [
            "route-probe", "overview-map", "semantic-lens", "node-finder", "diagram-guide",
        ]
        assert re.findall(r'<button data-view="([^"]+)"', zoom.split("</div>", 1)[0]) == [
            "out", "reset", "in",
        ]


def test_archify_read_only_example_matches_tool_annotations() -> None:
    """Check both the full tool count and the two choices in the phone caption."""
    from weflow.orchestration.context_cache import RoleToolPruner

    root = REPO_ROOT / "weflow_site"
    fixture = json.loads((root / "lab/fixtures/verified-weflow-fixtures.json").read_text(encoding="utf-8"))
    tools = fixture["mcp_tools"]["all"]
    allowed = [t["name"] for t in tools if t["readOnlyHint"]]
    assert (len(tools), len(allowed), len(tools) - len(allowed)) == (34, 11, 23)
    html = (root / "figures/weflow-architecture.archify.html").read_text(encoding="utf-8")
    assert "11 of its 34 tools as read-only" in html and "excludes the other 23" in html
    sample = ["weflow_growth_daily_report", "weflow_wechat_send"]
    assert set(sample) <= {t["name"] for t in tools}
    assert RoleToolPruner.prune(
        "list tools", sample, read_only_tools_only=True, read_only_tools=allowed,
    ) == ["weflow_growth_daily_report"]
    assert RoleToolPruner.prune("list tools", sample, read_only_tools_only=True) == []


def test_readme_and_architecture_docs_sanitized_and_accurate() -> None:
    """Verify public docs pass Tier-B + zero-CJK-private scans and match v6.3.0 baseline metrics."""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    arch_doc = (REPO_ROOT / "weflow_harness_the_grass_agent.md").read_text(encoding="utf-8")

    for label, content in (("README.md", readme), ("weflow_harness_the_grass_agent.md", arch_doc)):
        assert scan_tier_b(content, label=label, forbid_cjk_home=True) == []
        assert "6.3.0" in content
        assert "34" in content
        assert "16" in content
        assert "Zhentong Ye, Yingda Yu & Spartina Technology" in content


def test_fixture_exporter_check_and_pep562_lazy_import() -> None:
    """Verify verified-weflow-fixtures.json --check and fresh-process PEP 562 lazy import guarantees."""
    res_check = subprocess.run(
        [sys.executable, str(REPO_ROOT / "weflow_site" / "export_lab_fixtures.py"), "--check"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_check.returncode == 0, res_check.stderr + "\n" + res_check.stdout

    probe_code = (
        "import json, sys, weflow; "
        "subs = [m for m in sys.modules if m.startswith('weflow.')]; "
        "print(json.dumps({'version': weflow.__version__, 'mod_count': len(sys.modules), 'subs': subs}))"
    )
    res_lazy = subprocess.run(
        [sys.executable, "-c", probe_code],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(res_lazy.stdout.strip())
    assert info["version"] == "6.3.0"
    assert info["subs"] == []
    assert info["mod_count"] < 85
