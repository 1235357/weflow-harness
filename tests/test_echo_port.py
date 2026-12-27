"""In-memory fixtures and temporary local files. No real chat or desktop."""
from contextlib import closing
from dataclasses import replace
import sqlite3

import pytest

from weflow.wechat.echo import EchoIngress, normalize_echo_body
from weflow.wechat.ingress import Message, Room
from weflow.wechat.reply_policy import ReplyPolicy, Response


SCOPE = ("demo", "blue")
ROOMS = [Room(*SCOPE, "assistant", internal=True), Room("demo", "green", "assistant"),
         Room("second", "blue", "assistant")]
BODY = "The last reviewed version has the original soundtrack."


def msg(number, text=None):
    return Message(*SCOPE, f"m{number}", "member", text or f"Question {number}?", "assistant")


@pytest.fixture
def gateway(tmp_path):
    return EchoIngress(tmp_path / "local.sqlite3", ROOMS, clock=lambda: 10000)


@pytest.mark.parametrize("tail", [
    "", "\nQuote Member's message: Original?", "\nQuote Editor’s message：Did it work?",
    "\n引用 审阅者 的消息：需要修改吗？", "\r\n  Quote Member message: old\nextra",
])
def test_exact_and_quoted_echo_survive_restart(gateway, tail):
    gateway.record_outbound(*SCOPE, "direct", BODY, "sending")
    assert gateway.is_recent_outbound_echo(*SCOPE, BODY + tail)
    gateway.record_outbound(*SCOPE, "direct", BODY, "sent")
    fresh = EchoIngress(gateway.path, ROOMS, clock=lambda: 10100)
    assert fresh.is_recent_outbound_echo(*SCOPE, BODY + tail)
    assert fresh.ingest(msg(1, BODY + tail)).decision == "outbound_echo_candidate"
    assert fresh.pending(*SCOPE) == []


def test_a_person_quoting_the_same_text_still_has_a_turn(gateway):
    gateway.record_outbound(*SCOPE, "direct", BODY, "sent")
    text = "Can we shorten the opening?\nQuote Assistant's message: " + BODY
    assert not gateway.is_recent_outbound_echo(*SCOPE, text)
    gateway.observe(*SCOPE, [msg(1)])
    scan = gateway.observe(*SCOPE, [msg(1), msg(2, BODY), msg(3, text)])
    assert scan.receipts[1].decision == "outbound_echo_candidate"
    assert [row.message for row in gateway.pending(*SCOPE)] == [msg(3, text)]
    assert gateway.ingest(msg(2, BODY)).duplicate


def test_normalized_case_and_truncation(gateway):
    gateway.record_outbound(*SCOPE, "sample", "Ready for review", "sent")
    assert gateway.is_recent_outbound_echo(*SCOPE, "READY\u2005for\u00a0review")
    assert normalize_echo_body("A BC...More") == normalize_echo_body("abc…更多") == "abc"
    assert not gateway.is_recent_outbound_echo(*SCOPE, "Ready...More")
    gateway.record_outbound(*SCOPE, "tiny", "A", "sent")
    assert not gateway.is_recent_outbound_echo(*SCOPE, "A")


@pytest.mark.parametrize(("length", "suffix", "match"), [
    (23, "", False), (24, "...More", True), (26, "…更多", True), (27, "b", False),
    (28, "different ending", True), (30, "", True),
])
def test_shared_prefix_thresholds(gateway, length, suffix, match):
    gateway.record_outbound(*SCOPE, "sample", "a" * 35, "sent")
    assert gateway.is_recent_outbound_echo(*SCOPE, "a" * length + suffix) is match


def test_shorter_outbound_can_also_match_a_merged_bubble(gateway):
    gateway.record_outbound(*SCOPE, "sample", "a" * 24, "sent")
    assert gateway.is_recent_outbound_echo(*SCOPE, "a" * 24 + "another message")


@pytest.mark.parametrize("state", ["unknown", "failed", "dry_run"])
def test_inactive_outbound_rows_are_ignored(gateway, state):
    gateway.record_outbound(*SCOPE, "out", BODY, state)
    assert not gateway.is_recent_outbound_echo(*SCOPE, BODY)


@pytest.mark.parametrize("state", ["queued", "sending", "sent", "partial"])
def test_active_outbound_and_return_glyph_echo_suppressed_without_swallowing_human_quote(gateway, state):
    multi = "First paragraph ready.\n\nSecond paragraph confirmed."
    gateway.record_outbound(*SCOPE, "q1", multi, state)
    echo_with_return_glyph = (
        multi.replace("\n\n", "\u23ce\u23ce").replace(" ", "\u2005")
        + "\u23ceQuote Assistant's message: Earlier turn"
    )
    assert gateway.is_recent_outbound_echo(*SCOPE, echo_with_return_glyph)
    # Human short and full replies quoting the assistant must never be swallowed
    assert not gateway.is_recent_outbound_echo(*SCOPE, "OK\u23ceQuote Assistant's message: " + multi)
    assert not gateway.is_recent_outbound_echo(
        *SCOPE, "Looks good, please archive this version.\nQuote Assistant's message: " + multi
    )


def test_identity_scope_and_age(gateway):
    gateway.record_outbound(*SCOPE, "direct", BODY, "sent", updated_at=2800)
    assert gateway.is_recent_outbound_echo(*SCOPE, BODY)
    assert not gateway.is_recent_outbound_echo(*SCOPE, BODY, window_s=7199)
    assert not gateway.is_recent_outbound_echo("second", "blue", BODY)
    assert not gateway.is_recent_outbound_echo("demo", "green", BODY)
    with pytest.raises(PermissionError):
        gateway.is_recent_outbound_echo("demo", "other", BODY)
    future = EchoIngress(gateway.path, ROOMS, clock=lambda: 10001)
    future.record_outbound(*SCOPE, "direct", BODY, "sent")  # replay cannot refresh age
    assert not future.is_recent_outbound_echo(*SCOPE, BODY)


def test_scan_limit_and_no_raw_outbox_text(gateway):
    gateway.record_outbound(*SCOPE, "first", BODY, "sent")
    for index in range(200):
        gateway.record_outbound(*SCOPE, f"req-{index}", f"other {index}", "sending")
    assert not gateway.is_recent_outbound_echo(*SCOPE, BODY)
    assert gateway.is_recent_outbound_echo(*SCOPE, "other 199")
    with closing(sqlite3.connect(gateway.path)) as db:
        assert BODY not in repr(db.execute("SELECT * FROM ingress_outbound").fetchall())


def test_conflicting_outbound_and_stale_observation(gateway):
    gateway.record_outbound(*SCOPE, "req", BODY, "sending")
    gateway.record_outbound(*SCOPE, "req", BODY, "failed", updated_at=9900)
    assert gateway.is_recent_outbound_echo(*SCOPE, BODY)
    gateway.record_outbound(*SCOPE, "req", BODY, "sent")
    with pytest.raises(ValueError):
        gateway.record_outbound(*SCOPE, "req", BODY, "failed")
    with pytest.raises(ValueError):
        gateway.record_outbound(*SCOPE, "req", BODY + " ", "sent")
    with pytest.raises(ValueError):
        gateway.record_outbound("demo", "green", "req", BODY, "sent")
    with pytest.raises(ValueError):
        gateway.record_outbound(*SCOPE, "new", BODY, "invented")
    with pytest.raises(ValueError):
        gateway.record_outbound(*SCOPE, "new", BODY, "sending", updated_at=float("nan"))


def test_catch_up_from_older_pages_filters_quoted_echo_and_preserves_order(gateway):
    gateway.observe(*SCOPE, [msg(1)])
    gateway.record_outbound(*SCOPE, "direct", BODY, "sent")
    echo = msg(4, BODY + "\n引用 成员 的消息：哪个版本？")
    person = msg(5, "Which job?\nQuote Assistant's message: " + BODY)
    restarted = EchoIngress(gateway.path, ROOMS, clock=lambda: 10003)
    result = restarted.catch_up(*SCOPE, [[person, msg(6)], [msg(3), echo, person], [msg(1), msg(2), msg(3)]])
    assert result.state == "anchored" and result.anchor_id == "m1"
    assert result.pages_read == 3 and result.omitted == 0
    assert [r.message_id for r in result.receipts] == ["m2", "m3", "m4", "m5", "m6"]
    assert result.receipts[2].decision == "outbound_echo_candidate"
    assert [e.message for e in gateway.pending(*SCOPE)] == [msg(2), msg(3), person, msg(6)]
    assert not restarted.catch_up(*SCOPE, [[person, msg(6)]]).receipts


def test_recent_echo_cannot_reach_a_classifier(gateway):
    gateway.record_outbound(*SCOPE, "out", BODY, "sending")
    visible = replace(msg(1, BODY), addressee_id=None)
    calls = []
    policy = ReplyPolicy(gateway, primary=lambda text: calls.append(text) or Response(200, {"join": True}),
                         autonomous={SCOPE: ["soundtrack"]})
    assert not policy.evaluate(visible, gateway.ingest(visible)).join
    assert not calls


def test_catch_up_stops_at_last_known_id_and_reports_omissions(gateway):
    gateway.observe(*SCOPE, [msg(1), msg(3)])

    def pages():
        yield [msg(5), msg(6), msg(7)]
        yield [msg(1), msg(2), msg(3), msg(4)]
        raise AssertionError("read past anchor")

    result = gateway.catch_up(*SCOPE, pages(), max_messages=2)
    assert result.anchor_id == "m3" and result.omitted == 2
    assert [e.message for e in gateway.pending(*SCOPE)] == [msg(6), msg(7)]


def test_no_anchor_baselines_only_newest_page(gateway):
    gateway.observe(*SCOPE, [msg(1)])
    result = gateway.catch_up(*SCOPE, [[msg(5)], [msg(4)], [msg(1)]], max_scrolls=1)
    assert result.state == "baseline" and result.pages_read == 2 and not result.receipts
    assert not gateway.pending(*SCOPE)
    assert gateway.ingest(msg(5)).duplicate
    assert not gateway.ingest(msg(4)).duplicate


def test_paused_and_repeating_pages(gateway):
    def avoid_read():
        raise AssertionError("read during owner control")
        yield

    assert gateway.catch_up(*SCOPE, avoid_read(), manual_active=lambda: True).state == "paused"
    checks = iter([False, True])
    assert gateway.catch_up(*SCOPE, [[msg(2)], [msg(1)]], manual_active=lambda: next(checks)).state == "paused"
    assert gateway.catch_up(*SCOPE, []).state == "empty"
    result = gateway.catch_up(*SCOPE, [[msg(3)], [msg(3)], [msg(2)]])
    assert result.pages_read == 2 and result.state == "baseline"
    assert not gateway.ingest(msg(2)).duplicate


@pytest.mark.parametrize("pages", [
    [[msg(2), msg(2)]],
    [[msg(2)], [msg(2, "changed")]],
    [[msg(3), msg(4)], [msg(2), msg(4)]],
    [[msg(3)], [replace(msg(1), room_id="green")]],
])
def test_invalid_history_never_advances_visibility(gateway, pages):
    with pytest.raises((ValueError, PermissionError)):
        gateway.catch_up(*SCOPE, pages)
    assert not gateway.ingest(msg(3)).duplicate


def test_history_read_failure_keeps_existing_anchor(gateway):
    gateway.observe(*SCOPE, [msg(1)])
    def interrupted():
        yield [msg(2)]
        raise OSError("interrupted")

    with pytest.raises(OSError):
        gateway.catch_up(*SCOPE, interrupted())
    assert gateway.catch_up(*SCOPE, [[msg(2)], [msg(1)]]).anchor_id == "m1"
    assert [e.message for e in gateway.pending(*SCOPE)] == [msg(2)]
