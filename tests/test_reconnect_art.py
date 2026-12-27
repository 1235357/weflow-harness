"""Every published diagram should reflect the same observed decisions as the demo."""
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts.draw_reconnect import generate, draw
from weflow.orchestration.reconnect_trace import sample_reconnect


def test_regeneration_and_source_consistency(tmp_path):
    generate(tmp_path)
    paths = list(tmp_path.iterdir())
    assert len(paths) == 12
    for path in paths:
        assert path.read_bytes() == (Path(__file__).resolve().parents[1]/"docs"/"figures"/path.name).read_bytes()
    for path in tmp_path.glob("*.svg"):
        svg = ET.parse(path)
        edit = json.loads(path.with_suffix(".excalidraw").read_text(encoding="utf8"))
        drawio = ET.parse(path.with_suffix(".drawio"))
        assert [n.text for n in svg.findall(".//{*}text")] == [
            n["text"] for n in edit["elements"] if n["type"] == "text"] == [
            n.get("value") for n in drawio.findall(".//mxCell") if n.get("value")]
        assert len(svg.findall(".//{*}text")) > 30
        assert svg.find("{*}desc").text.count("(1)") == 3
        assert svg.find("{*}desc").text.count("(0)") == 1


def test_underlines_come_from_the_replay():
    trace = sample_reconnect()
    def marks():
        return sum(shape[0]=="line" for shape in draw(trace, True, False).shapes)
    count = marks()
    assert count == 7
    trace["scenes"]["titles"]["decisions"][-1]["reason"] = "stale"
    assert marks() == count - 1
