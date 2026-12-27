"""Offline dispatch and draft checks. Every database and message is synthetic."""
from contextlib import closing
from dataclasses import replace
import sqlite3
import time

import pytest

from weflow.orchestration.outbox import (
    ProactiveOutboxStore, backoff_seconds_for_attempt, matches_blocked_paste,
    receipt_result,
)
from weflow.orchestration.receipts import Attempt, Receipt


MESSAGE = "Demo cut v2. Reference: sample-02."


@pytest.fixture
def store(tmp_path):
    with closing(ProactiveOutboxStore(tmp_path / "queue.db", clock=lambda: 1000)) as queue:
        yield queue


def enqueue(store, **kwargs):
    return store.enqueue(chat="blue", body=MESSAGE, idempotency_key="cut-update", **kwargs)


def no_dispatch(_):
    pytest.fail("The queue tried to dispatch an ineligible item")


def accepted(row):
    attempt = Attempt(row["attempt_request_id"], row["chat"], row["body"])
    return receipt_result(row, Receipt(attempt, "sent"))


def test_primary_recipient_is_explicit_and_others_are_empty(store):
    with pytest.raises(ValueError, match="chat_required"):
        store.enqueue(chat="  ", body=MESSAGE)
    with pytest.raises(ValueError, match="body_required"):
        store.enqueue(chat="blue", body="")
    item = enqueue(store, delay_s=15)
    assert item["fallback_chats"] == item["at"] == []
    assert item["source"] == "local"
    assert enqueue(store)["duplicate"]
    assert store.summary()["total"] == 1
    assert store.drain_due(no_dispatch, now=1014)["drained"] == 0
    assert store.cancel(item["outbox_id"])["status"] == "cancelled"
    replacement = enqueue(store, at=["reviewer"], fallback_chats=["green"])
    assert replacement["outbox_id"] != item["outbox_id"]
    assert replacement["at"] == ["reviewer"] and replacement["fallback_chats"] == ["green"]


def test_failed_readiness_probe_never_claims_work(store):
    item = enqueue(store)
    for probe in (lambda: (False, "offline"), lambda: 1/0):
        result = store.drain_due(no_dispatch, can_send_fn=probe)
        assert result["skipped_reason"] and result["drained"] == 0
        assert store.get_item(item["outbox_id"]) == {k: v for k, v in item.items() if k != "duplicate"}


@pytest.mark.parametrize("reason", [
    "message_input_not_empty_existing_draft_preserved",
    "pre_send_windows_guard_blocked_before_paste", "owner_manual_control_active",
])
def test_editor_guard_restores_budget_and_stops_this_batch(store, reason):
    item = enqueue(store, max_attempts=1)
    other = store.enqueue(chat="green", body="Other report", delay_s=1)
    result = store.drain_due(lambda _: {"delivery": {"status": "blocked", "error": reason}}, now=1002)
    assert result["drained"] == result["requeued"] == 1
    assert result["results"][0]["paused_without_attempt_burn"]
    held = store.get_item(item["outbox_id"])
    assert (held["attempts"], held["next_attempt_at"]) == (0, 1032)
    assert store.get_item(other["outbox_id"])["request_id"] == ""
    assert store.drain_due(accepted, now=1032)["sent"] == 2
    assert store.get_item(item["outbox_id"])["request_id"] != held["request_id"]


def test_deferral_advances_backoff_and_persists_across_restart(tmp_path):
    path = tmp_path / "queue.db"
    with closing(ProactiveOutboxStore(path)) as queue:
        item = enqueue(queue, max_attempts=2)
        when = item["next_attempt_at"]
        deferred = {"delivery": {"status": "deferred", "error": "gateway_503"}}
        assert queue.drain_due(lambda _: deferred, now=when)["requeued"] == 1
        first = queue.get_item(item["outbox_id"])
        assert first["attempts"] == 1 and first["next_attempt_at"] == when+30
    with closing(ProactiveOutboxStore(path)) as queue:
        assert queue.drain_due(no_dispatch, now=when+29)["drained"] == 0
        assert queue.drain_due(lambda _: deferred, now=when+30)["failed"] == 1
        assert queue.get_item(item["outbox_id"])["attempts"] == 2
        assert queue.drain_due(no_dispatch, now=when+9000)["drained"] == 0
        assert queue.requeue_failed(item["outbox_id"])["attempts"] == 0
        assert queue.drain_due(accepted)["sent"] == 1
    assert [backoff_seconds_for_attempt(i) for i in range(1, 10)] == [
        30, 60, 180, 300, 600, 1200, 1800, 3600, 3600]


@pytest.mark.parametrize("reply", [
    {"delivered": True, "delivery": {"status": "suppressed"}},
    {"suppressed": True},
    {"delivery": {"status": "blocked", "reason": "chat_not_whitelisted"}},
    {"delivery": {"status": "failed", "error": "request_id_conflict"}},
])
def test_policy_failures_stop_without_a_send(store, reply):
    item = enqueue(store)
    result = store.drain_due(lambda _: reply)
    assert result["failed"] == 1 and result["sent"] == result["requeued"] == 0
    assert store.get_item(item["outbox_id"])["delivered_at"] is None
    assert store.drain_due(no_dispatch, now=9000)["drained"] == 0


def assert_held(store, oid, request_id):
    row = store.get_item(oid)
    assert row["status"] == "failed" and row["last_error"].split(":")[0].endswith("manual_check")
    assert request_id and row["request_id"] == request_id
    assert store.requeue_failed(oid) == store.cancel(oid) == row
    duplicate = enqueue(store)
    assert duplicate["duplicate"] and duplicate["request_id"] == request_id
    assert store.drain_due(no_dispatch, now=9000)["drained"] == 0


@pytest.mark.parametrize("response", [
    None, {}, TimeoutError("simulated disconnect"),
    {"delivery": {"status": "queued"}},
    {"delivered": True, "chunks_sent": 1, "chunks_total": 2},
    {"delivery": {"status": "failed", "result": {"status": "sending"}}},
    {"delivery": {"status": "blocked", "error": "message_input_not_empty", "parts_sent": 1}},
    {"delivery": {"status": "unknown", "error": "owner_manual_control_active"}},
])
def test_incomplete_sends_override_retry_and_editor_pause(store, response):
    item = enqueue(store)
    attempts = []

    def send(row):
        attempts.append(row["attempt_request_id"])
        if isinstance(response, Exception):
            raise response
        return response

    assert store.drain_due(send)["failed"] == 1
    assert len(attempts) == 1
    assert_held(store, item["outbox_id"], attempts[0])


@pytest.mark.parametrize("change", ["room", "request_id", "body", "preview", "queued"])
def test_observation_must_match_the_exact_attempt(store, change):
    item = enqueue(store)

    def check(row):
        attempt = Attempt(row["attempt_request_id"], row["chat"], row["body"])
        if change in ("room", "request_id", "body"):
            attempt = replace(attempt, **{change: "different"})
        status = "queued" if change == "queued" else "sent"
        return receipt_result(row, Receipt(attempt, status, dry_run=change == "preview"))

    assert store.drain_due(check)["failed"] == 1
    row = store.get_item(item["outbox_id"])
    assert_held(store, item["outbox_id"], row["request_id"])


def test_crash_after_claim_preserves_the_attempt(tmp_path):
    path = tmp_path / "queue.db"
    with closing(ProactiveOutboxStore(path, clock=lambda: 1000)) as queue:
        oid = enqueue(queue)["outbox_id"]

        def interrupt(row):
            assert queue.get_item(oid)["request_id"] == row["attempt_request_id"]
            raise KeyboardInterrupt

        with pytest.raises(KeyboardInterrupt):
            queue.drain_due(interrupt)
        row = queue.get_item(oid)
        assert row["status"] == "sending"
    with closing(ProactiveOutboxStore(path)) as queue:
        assert_held(queue, oid, row["request_id"])


def add_event(path, status="blocked", error="editor_changed_after_paste_draft_preserved",
              body=MESSAGE, age=0, mentions='["reviewer"]'):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS outbound(chat, status, error, updated_at, text, at_json)")
        db.execute("INSERT INTO outbound VALUES(?,?,?,?,?,?)",
                   ("blue", status, error, time.time()-age, body, mentions))


def test_draft_match_is_read_only_and_limited_to_one_room_and_one_paste(tmp_path):
    path = tmp_path / "gateway.db"
    draft = "@reviewer " + MESSAGE
    assert not matches_blocked_paste(path, "blue", draft) and not path.exists()
    add_event(path)
    add_event(path, error="message_input_not_empty_existing_draft_preserved")
    add_event(path, status="sending")
    before = path.read_bytes()
    assert matches_blocked_paste(path, "blue", draft)
    assert not matches_blocked_paste(path, "green", draft)
    assert not matches_blocked_paste(path, "blue", draft + " and a note")
    assert not matches_blocked_paste(path, "blue", MESSAGE)
    assert before == path.read_bytes()
    add_event(path, status="sent", error="")
    assert not matches_blocked_paste(path, "blue", draft)


@pytest.mark.parametrize("overrides", [
    {"status": "partial"}, {"age": 8*86400}, {"age": -60}, {"mentions": "bad-json"},
    {"error": "pre_send_windows_guard_blocked_before_paste"},
])
def test_stale_ambiguous_or_malformed_evidence_cannot_identify_a_draft(tmp_path, overrides):
    path = tmp_path / "gateway.db"
    add_event(path, **overrides)
    assert not matches_blocked_paste(path, "blue", "@reviewer " + MESSAGE)


def test_only_the_first_chunk_matches_and_only_mismatch_allows_loose_spacing(tmp_path):
    path = tmp_path / "gateway.db"
    add_event(path, body=MESSAGE+"\n"+MESSAGE, mentions="[]")
    assert matches_blocked_paste(path, "blue", MESSAGE+"\r\n", limit=42)
    assert not matches_blocked_paste(path, "blue", MESSAGE, limit=42)
    add_event(path, error="paste_readback_mismatch_preserved_for_inspection")
    assert matches_blocked_paste(path, "blue", MESSAGE.replace(" ", "  "))
