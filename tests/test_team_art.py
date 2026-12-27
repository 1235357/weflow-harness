"""Keep the two message directions and editable sources intact at both sizes."""
from itertools import combinations
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

import pytest

from scripts.draw_team import generate


FIGURES = Path(__file__).resolve().parents[1] / "docs" / "figures"
STEMS = ("team", "team-mobile", "team-zh", "team-zh-mobile")
SVG = "{http://www.w3.org/2000/svg}"


def test_regenerate_team_figure_set(tmp_path):
    generate(tmp_path)
    for stem in STEMS:
        for ext in ("svg", "drawio", "excalidraw"):
            name = f"{stem}.{ext}"
            assert (tmp_path / name).read_bytes() == (FIGURES / name).read_bytes(), name


@pytest.mark.parametrize("stem", STEMS)
def test_team_art_labels_and_positions(stem):
    svg = ET.parse(FIGURES / f"{stem}.svg").getroot()
    drawing = ET.parse(FIGURES / f"{stem}.drawio")
    scene = json.loads((FIGURES / f"{stem}.excalidraw").read_bytes())
    chinese = "-zh" in stem
    assert svg.get("lang") == ("zh-CN" if chinese else "en")
    assert svg.get("role") == "img"
    assert "Forge" in svg.findtext(SVG + "title")
    assert "Grass" in svg.findtext(SVG + "desc")
    assert not scene["files"]
    assert all(node.tag in {SVG + tag for tag in ("title", "desc", "rect", "circle", "path", "text")}
               for node in svg)

    # No flattened image: every line of text must also be an editable label.
    labels = [node.text for node in svg.iter(SVG + "text")]
    assert labels == [cell.get("value") for cell in drawing.iter("mxCell") if cell.get("value")]
    assert labels == [item["text"] for item in scene["elements"] if item["type"] == "text"]
    caption = ("" if chinese else " ").join(labels)
    expected = (("虚构示例", "微信群", "示例剪辑 v2。", "暂无记录", "权限", "复核", "发送回执", "谁读过") if chinese else
                ("Fictional example", "WeChat", "Find the last verified cut.", "Demo cut v2.", "No review",
                 "group access", "approved", "review", "send receipts", "who read it"))
    for phrase in ("Grass", "Forge", "v1", "sample-01", "v2", "sample-02", "v3", *expected):
        assert phrase in caption

    width, height = int(svg.get("width")), int(svg.get("height"))
    assert width == (360 if "mobile" in stem else 940)
    boxes = []
    for obj in scene["elements"]:
        if obj["type"] == "text":
            x, y = obj["x"], obj["y"]
            assert obj["fontSize"] >= 17
            assert 0 <= x < x+obj["width"] <= width
            assert 0 <= y < y+obj["height"] <= height
            boxes.append((x, y, x+obj["width"], y+obj["height"]))
    for a, b in combinations(boxes, 2):
        assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_team_example_matches_the_figure():
    from weflow.orchestration.team_workflow import replay

    case = replay()
    labels = " ".join(node.text for node in ET.parse(FIGURES / "team.svg").iter(SVG + "text"))
    assert case["internal"]["text"] in labels
    assert case["internal"]["body"] in labels
    assert case["follow_up"]["text"] in labels
    assert case["follow_up"]["state"] == "pending_approval"
    assert case["follow_up"]["parent_id"] == case["internal"]["case_id"]
    for cut in case["catalog"]:
        version, reference = cut["version"], cut["review"]
        if reference:
            assert case["reviews"][reference] == {"version": version, "accepted": True}
            assert f"v{version} {reference} Approved" in labels
        else:
            assert f"v{version} No review" in labels


@pytest.mark.parametrize("stem", STEMS)
def test_request_and_reply_arrows(stem):
    # An exported line can point back while its SVG arrowhead still points out.
    svg = ET.parse(FIGURES / f"{stem}.svg")
    edges = []
    for line in svg.iter(SVG + "path"):
        path = line.get("d")
        if "m" not in path:
            continue
        x, y, dx, dy, ax, ay, bx, by, cx, cy = map(int, re.findall(r"-?\d+", path))
        assert (ax + bx, ay + by) == (0, 0)  # tip lands on the end of the shaft
        assert ax*dx + ay*dy < 0 and cx*dx + cy*dy < 0
        edges.append((x, y, x+dx, y+dy))
    assert len(edges) == 4
    axis = 1 if "mobile" in stem else 0
    assert [e[axis+2] > e[axis] for e in edges] == [True, False, True, False]

    drawing = ET.parse(FIGURES / f"{stem}.drawio")
    drawio_edges = [tuple(int(p.get(k)) for p in cell.iter("mxPoint") for k in ("x", "y"))
                    for cell in drawing.iter("mxCell") if "endArrow=open" in cell.get("style", "")]
    scene = json.loads((FIGURES / f"{stem}.excalidraw").read_bytes())
    excalidraw_edges = [(s["x"], s["y"], s["x"]+s["points"][-1][0], s["y"]+s["points"][-1][1])
                        for s in scene["elements"] if s["type"] == "arrow" and s["endArrowhead"]]
    assert edges == drawio_edges == excalidraw_edges
