"""Public, synthetic recovery cases. No live channel or model is needed."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3
from contextlib import closing

import pytest

from weflow.orchestration.team_service import TeamService


NOW = 1_800_000_000


def row(mid, text, age=10):
    return dict(message_id=mid, at=NOW-age, text=text)


def request(*messages, **fields):
    return dict(dict(action="catch_up", room="internal", batch_id="return-1",
                     messages=list(messages)), **fields)


def answer(mid, **fields):
    return dict(dict(reply_to=mid, room="internal", status="sent", at=NOW-2), **fields)


def run(path, payload, now=NOW):
    return TeamService(path, clock=lambda: now).command(payload)


def test_read_history_once_reopen_after_restart_with_same_case(tmp_path):
    app = TeamService(tmp_path, clock=lambda: NOW)
    app.ingress.record_outbound("demo", "internal", "send-8", "approved earlier", "sent")
    app.ingress.record_outbound("demo", "internal", "send-9", "收到", "sending")
    data = request(row("1", "past its deadline", 1801), row("2", "Sam joined the group chat"),
                   row("3", "approved earlier"), row("4", "thanks"),
                   row("5", "who handles subtitles?"), row("6", "收到\n引用 assistant 的消息：check"),
                   row("7", "Keep the first shot."), answers=[answer("5")])
    result = app.command(data)
    assert result["decisions"] == [
        {"message_id": k, "reason": v} for k, v in zip("1234567", (
            "stale", "system_notice", "outbound_echo_candidate", "chatter",
            "already_answered", "included", "included"))]
    case = result["case"]
    assert case["message_id"] == "7" and result["anchor_id"] == "7"
    assert case["text"] == "收到\n引用 assistant 的消息：check\n\nKeep the first shot."
    assert case["state"] == result["state"] == "pending_approval"
    assert result["replayed"] is False
    replay = run(tmp_path, data, NOW+86400)
    assert replay == dict(result, replayed=True)
    assert app.command(dict(data, batch_id="next"))["state"] == "quiet"
    assert len(app.command({"action":"list"})) == 1
    assert not app.ingress.pending("demo", "internal")
    with closing(sqlite3.connect(tmp_path/"team-events.db")) as db:
        assert not db.execute("select count(*) from ingress_events where body is not null").fetchone()[0]
        assert "shot" not in "\n".join(db.iterdump())


@pytest.mark.parametrize("fields", [
    {"room": "external"}, {"reply_to": "other"}, {"status": "sending"},
    {"status": "partial"}, {"at": NOW-11}, {"at": NOW-10}])
def test_require_later_same_room_sent_target(tmp_path, fields):
    result = run(tmp_path, request(row("a", "Please trim the intro"), answers=[answer("a", **fields)]))
    assert result["state"] == "pending_approval"


def test_only_the_answer_target_is_excluded_even_with_same_prefix(tmp_path):
    data = request(row("a", "Please trim the intro by 5s", 1800),
                   row("b", "Please trim the intro by 7s"), answers=[answer("b")])
    result = run(tmp_path, data)
    assert result["case"]["text"] == "Please trim the intro by 5s"
    assert result["anchor_id"] == "a"
    other = run(tmp_path, dict(data, room="external"))
    assert other["state"] == "quiet" and other["case"] is other["anchor_id"] is None
    assert {r["reason"] for r in other["decisions"]} == {"worker_denied"}


def test_replay_between_commits_and_overlap(tmp_path, monkeypatch):
    data = request(row("a", "first"), row("b", "second"))
    app = TeamService(tmp_path, clock=lambda: NOW)
    def crash(*args, **kwargs):
        raise RuntimeError("after intake")
    monkeypatch.setattr(app.ledger, "apply", crash)
    with pytest.raises(RuntimeError, match="after intake"):
        app.command(data)
    assert app.command({"action":"list"}) == []
    result = run(tmp_path, data)
    assert result["replayed"] and result["case"]["text"] == "first\n\nsecond"
    more = request(row("b", "second"), row("c", "third"), batch_id="next")
    assert run(tmp_path, more)["case"]["text"] == "third"
    duplicate = run(tmp_path, dict(action="receive", room="internal", message_id="c", text="third"))
    assert duplicate["state"] == "withheld"
    assert len(app.command({"action":"list"})) == 2


def test_conflicts_roll_back_all_rows_and_avoid_storing_a_partial_plan(tmp_path):
    data = request(row("b", "existing"))
    run(tmp_path, data)
    with pytest.raises(ValueError):
        run(tmp_path, dict(data, answers=[answer("b")]))
    with pytest.raises(ValueError):
        run(tmp_path, request(row("a", "valid"), row("b", "changed"), batch_id="next"))
    next_one = run(tmp_path, request(row("a", "valid"), row("b", "existing"), batch_id="next"))
    assert next_one["case"]["text"] == "valid"
    assert next_one["decisions"][1]["reason"] == "already_seen"


@pytest.mark.parametrize("data", [
    request(), request(row("a", "old"), row("b", "earlier", 15)),
    request(*(row(str(n), "too many") for n in range(31))),
    request(row("1", "a"), row("1", "a")), request(row("1", "future", -1)),
    request(row("a", "x" * 4090), row("b", "12345")),
    request(row("a", "x"), role="owner"), request(row("a", "x"), room=[]),
    request(dict(row("a", "x"), sender="editor")), request(row("a", "x"), answers=[{}]),
    request(row("a", "x"), answers=[answer("a", status="maybe")]),
    request(row("a", "x"), answers=[answer("a", at=NOW+1)]),
    request(row("a", "x"), batch_id=" "), request(row("a", "x", False), answers=None),
    request(dict(row("a", "x"), at=True)), request(dict(row("a", "x"), at=10**500)),
])
def test_reject_ambiguous_or_oversize_input_without_poisoning_next_read(tmp_path, data):
    with pytest.raises(ValueError):
        run(tmp_path, data)
    assert run(tmp_path, request(row("a", "valid")))["state"] == "pending_approval"


def test_simultaneous_retries_produce_one_case(tmp_path):
    app = TeamService(tmp_path, clock=lambda: NOW)
    data = request(row("a", "A"), row("b", "B"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(app.command, [data]*12))
    assert sum(not r["replayed"] for r in results) == 1
    assert len({r["case"]["case_id"] for r in results}) == 1
    assert len(app.command({"action":"list"})) == 1
