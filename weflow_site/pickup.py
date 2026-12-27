"""The browser displays a frozen trace from a fresh, isolated run of the desk."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
import subprocess
import sys

from weflow_site.home_renderer import CASE_STUDY_URL, PORTFOLIO_HOME_URL
from weflow_site.reading_guide import PROJECT_NOTICE


def observe_pickup():
    # The Linux adapter adjusts proxy settings. Keep the build process untouched.
    script = Path(__file__).resolve().parents[1] / "examples" / "pickup_replay.py"
    return json.loads(subprocess.check_output(
        [sys.executable, "-I", "-B", "-S", str(script)], text=True, timeout=30,
    ))


CHOICES = {
    "lookup": ("Look up", "Find the earlier reply",
               "The inbox reads the answer it saved before the notice changed."),
    "fresh": ("Ask once", "Check the current date",
              "A new request searches the updated notice. The customer should come on Friday."),
    "repeat": ("Retry the same ID", "Same question",
               "The inbox recognizes the request and returns the saved reply, even after the file changed."),
    "conflict": ("Reuse the ID", "Change pickup to hours",
                 "That ID already belongs to the pickup question. Ask about hours under a new ID."),
}


def render_pickup(repo_url):
    trace = observe_pickup()
    choices, panels = [], []
    for key, (action, hint, reason) in CHOICES.items():
        row = trace[key]
        uid = escape(row["request_id"])
        state = escape(row["state"])
        code, n = row["status"], row["searches"]
        day = {"- [C1] (pickup.txt): Parcel pickup starts on Thursday.": "Thursday",
               "- [C1] (pickup.txt): Parcel pickup starts on Friday.": "Friday",
               "": "ID conflict"}[row["excerpt"]]
        choices.append(f'<label><input type="radio" name="case" value="{key}"'
                       f'{" checked" if key == "lookup" else ""}>'
                       f'<span><b>{action}</b><small>{hint}</small></span></label>')
        evidence = escape(row["excerpt"].removeprefix("- ")) or "No answer returned."
        panels.append(f"""
        <section data-case="{key}" aria-label="{action}">
          <div class="ticket"><span>{uid}</span><span>{code} {state}</span>
            <span>{n} new {"search" if n == 1 else "searches"}</span></div>
          <h2>{day}</h2>
          <p>{reason}</p>
          <div class="excerpt">{evidence}</div>
        </section>""")
    if trace["first"]["excerpt"] != trace["lookup"]["excerpt"] or trace["first"]["searches"] != 1:
        raise ValueError("The earlier reply could not be recovered")
    repo = escape(repo_url.rstrip("/"), quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="theme-color" content="#fbfaf8">
<title>When is pickup? · WeFlow Harness</title>
<link rel="stylesheet" href="style.css">
<style>{STYLE}</style>
</head>
<body class="pickup">
<header><a href="index.html">← WeFlow Harness</a><a href="{CASE_STUDY_URL}">Case study</a>
<a href="{repo}#readme">GitHub ↗</a></header>
<main>
<p class="tag">Inbox replay &nbsp; / &nbsp; Fictional records</p>
<h1>When is pickup?</h1>
<p class="lead">The depot moved pickup from <strong>Thursday</strong> to <strong>Friday</strong>.
The inbox saved the first reply as <code>desk-1</code>.</p>
<div class="spread">
<fieldset hidden><legend>What do you need?</legend>
<div class="choices">{"".join(choices)}</div></fieldset>
<div id="outcome" aria-live="polite" aria-atomic="true">{"".join(panels)}</div>
</div>
<p class="source">This page replays a local run of the Linux inbox on a sample notice.
<a href="{repo}/blob/main/examples/pickup_replay.py">Run the Python example</a>
or <a href="{repo}/blob/main/docs/DEPLOYMENT-STORY.md#saved-answer">trace the two searches</a>.</p>
</main>
<footer><a href="{PORTFOLIO_HOME_URL}">Tony Ye’s portfolio</a>
<a href="index.html#reply-replay">Next · Did the reply go through? →</a>
<small>{escape(PROJECT_NOTICE)}</small></footer>
<script>{SCRIPT}</script>
</body>
</html>"""


SCRIPT = """
(() => {
  const box = document.querySelector('fieldset');
  const choices = [...box.querySelectorAll('input')];
  const panels = document.querySelectorAll('#outcome section');
  function show() {
    const key = choices.find(input => input.checked).value;
    for (const panel of panels) panel.hidden = panel.dataset.case !== key;
  }
  function restore() {
    const key = new URL(location.href).searchParams.get('case');
    const choice = choices.find(input => input.value === key) || choices[0];
    choice.checked = true;
    show();
  }
  box.addEventListener('change', event => {
    const url = new URL(location.href);
    url.searchParams.set('case', event.target.value);
    history.replaceState(null, '', url);
    show();
  });
  window.addEventListener('pageshow', restore);
  restore();
  box.hidden = false;
})();
"""


STYLE = """
.pickup {width:min(93%,920px);margin:auto;line-height:1.46}
.pickup a {color:var(--accent);text-underline-offset:.21em}
.pickup header,.pickup footer {display:flex;align-items:center;flex-wrap:wrap;gap:12px 22px;padding:19px 0;font-size:16px}
.pickup header {border-bottom:1px solid var(--line-subtle)}
.pickup header a:first-child,.pickup footer a:first-child {margin-right:auto;font-weight:700}
.pickup footer {border-top:1px solid var(--line-subtle)}
.pickup footer small {width:100%;color:var(--muted)}
.pickup .tag,.pickup .ticket {font:600 14px/1.4 var(--font-mono);color:var(--accent)}
.pickup .tag {margin:clamp(24px,5vh,55px) 0 14px}
.pickup h1,.pickup h2 {font:600 clamp(42px,6vw,68px)/1.08 var(--font-display);letter-spacing:-.04em;margin:0}
.pickup .lead {text-wrap:balance;max-width:55ch;font-size:clamp(18px,2.4vw,22px);margin:8px 0 28px}
.pickup code {font-family:var(--font-mono);font-size:.88em}
.pickup .spread {display:flex;gap:24px}
.pickup fieldset {min-width:0;margin:0;padding:0;border:none;flex:0 0 32%}
.pickup legend {position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.pickup .choices {display:grid;gap:8px}
.pickup label {position:relative;display:flex;cursor:pointer}
.pickup input {position:absolute;opacity:0}
.pickup label span {padding:10px 15px;flex:1;background:var(--panel);border:1px solid var(--line-subtle);border-radius:10px}
.pickup label:hover span {border-color:var(--accent)}
.pickup input:focus-visible + span {outline:3px solid var(--accent);outline-offset:2px}
.pickup label small {display:block;font-size:15px;color:var(--muted)}
.pickup input:checked + span {color:var(--accent-deep);background:var(--accent-wash);border-color:var(--accent);box-shadow:inset 4px 0 var(--accent)}
.pickup #outcome {flex:1;min-width:0}
.pickup section {padding:clamp(18px,3vw,34px);min-height:100%;background:var(--panel);border:1px solid var(--line);border-radius:14px}
.pickup fieldset[hidden],.pickup section[hidden] {display:none}
.pickup .ticket {display:flex;gap:7px 16px;flex-wrap:wrap;margin-bottom:30px}
.pickup .ticket span:first-child {margin-right:auto}
.pickup h2 {font-size:clamp(40px,5vw,57px);color:var(--accent)}
.pickup [data-case=fresh] h2 {color:var(--celadon)}
.pickup [data-case=conflict] h2 {color:var(--cinnabar)}
.pickup section p {margin:8px 0 20px;font-size:19px;max-width:46ch}
.pickup .excerpt {font:15px/1.5 var(--font-mono);padding:13px 0 0;border-top:1px dashed var(--line);overflow-wrap:anywhere}
.pickup .source {margin:24px 0 34px;color:var(--muted);max-width:76ch}
@media(max-width:680px){
.pickup {width:91%}
.pickup .spread {display:block}
.pickup .choices {grid-template-columns:1fr 1fr;margin-bottom:12px}
.pickup .lead {margin-bottom:18px}
.pickup header,.pickup footer {font-size:15px;gap:9px;padding:12px 0}
.pickup label span {padding:10px;font-size:16px}
.pickup label small,.pickup .ticket {font-size:14px}
.pickup .ticket {margin-bottom:16px;gap:6px 11px}
.pickup section p {font-size:17px;margin-bottom:12px}
.pickup .excerpt {font-size:14px}
.pickup .source {margin:16px 0 24px;font-size:16px}
}
"""
