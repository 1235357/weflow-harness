"""Build the reconnect view from repeatable calls against independent SQLite desks."""
from __future__ import annotations

import json
from tempfile import TemporaryDirectory

from .team_service import TeamService


def sample_request(now: int, scene: str = "titles") -> dict:
    """Build fresh inputs. The sample never uses wall time or a live conversation."""
    if scene not in ("titles", "date", "wrong_room", "external"):
        raise ValueError("Unknown replay")
    lines = [
        (2100, "Send a preview before the meeting."),
        (300, "Alex joined the group chat."),
        (200, "Ready yet?"),
        (180, "Ready yet?\nQuote assistant's message: Let me check."),
        (120, "Please confirm the title cards."),
        (60, "Please confirm the review date."),
    ]
    return {
        "action": "catch_up", "room": "external" if scene == "external" else "internal",
        "batch_id": "review-1",
        "messages": [dict(message_id=f"M{i}", at=now-age, text=text)
                     for i, (age, text) in enumerate(lines, 1)],
        "answers": [dict(reply_to="M6" if scene == "date" else "M5", status="sent",
                         room="external" if scene == "wrong_room" else "internal", at=now-30)]
    }


def sample_reconnect() -> dict:
    """Collect observed decisions. Reopen both databases before re-submitting."""
    now = 1_800_000_000
    scenes = {}
    for scene in ("titles", "date", "wrong_room", "external"):
        payload = sample_request(now, scene)
        with TemporaryDirectory() as d:
            desk = TeamService(d, clock=lambda: now)
            desk.ingress.record_outbound("demo", "internal", "probe", "Ready yet?", "sent",
                                        updated_at=now-205)
            result = desk.command(payload)
            after = TeamService(d, clock=lambda: now+3600)
            again = after.command(payload)
            cases = after.command({"action": "list"})
            scenes[scene] = {
                "answer": payload["answers"][0], "room": payload["room"],
                "state": result["state"], "anchor": result["anchor_id"],
                "decisions": result["decisions"], "brief": (result["case"] or {}).get("text"),
                "case_id": (result["case"] or {}).get("case_id"),
                "after_id": (again["case"] or {}).get("case_id"),
                "replayed": again["replayed"], "count": len(cases),
            }
    return {"now": now, "messages": sample_request(now)["messages"], "scenes": scenes}


def render_reconnect(template: str, *, hosted=False) -> str:
    trace = json.dumps(sample_reconnect(), ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    if hosted:
        template = template.replace(' nonce="__NONCE__"', '')
    return (template.replace("__TRACE__", trace)
            .replace("__TEAM__", "team.html" if hosted else "/team")
            .replace("__ORIGIN__", "Pages" if hosted else "SQLite"))
