"""Offline checks for the Linux structured-message boundary."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import sqlite3

import pytest

from weflow.wechat.ingress import Ingress, Message, Room, is_system_notice


TEAM = Room("sample", "blue", "assistant", internal=True, worker_id="editor")
GUEST = Room("sample", "green", "assistant", worker_id="editor")
OTHER = replace(TEAM, account_id="second")
SCOPE = ("sample", "blue")
FIRST = Message(*SCOPE, "first", "member", "Find the reviewed cut.", "assistant")


@pytest.fixture
def inbox(tmp_path):
    return Ingress(tmp_path / "sample.sqlite3", [TEAM, GUEST, OTHER])


def test_replay_survives_reopening_and_acknowledgement(inbox):
    original = inbox.ingest(FIRST)
    assert original.event_id and not original.duplicate
    again = Ingress(inbox.path, [TEAM])
    assert again.ingest(FIRST) == replace(original, duplicate=True)
    [event] = again.pending(*SCOPE)
    assert event.message == FIRST and event.event_id == original.event_id
    assert not inbox.ack("sample", "green", event.event_id)
    assert again.ack(*SCOPE, event.event_id)
    assert not again.ack(*SCOPE, event.event_id)
    assert inbox.ingest(FIRST) == replace(original, duplicate=True)
    assert inbox.pending(*SCOPE) == []
    with closing(sqlite3.connect(inbox.path)) as db:
        assert db.execute("SELECT sender,recipient,body FROM ingress_events").fetchone() == (None, None, None)


@pytest.mark.parametrize("change", [
    {"sender_id": "another"}, {"text": FIRST.text + " "}, {"addressee_id": "editor"}, {"kind": "notice"},
])
def test_conflicting_payload_never_rebinds_a_receipt(inbox, change):
    original = inbox.ingest(FIRST)
    inbox.ack(*SCOPE, original.event_id)
    with pytest.raises(ValueError, match="Conflicting"):
        inbox.ingest(replace(FIRST, **change))
    assert not inbox.pending(*SCOPE)


def test_independent_sources_and_repeated_words(inbox):
    messages = [FIRST, replace(FIRST, account_id="second"), replace(FIRST, room_id="green"),
                replace(FIRST, message_id="second")]
    assert len({inbox.ingest(m).event_id for m in messages}) == 4
    assert [e.message for e in inbox.pending(*SCOPE)] == [FIRST, messages[-1]]
    assert inbox.pending("second", "blue")[0].message == messages[1]
    with pytest.raises(PermissionError):
        inbox.ingest(replace(FIRST, room_id="unregistered"))


def test_concurrent_replay_across_connections(inbox):
    peer = Ingress(inbox.path, [TEAM])
    with ThreadPoolExecutor(max_workers=6) as pool:
        receipts = list(pool.map(lambda store: store.ingest(FIRST), [peer, inbox] * 6))
    assert len({r.event_id for r in receipts}) == 1
    assert Counter(r.duplicate for r in receipts) == {False: 1, True: 11}
    assert len(peer.pending(*SCOPE)) == 1


def test_restart_uses_last_visible_anchor_and_only_the_tail(inbox):
    middle, bottom, earlier, fresh = [replace(FIRST, message_id=i)
                                      for i in ("middle", "bottom", "earlier", "fresh")]
    initial = inbox.observe(*SCOPE, [FIRST, bottom])
    assert initial.anchor_id is None
    assert [r.decision for r in initial.receipts] == ["baseline", "baseline"]
    again = Ingress(inbox.path, [TEAM])
    scan = again.observe(*SCOPE, [earlier, FIRST, middle, bottom, fresh])
    assert scan.anchor_id == "bottom"
    assert [r.message_id for r in scan.receipts if r.event_id] == ["fresh"]
    assert [e.message for e in again.pending(*SCOPE)] == [fresh]
    assert again.observe(*SCOPE, [fresh]).receipts[0].duplicate
    assert inbox.ingest(middle).decision == "baseline"


def test_missing_or_foreign_anchor_is_a_baseline(inbox):
    inbox.ingest(replace(FIRST, account_id="second"))
    inbox.ingest(replace(FIRST, room_id="green"))
    assert inbox.observe(*SCOPE, []).receipts == ()
    scan = inbox.observe(*SCOPE, [FIRST, replace(FIRST, message_id="different")])
    assert scan.anchor_id is None and not inbox.pending(*SCOPE)
    gap = replace(FIRST, message_id="gap")
    assert inbox.observe(*SCOPE, [gap]).anchor_id is None
    new = replace(FIRST, message_id="new")
    assert inbox.observe(*SCOPE, [gap, new]).receipts[-1].event_id


def test_invalid_snapshot_cannot_advance_an_anchor(inbox):
    inbox.observe(*SCOPE, [FIRST])
    fresh = replace(FIRST, message_id="fresh")
    with pytest.raises(ValueError, match="Ambiguous"):
        inbox.observe(*SCOPE, [FIRST, fresh, fresh])
    with pytest.raises(PermissionError):
        inbox.observe(*SCOPE, [FIRST, fresh, replace(FIRST, room_id="green")])
    with pytest.raises(ValueError, match="Conflicting"):
        inbox.observe(*SCOPE, [fresh, replace(FIRST, text="changed")])
    assert inbox.observe(*SCOPE, [fresh]).anchor_id is None
    assert not inbox.pending(*SCOPE)


def test_store_failure_rolls_back_the_entire_snapshot(inbox):
    inbox.observe(*SCOPE, [FIRST])
    rows = [FIRST, replace(FIRST, message_id="next"), replace(FIRST, message_id="last")]
    with closing(sqlite3.connect(inbox.path)) as db:
        db.executescript("""CREATE TRIGGER fault BEFORE INSERT ON ingress_events WHEN NEW.message='last'
                          BEGIN SELECT RAISE(ABORT, 'disk fault'); END;""")
        with pytest.raises(sqlite3.IntegrityError, match="disk fault"):
            inbox.observe(*SCOPE, rows)
        assert not inbox.pending(*SCOPE)
        db.execute("DROP TRIGGER fault")
    assert inbox.observe(*SCOPE, rows).anchor_id == "first"
    assert len(inbox.pending(*SCOPE)) == 2


@pytest.mark.parametrize(("change", "decision"), [
    ({"sender_id": "assistant"}, "echo"),
    ({"sender_id": "sample"}, "echo"),
    ({"sender_id": "editor"}, "echo"),
    ({"addressee_id": "other", "text": "@assistant can you look?"}, "other_recipient"),
    ({"addressee_id": None, "text": "@editor check the clip"}, "unaddressed"),
    ({"room_id": "green", "addressee_id": "editor"}, "worker_denied"),
    ({"kind": "notice", "sender_id": None}, "system_notice"),
])
def test_silent_observations_do_not_enter_the_queue(inbox, change, decision):
    msg = replace(FIRST, **change)
    result = inbox.ingest(msg)
    assert result.decision == decision and result.event_id is None
    assert not inbox.pending(msg.account_id, msg.room_id)
    with closing(sqlite3.connect(inbox.path)) as db:
        assert db.execute("SELECT body FROM ingress_events").fetchone() == (None,)


@pytest.mark.parametrize("text", [
    '"Sample"邀请"Editor"加入了群聊', '成员与群里其他人都不是朋友关系，请注意隐私安全',
    '成员撤回了一条消息', '成员修改群名为演示', '成员拍了拍助手', '群聊已解散',
    'Sample JOINED THE GROUP CHAT', 'Editor invited Member to the group chat',
    'Editor recalled a message', 'Editor changed the group name to Blue', 'Member is not a friend',
])
def test_banners_are_silent_even_with_a_routing_hint(inbox, text):
    assert is_system_notice(text)
    msg = replace(FIRST, text=text)
    assert inbox.ingest(msg).decision == "system_notice"
    with pytest.raises(ValueError, match="system notice"):
        inbox.quote_target(*SCOPE, [msg], message_id=msg.message_id)


def test_recheck_routes_before_returning_pending_work(inbox):
    worker = replace(FIRST, addressee_id="editor")
    accepted = inbox.ingest(worker)
    assert accepted.decision == "worker"
    inbox.ingest(replace(FIRST, message_id="second"))
    restricted = Ingress(inbox.path, [replace(TEAM, internal=False)])
    assert [e.route for e in restricted.pending(*SCOPE, limit=1)] == ["assistant"]
    assert restricted.ingest(worker).duplicate
    assert not restricted.ack(*SCOPE, accepted.event_id)
    assert len(inbox.pending(*SCOPE)) == 2
    with pytest.raises(PermissionError):
        restricted.pending("sample", "green")


def test_exact_quote_binding_without_fallback(inbox):
    second = replace(FIRST, message_id="other")
    rows = [FIRST, second]
    assert inbox.quote_target(*SCOPE, rows, message_id="other", text=FIRST.text) == second
    assert inbox.quote_target(*SCOPE, [FIRST], text=FIRST.text) == FIRST
    with pytest.raises(ValueError, match="Ambiguous"):
        inbox.quote_target(*SCOPE, rows, text=FIRST.text)
    with pytest.raises(ValueError, match="Ambiguous"):
        inbox.quote_target(*SCOPE, [FIRST, FIRST], message_id="first")
    for params in ({}, {"message_id": "missing", "text": FIRST.text},
                   {"message_id": "first", "text": "wrong"}, {"text": "Find"}):
        with pytest.raises(ValueError):
            inbox.quote_target(*SCOPE, [FIRST], **params)
    with pytest.raises(PermissionError):
        inbox.quote_target(*SCOPE, [FIRST, replace(second, room_id="green")], message_id="first")
    inbox.ingest(FIRST)
    with pytest.raises(ValueError, match="Conflicting"):
        inbox.quote_target(*SCOPE, [replace(FIRST, text="changed")], message_id="first")


@pytest.mark.parametrize("change", [
    {"sender_id": "unknown"}, {"sender_id": "member:derived"}, {"message_id": "a11y-content-demo"},
    {"room_id": " blue"}, {"account_id": ""}, {"message_id": "x\n"}, {"sender_id": None},
    {"addressee_id": 4}, {"text": "  "}, {"text": "a" * 65537}, {"kind": "image"},
], ids=["unknown", "local", "fingerprint", "space", "empty", "newline", "absent", "invalid",
        "blank", "too-long", "unsupported"])
def test_invalid_metadata_is_rejected(change):
    with pytest.raises(ValueError):
        replace(FIRST, **change)


def test_room_configuration_requires_explicit_values(tmp_path):
    with pytest.raises(ValueError):
        replace(TEAM, internal="false")
    with pytest.raises(ValueError):
        replace(TEAM, worker_id="assistant")
    with pytest.raises(ValueError):
        Ingress(tmp_path / "bad.sqlite3", [TEAM, TEAM])


def test_unvalidated_input_cannot_open_a_route(inbox):
    with pytest.raises(TypeError):
        inbox.ingest(vars(FIRST))
    with pytest.raises(TypeError):
        inbox.observe(*SCOPE, [vars(FIRST)])
    with pytest.raises(ValueError):
        inbox.pending(*SCOPE, limit=True)


def test_system_notice_can_anchor_without_creating_work(inbox):
    banner = replace(FIRST, sender_id=None, kind="notice", text="Room settings updated.")
    inbox.observe(*SCOPE, [banner])
    reply = replace(FIRST, message_id="follow-up")
    result = Ingress(inbox.path, [TEAM]).observe(*SCOPE, [banner, reply])
    assert result.anchor_id == banner.message_id
    assert [event.message for event in inbox.pending(*SCOPE)] == [reply]
