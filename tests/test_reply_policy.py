"""Local classifier doubles, structured snapshots and no desktop interaction."""
from dataclasses import replace
import socket

import pytest

from weflow.wechat.ingress import Ingress, Message, Room
from weflow.wechat.reply_policy import Editor, ReplyPolicy, Response


SCOPE = ("demo", "blue")
ROOM = Room(*SCOPE, "assistant", internal=True, worker_id="worker")
EXTERNAL = Room("demo", "green", "assistant", worker_id="worker")
ASK = Message(*SCOPE, "review", "member", "Which cut was reviewed?")
EDITOR = Editor(*SCOPE, "window", ready=True, menu_open=False, owner_active=False, draft_present=False)
YES = Response(200, '{"join":true}')
NO = Response(200, {"join": False})


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise AssertionError("Unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    return Ingress(tmp_path / "messages.sqlite3", [ROOM, EXTERNAL])


def configured(inbox, first=YES, second=NO):
    calls = []

    def classifier(label, response):
        def run(text):
            calls.append((label, text))
            if isinstance(response, Exception):
                raise response
            return response
        return run

    policy = ReplyPolicy(inbox, primary=classifier("primary", first), fallback=classifier("fallback", second),
                         autonomous={SCOPE: ["storyboard"]})
    return policy, calls


@pytest.mark.parametrize(("failure", "reason"), [
    (TimeoutError("private diagnostic"), "timeout"),
    (ConnectionError("private diagnostic"), "connection_error"),
    (Response(503), "server_error"),
])
def test_failover_on_transient_failure_only(inbox, failure, reason):
    policy, calls = configured(inbox, failure, YES)
    result = policy.evaluate(ASK, inbox.ingest(ASK))
    assert result.join and result.attempts == (reason, "approved")
    assert calls == [("primary", ASK.text), ("fallback", ASK.text)]
    assert "private diagnostic" not in repr(result)
    assert inbox.pending(*SCOPE) == []  # an opinion creates no work


@pytest.mark.parametrize(("first", "expected"), [
    (NO, "declined"), (YES, "approved"), (Response(302), "http_rejected"),
    (Response(401), "http_rejected"), (Response(429), "http_rejected"),
    (Response(200, '{}'), "invalid_response"), (Response(200, '{"join":1}'), "invalid_response"),
    (Response(200, '{"join":"true"}'), "invalid_response"),
    (Response(200, '{"join":false,"join":true}'), "invalid_response"),
    (Response(200, 'not JSON'), "invalid_response"), (True, "invalid_response"),
    (RuntimeError("internal error"), "adapter_error"),
])
def test_rejection_malformed_output_or_adapter_bug_never_prompts_again(inbox, first, expected):
    policy, calls = configured(inbox, first, YES)
    decision = policy.evaluate(ASK, inbox.ingest(ASK))
    assert decision.attempts == (expected,) and decision.join is (expected == "approved")
    assert len(calls) == 1


@pytest.mark.parametrize("second", [TimeoutError(), Response(500), NO, Response(200, None)])
def test_no_third_attempt(inbox, second):
    policy, calls = configured(inbox, TimeoutError(), second)
    result = policy.evaluate(ASK, inbox.ingest(ASK))
    assert not result.join and len(result.attempts) == len(calls) == 2


@pytest.mark.parametrize(("changes", "reason"), [
    ({"text": "Member joined the group chat", "addressee_id": "assistant"}, "system_notice"),
    ({"kind": "notice", "sender_id": None, "text": "Changes?"}, "system_notice"),
    ({"text": "成员撤回了一条消息"}, "system_notice"),
    ({"sender_id": "assistant"}, "echo"), ({"addressee_id": "someone"}, "other_recipient"),
    ({"addressee_id": "worker"}, "worker"),
    ({"room_id": "green", "addressee_id": "worker"}, "worker_denied"),
    ({"room_id": "green", "text": "Worker, check the storyboard?"}, "autonomous_disabled"),
    ({"text": "👌👌👌👌?"}, "noise"), ({"text": "ok?"}, "noise"),
    ({"text": "Thanks for sharing."}, "no_signal"),
])
def test_do_not_classify_or_quote_silent_turns(inbox, changes, reason):
    policy, calls = configured(inbox)
    msg = replace(ASK, **changes)
    result = policy.evaluate(msg, inbox.ingest(msg))
    assert not result.join and result.reason == reason
    assert policy.plan_quote(result, [msg], EDITOR).mode == "blocked"
    assert calls == []


def test_opt_in_requires_internal_room_and_configured_primary(inbox):
    with pytest.raises(PermissionError):
        ReplyPolicy(inbox, autonomous={("demo", "green"): ["review"]})
    with pytest.raises(ValueError):
        ReplyPolicy(inbox, autonomous={SCOPE: [""]})
    result = ReplyPolicy(inbox, autonomous={SCOPE: []}).evaluate(ASK, inbox.ingest(ASK))
    assert not result.join and result.reason == "unavailable"


def test_forwarded_observation_and_replay_never_activate_a_classifier(inbox):
    policy, calls = configured(inbox)
    baseline = inbox.observe(*SCOPE, [ASK]).receipts[0]
    assert policy.evaluate(ASK, baseline).reason == "baseline"
    new = replace(ASK, message_id="next")
    receipt = inbox.observe(*SCOPE, [ASK, new]).receipts[-1]
    assert policy.evaluate(new, receipt, forwarded=True).reason == "forwarded"
    assert policy.evaluate(new, inbox.ingest(new)).reason == "duplicate"
    with pytest.raises(ValueError):
        policy.evaluate(new, baseline)
    with pytest.raises(ValueError):
        policy.evaluate(replace(new, text="Changed?"), receipt)
    assert calls == []


def test_cannot_inherit_a_decision_after_policy_change(inbox):
    msg = replace(ASK, addressee_id="assistant")
    receipt = inbox.ingest(msg)
    old = ReplyPolicy(inbox).evaluate(msg, receipt)
    restricted = ReplyPolicy(Ingress(inbox.path, [replace(ROOM, assistant_id="new")]))
    assert restricted.evaluate(msg, receipt).reason == "route_changed"
    assert restricted.plan_quote(old, [msg], EDITOR).mode == "blocked"


def test_topic_filter_bounds_classifier_input(inbox):
    policy, calls = configured(inbox)
    msg = replace(ASK, text="Storyboard " + "frame " * 200)
    result = policy.evaluate(msg, inbox.ingest(msg))
    assert result.join and calls == [("primary", msg.text[:500])]
    assert policy.plan_quote(result, [msg], EDITOR).target == msg


@pytest.mark.parametrize(("text", "count", "mode"), [
    ("Look at the cut.", 0, "plain"), ("Look at the cut.", 1, "quote"),
    ("Please quote this.", 0, "quote"), ("请引用这一条", 0, "quote"),
    ("See https://example.invalid/cut", 0, "quote"), ("[Image]", 2, "plain"),
    ("[语音]", 2, "plain"), ("!", 1, "plain"),
])
def test_only_first_segment_of_a_group_reply_may_quote(inbox, text, count, mode):
    policy, calls = configured(inbox)
    msg = replace(ASK, text=text, addressee_id="assistant")
    result = policy.evaluate(msg, inbox.ingest(msg))
    assert result.join and result.reason == "addressed" and not calls
    plan = policy.plan_quote(result, [msg], EDITOR, intervening_count=count)
    assert plan.mode == mode
    assert policy.plan_quote(result, [msg], EDITOR, intervening_count=count, segment_index=1).mode == "plain"
    with pytest.raises(ValueError):
        policy.plan_quote(result, [msg], EDITOR, segment_index=-1)


def test_visible_bubble_must_be_unique_and_unchanged(inbox):
    policy, _ = configured(inbox)
    result = policy.evaluate(ASK, inbox.ingest(ASK))
    same_words = replace(ASK, message_id="different")
    for rows in ([], [ASK, ASK], [same_words], [replace(ASK, text="other")],
                 [ASK, replace(same_words, room_id="green")]):
        assert policy.plan_quote(result, rows, EDITOR).mode == "blocked"
    assert policy.plan_quote(result, [ASK, same_words], EDITOR).target == ASK


@pytest.mark.parametrize("change", [
    {"account_id": "other"}, {"room_id": "green"}, {"window_id": ""}, {"menu_open": True},
    {"draft_present": True}, {"owner_active": True}, {"ready": False}, {"ready": 1},
])
def test_unsafe_editor_blocks_before_and_after_quote_selection(inbox, change):
    policy, _ = configured(inbox)
    result = policy.evaluate(ASK, inbox.ingest(ASK))
    unsafe = replace(EDITOR, **change)
    assert policy.plan_quote(result, [ASK], unsafe).mode == "blocked"
    plan = policy.plan_quote(result, [ASK], EDITOR)
    assert not plan.preview_matches(replace(unsafe, preview_id=ASK.message_id))


def test_existing_preview_is_preserved_and_wrong_window_cannot_confirm(inbox):
    policy, _ = configured(inbox)
    result = policy.evaluate(ASK, inbox.ingest(ASK))
    preview = replace(EDITOR, preview_id=ASK.message_id)
    assert policy.plan_quote(result, [ASK], preview).mode == "blocked"
    plan = policy.plan_quote(result, [ASK], EDITOR)
    assert plan.mode == "quote" and plan.preview_matches(preview)
    assert not plan.preview_matches(EDITOR)
    assert not plan.preview_matches(replace(preview, preview_id="another"))
    assert not plan.preview_matches(replace(preview, window_id="other"))
