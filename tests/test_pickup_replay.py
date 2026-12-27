"""The pickup replay must report calls observed in the real local inbox."""
from html import unescape
import re

from weflow_site import pickup


def test_replay_results_are_from_the_inbox(monkeypatch):
    rows = pickup.observe_pickup()
    assert [
        (k, row["request_id"], row["status"], row["state"], row["searches"])
        for k, row in rows.items()
    ] == [
        ("first", "desk-1", 200, "ready", 1),
        ("lookup", "desk-1", 200, "ready", 0),
        ("repeat", "desk-1", 200, "ready", 0),
        ("conflict", "desk-1", 409, "conflict", 0),
        ("fresh", "desk-2", 200, "ready", 1),
    ]
    assert rows["lookup"] == rows["repeat"]
    assert "Thursday" in rows["lookup"]["excerpt"] == rows["first"]["excerpt"]
    assert rows["conflict"]["excerpt"] == ""
    assert "Friday" in rows["fresh"]["excerpt"]
    monkeypatch.setattr(pickup, "observe_pickup", lambda: rows)
    html = pickup.render_pickup("https://github.com/1235357/weflow-harness")
    panels = dict(re.findall(r'<section data-case="(\w+)"[^>]*>(.*?)</section>', html, re.S))
    assert set(panels) == set(rows) - {"first"} == set(re.findall(r'name="case" value="(\w+)"', html))
    for key, panel in panels.items():
        row = rows[key]
        assert row["request_id"] in panel
        assert f'{row["status"]} {row["state"]}' in panel
        assert f'{row["searches"]} new search' in panel
        snippet = row["excerpt"].removeprefix("- ") or "No answer returned."
        assert snippet in unescape(panel)
    # Test that the counter isn't hard-coded to a saved expectation.
    rows["repeat"]["searches"] = 2
    assert "2 new searches" in pickup.render_pickup("https://example.org")
