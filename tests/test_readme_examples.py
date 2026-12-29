"""Keep the bilingual entry points and their editable diagrams usable on GitHub."""
from pathlib import Path
import json
import re
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

from scripts.draw_readme import generate

ROOT = Path(__file__).resolve().parents[1]


def test_both_readmes_open_the_same_release_and_local_files():
    commands = []
    for name in ("README.md", "README.zh-CN.md"):
        page = (ROOT / name).read_text(encoding="utf-8")
        assert "```bash\npython3 -I -B -S examples/team_workflow.py\n```" in page
        assert "Demo cut v2" in page and "awaiting_receipt" in page and "policy_denied" in page
        commands.append(re.search(r"```sh\n(.*?)\n```", page, re.S)[1])
        links = re.findall(r'\]\(([^)]+)\)|(?:src|srcset)="([^"]+)"', page)
        for href, src in links:
            url = urlsplit(href or src)
            if url.scheme or not url.path:
                continue
            path = ROOT / unquote(url.path)
            assert path.is_file() and path.resolve().is_relative_to(ROOT), (name, path)
        assert page.count("<details>") == page.count("</details>")
        stem = "pickup-zh" if ".zh-" in name else "pickup"
        assert f"{stem}-mobile.svg" in page and f"{stem}.svg" in page
    assert commands[0] == commands[1]
    assert re.search(r"git clone --branch self-host-v\d+\.\d+\.\d+\b", commands[0])
    assert "deploy/host.py verify" in commands[0]


def test_install_guides_replay_the_same_request(tmp_path):
    """Read data from the examples without executing shell commands from Markdown."""
    from weflow.orchestration.team_service import TeamService

    scripts = []
    for page, guide in (("README.md", "DEPLOY.md"), ("README.zh-CN.md", "docs/SELF-HOST.zh-CN.md")):
        readme = (ROOT / page).read_text(encoding="utf-8")
        text = (ROOT / guide).read_text(encoding="utf-8")
        assert f"({guide}#first-case)" in readme
        tag = re.search(r"git clone --branch (\S+)", readme)[1]
        assert f"git clone --branch {tag} " in text
        assert "examples/reconnect.py" in text and "deploy/host.py team-check" in text
        first = text.split('<a id="first-case"></a>', 1)[1]
        scripts.append(re.search(r"```sh\n(.*?)\n```", first, re.S)[1])
    assert scripts[0] == scripts[1]
    data, send, retry = scripts[0].splitlines()
    assert send == retry and '"$msg" | python3 -I deploy/host.py team' in send
    msg = json.loads(re.fullmatch(r"msg='(.+)'", data)[1])
    first = TeamService(tmp_path).command(msg)
    after = TeamService(tmp_path)
    again = after.command(msg)
    assert first["state"] == again["state"] == "pending_approval"
    assert first["case_id"] and first["case_id"] == again["case_id"]
    assert len(after.command({"action": "list"})) == 1


def test_calendar_sources_and_previews_agree(tmp_path):
    generate(tmp_path)
    for stem in ("pickup", "pickup-mobile", "pickup-zh", "pickup-zh-mobile"):
        for suffix in (".svg", ".drawio", ".excalidraw"):
            path = tmp_path / (stem + suffix)
            raw = path.read_text(encoding="utf-8")
            assert raw == (ROOT / "docs/figures" / path.name).read_text(encoding="utf-8")
            if suffix == ".excalidraw":
                assert json.loads(raw)["elements"]
            else:
                ET.fromstring(raw)
            if suffix == ".excalidraw":
                labels = [obj.get("text", "") for obj in json.loads(raw)["elements"]]
            elif suffix == ".drawio":
                labels = [elem.get("value", "") for elem in ET.fromstring(raw).iter("mxCell")]
            else:
                labels = [elem.text for elem in ET.fromstring(raw).iter("{http://www.w3.org/2000/svg}text")]
            days = ("周四", "周五") if "-zh" in stem else ("THU", "FRI")
            for value in (*days, "desk-1", "desk-2"):
                assert any(value in label for label in labels)
