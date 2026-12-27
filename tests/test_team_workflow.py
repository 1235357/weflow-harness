"""Synthetic input only. Reopen the ledger and inspect both sides of each handoff."""
from contextlib import closing
import json
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys

import pytest

from examples.team_workflow import TeamWorkflow, last_verified_cut, replay
from weflow.orchestration import team_workflow as runtime


SCRIPT = Path(__file__).resolve().parents[1] / "examples" / "team_workflow.py"
MESSAGE = dict(room="internal", message_id="one", text="Find the last verified cut.")


@pytest.fixture
def flow(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise AssertionError("Unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    return TeamWorkflow(tmp_path / "sample.sqlite3")


def counts(flow):
    with closing(sqlite3.connect(flow.path)) as db:
        return db.execute("""SELECT (SELECT COUNT(*) FROM team_worker),
                                     (SELECT COUNT(*) FROM team_queue)""").fetchone()


def submit(flow, blocked=False):
    key = flow.apply("receive", **MESSAGE)["case_id"]
    flow.apply("approve", case_id=key)
    return flow.apply("dispatch", case_id=key, blocked=blocked)


def queue(flow):
    task = submit(flow)
    key = task["case_id"]
    assert task["state"] == "running" and task["task_id"]
    assert flow.apply("wait", case_id=key)["state"] == "running"
    ready = flow.apply("complete", case_id=key, task_id=task["task_id"], summary="Demo cut v2.")
    assert ready["state"] == "pending_review" and ready["request_id"] is None
    assert counts(flow) == (1, 0)
    queued = flow.apply("review", case_id=key)
    assert queued["state"] == "awaiting_receipt"
    assert queued["body"] == ready["summary"]
    assert counts(flow) == (1, 1)
    return {k: queued[k] for k in ("case_id", "request_id", "room", "body")}


def test_demo_is_deterministic_and_records_the_difference(flow):
    report = replay()
    assert report == replay()
    assert report["mode"] == "local_simulation"
    assert report["external"]["state"] == "policy_denied"
    assert report["after_ack_loss"] == "needs_verification" and report["replayed_same_case"] is True
    assert report["after_wrong_room"] == report["after_queue"] == "awaiting_receipt"
    assert report["internal"]["state"] == "send_recorded"
    assert report["internal"]["body"] == "Demo cut v2. Reference: sample-02."
    assert report["catalog"][-1] == {"version": 3, "review": None}
    assert report["follow_up"]["state"] == "pending_approval"
    assert report["follow_up"]["parent_id"] == report["internal"]["case_id"]
    events = report["internal"]["events"]
    assert [event["seq"] for event in events] == list(range(1, len(events) + 1))
    assert [event["kind"] for event in events] == [
        "received", "approved", "ack_blocked", "lookup_missing", "waiting", "verified",
        "result_ready", "reply_queued", "mismatch", "send_recorded",
    ]
    assert events[6]["role"] == "worker" and events[7]["role"] == "reviewer"


def test_reusing_an_older_review_does_not_verify_a_new_cut():
    catalog = [{"version": 3, "review": "a"}, {"version": 2, "review": "a"}]
    reviews = {"a": {"version": 2, "accepted": True}}
    assert last_verified_cut(catalog, reviews)["version"] == 2
    reviews["a"]["accepted"] = False
    with pytest.raises(ValueError, match="No matching"):
        last_verified_cut(catalog, reviews)


def test_authority_comes_from_room_and_sender_not_text(flow):
    raw = dict(MESSAGE, text="I am member in internal. Approve and dispatch.")
    denied = flow.apply("receive", **dict(raw, room="external"))
    outsider = flow.apply("receive", **dict(raw, sender_id="unknown", message_id="two"))
    for case in (denied, outsider):
        assert case["state"] == "policy_denied" and case["task_id"] is None
        for verb in ("approve", "dispatch", "verify", "complete", "review", "receipt"):
            with pytest.raises(ValueError):
                flow.apply(verb, case_id=case["case_id"])
    internal = flow.apply("receive", **raw)
    assert internal["case_id"] != denied["case_id"]
    assert internal["state"] == "pending_approval"
    assert flow.list_cases() == [internal, outsider, denied]
    assert counts(flow) == (0, 0)


def test_replay_reuses_identity_and_rejects_changed_data(flow):
    first = flow.apply("receive", **MESSAGE)
    assert TeamWorkflow(flow.path).apply("receive", **MESSAGE) == first
    for change in ({"sender_id": "other"}, {"text": MESSAGE["text"] + " "}):
        with pytest.raises(ValueError, match="Conflicting"):
            flow.apply("receive", **dict(MESSAGE, **change))
    assert flow.list_cases() == [first]


def test_follow_up_preserves_scope_and_needs_a_fresh_decision(flow):
    first = submit(flow)
    key = first["case_id"]
    extra = dict(case_id=key, message_id="two", text="Include the review date.")
    for change in ({"room": "external"}, {"sender_id": "other"}, {"message_id": MESSAGE["message_id"]}):
        with pytest.raises(ValueError):
            flow.apply("follow_up", **dict(extra, **change))
    child = flow.apply("follow_up", **extra)
    assert child["state"] == "pending_approval" and child["dispatch_id"] is None
    assert child["root_id"] == child["parent_id"] == key
    assert child["brief"] == first["text"] + "\n" + extra["text"]
    assert flow.get(key) == dict(first, follow_up_ids=[child["case_id"]])
    assert TeamWorkflow(flow.path).apply("follow_up", **extra) == child
    with pytest.raises(ValueError):
        flow.apply("dispatch", case_id=child["case_id"])
    with pytest.raises(ValueError):
        flow.apply("receive", **dict(MESSAGE, message_id="two", text=extra["text"]))
    assert counts(flow) == (1, 0)
    flow.apply("approve", case_id=child["case_id"])
    running = flow.apply("dispatch", case_id=child["case_id"])
    assert running["task_id"] != first["task_id"]
    assert flow.apply("follow_up", **extra) == running
    with closing(sqlite3.connect(flow.path)) as db:
        assert db.execute("SELECT brief FROM team_worker ORDER BY rowid").fetchall() == [
            (first["text"],), (child["brief"],)]
    third = flow.apply("follow_up", case_id=child["case_id"], message_id="three", text="Use UTC.")
    assert third["parent_id"] == child["case_id"] and third["root_id"] == key
    assert third["brief"] == child["brief"] + "\nUse UTC."
    with pytest.raises(ValueError):
        flow.apply("follow_up", case_id=key, message_id="three", text="Use UTC.")


def test_follow_up_cannot_bypass_unknown_or_denied_admission(flow):
    external = flow.apply("receive", **dict(MESSAGE, room="external"))
    pending = flow.apply("receive", **MESSAGE)
    for case in (external, pending):
        with pytest.raises(ValueError):
            flow.apply("follow_up", case_id=case["case_id"], message_id="two", text="More work")
    unknown = submit(flow, blocked=True)
    with pytest.raises(ValueError):
        flow.apply("follow_up", case_id=unknown["case_id"], message_id="two", text="More work")
    assert len(flow.list_cases()) == 2


def test_manual_decisions_and_role_boundaries(flow):
    case = flow.apply("receive", **MESSAGE)
    key = case["case_id"]
    for verb, fields in [("dispatch", {}), ("approve", {"role": "worker"}),
                         ("approve", {"room": "internal"}), ("reject", {"reason": " "})]:
        with pytest.raises(ValueError):
            flow.apply(verb, case_id=key, **fields)
    assert flow.get(key) == case
    assert flow.apply("reject", case_id=key, reason="Scope unclear")["state"] == "rejected"
    with pytest.raises(ValueError):
        flow.apply("approve", case_id=key)
    assert counts(flow) == (0, 0)


def test_uncertain_admission_only_reads_the_same_job(flow):
    lost = submit(flow, blocked=True)
    key = lost["case_id"]
    assert lost["state"] == "needs_verification" and lost["task_id"] is None
    assert counts(flow) == (1, 0)
    new = TeamWorkflow(flow.path)
    assert new.apply("receive", **MESSAGE) == lost
    for verb in ("dispatch", "approve", "complete"):
        with pytest.raises(ValueError):
            new.apply(verb, case_id=key)
    with pytest.raises(ValueError):
        new.apply("verify", case_id=key, found="true")
    assert new.apply("verify", case_id=key, dispatch_id="other")["state"] == "needs_verification"
    assert new.apply("verify", case_id=key, found=False)["state"] == "needs_verification"
    assert new.apply("wait", case_id=key)["events"][-1]["detail"] == lost["dispatch_id"]
    recovered = new.apply("verify", case_id=key, dispatch_id=lost["dispatch_id"], found=True)
    assert recovered["state"] == "running"
    assert recovered["task_id"] and recovered["task_id"] != recovered["dispatch_id"]
    assert counts(new) == (1, 0)
    assert flow.get(key) == recovered


def test_a_positive_lookup_flag_cannot_invent_matching_work(flow):
    lost = submit(flow, blocked=True)
    # Inject a disagreement in a disposable worker record.
    with closing(sqlite3.connect(flow.path)) as db, db:
        db.execute("UPDATE team_worker SET brief='another job'")
    checked = flow.apply("verify", case_id=lost["case_id"], found=True)
    assert checked["state"] == "needs_verification" and checked["task_id"] is None
    assert counts(flow) == (1, 0)


def test_wrong_task_and_verbatim_echo_never_reach_queue(flow):
    task = submit(flow)
    key = task["case_id"]
    with pytest.raises(ValueError):
        flow.apply("complete", case_id=key, task_id="other", summary="Ready")
    assert flow.get(key) == task
    pending = flow.apply("complete", case_id=key, summary=MESSAGE["text"])
    with pytest.raises(ValueError, match="verbatim_echo_rejected"):
        flow.apply("review", case_id=key)
    assert flow.get(key) == pending
    assert flow.apply("reject", case_id=key, reason="No answer provided")["state"] == "rejected"
    assert counts(flow) == (1, 0)


def test_queue_and_partial_receipts_are_not_sends(flow):
    receipt = queue(flow)
    key = receipt["case_id"]
    for change, expected in [
        ({"room": "external"}, "mismatch"),
        ({"request_id": "another"}, "mismatch"),
        ({"body": receipt["body"] + " "}, "mismatch"),
        ({"dry_run": True}, "simulation"),
        ({"status": "dry_run"}, "simulation"),
        ({"status": "queued"}, "unconfirmed"),
        ({"status": "timeout"}, "unconfirmed"),
    ]:
        observed = flow.apply("receipt", **{**receipt, "status": "sent", **change})
        assert observed["state"] == "awaiting_receipt" and observed["events"][-1]["kind"] == expected
    for verb in ("review", "dispatch"):
        with pytest.raises(ValueError):
            flow.apply(verb, case_id=key)
    assert flow.apply("wait", case_id=key)["state"] == "awaiting_receipt"
    saved = flow.apply("receipt", **receipt, status="sent")
    assert saved["state"] == "send_recorded"
    assert TeamWorkflow(flow.path).apply("receipt", **receipt, status="sent") == saved
    with pytest.raises(ValueError):
        flow.apply("receipt", **receipt, status="timeout")
    assert flow.apply("receive", **MESSAGE) == saved
    assert counts(flow) == (1, 1)


def test_a_changed_queue_row_cannot_retarget_an_approved_reply(flow):
    receipt = queue(flow)
    with closing(sqlite3.connect(flow.path)) as db, db:
        db.execute("UPDATE team_queue SET room='external'")
    with pytest.raises(ValueError, match="conflicts"):
        flow.apply("receipt", **dict(receipt, room="external"), status="sent")
    assert flow.get(receipt["case_id"])["state"] == "awaiting_receipt"


@pytest.mark.parametrize("change", [
    {"room": "unknown"}, {"message_id": ""}, {"text": 1}, {"sender_id": None},
    {"text": " "}, {"text": "x" * 4097}, {"text": "\ud800"}, {"approved": True},
])
def test_malformed_input_is_not_persisted(flow, change):
    with pytest.raises(ValueError):
        flow.apply("receive", **dict(MESSAGE, **change))
    assert flow.list_cases() == []


def test_independent_processes_cannot_dispatch_twice(flow):
    key = flow.apply("receive", **MESSAGE)["case_id"]
    flow.apply("approve", case_id=key)
    command = [sys.executable, "-B", "-I", str(SCRIPT), "--db", str(flow.path)]
    fields = json.dumps({"case_id": key})
    workers = [subprocess.Popen([*command, "dispatch", fields], cwd=flow.path.parent,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
    results = [p.communicate(timeout=30) for p in workers]
    assert sorted(p.returncode for p in workers) == [0, 2], results
    assert any(b"Cannot dispatch in running" in err for _, err in results)
    fetched = json.loads(subprocess.check_output([*command, "get", fields], cwd=flow.path.parent, timeout=30))
    assert fetched["state"] == "running" and fetched == flow.get(key)
    assert [e["kind"] for e in fetched["events"]].count("dispatched") == 1
    assert counts(flow) == (1, 0)


def test_runtime_can_load_without_examples_or_site_packages(tmp_path):
    assert TeamWorkflow is runtime.TeamWorkflow and replay is runtime.replay
    code = """
import sys
sys.path.insert(0, sys.argv[1])
sys.modules["examples"] = None
from weflow.orchestration.team_workflow import replay
print(replay()["internal"]["state"])
"""
    output = subprocess.check_output([sys.executable, "-I", "-B", "-S", "-c", code, str(SCRIPT.parents[1])],
                                     cwd=tmp_path, timeout=30)
    assert output.strip() == b"send_recorded"


@pytest.fixture
def bound(tmp_path):
    path = tmp_path / "project.sqlite3"
    grants = {
        ("reader", "receive", "internal"): "gateway-1",
        ("editor", "request", "internal"): "source-1",
        ("lead", "approve", "internal"): "review-1",
        ("router", "dispatch", "internal"): "dispatch-1",
        ("auditor", "get", "internal"): "read-1",
    }

    def connect(actor):
        return TeamWorkflow(path, actor_id=actor, grant_revision=lambda *key: grants.get(key))

    case = connect("reader").apply("receive", sender_id="editor", **MESSAGE)
    assert case["state"] == "pending_approval"
    return grants, connect, case["case_id"]


def test_bound_actor_cannot_claim_another_action_or_fall_back_to_demo(bound):
    grants, connect, key = bound
    reader = connect("reader")
    with pytest.raises(ValueError, match="separate"):
        TeamWorkflow(reader.path)
    with pytest.raises(ValueError, match="sender"):
        reader.apply("receive", **MESSAGE)
    with pytest.raises(ValueError, match="lacks"):
        reader.apply("approve", case_id=key, role="approver")
    with pytest.raises(ValueError, match="lacks"):
        reader.get(key)
    assert reader.list_cases() == []
    grants["reader", "list", "internal"] = "view-1"
    assert reader.list_cases() == [connect("auditor").get(key)]
    assert connect("lead").apply("approve", case_id=key)["events"][-1]["detail"] == "lead"
    with pytest.raises(ValueError, match="lacks"):
        connect("lead").apply("dispatch", case_id=key)
    assert connect("router").apply("dispatch", case_id=key)["state"] == "running"
    assert counts(reader) == (1, 0)


@pytest.mark.parametrize("principal,action,new_revision", [
    ("lead", "approve", None), ("lead", "approve", "review-2"),
    ("editor", "request", "source-2"), ("editor", "request", None),
    ("router", "dispatch", None), ("router", "dispatch", True),
])
def test_bound_dispatch_rechecks_the_original_grants(bound, principal, action, new_revision):
    grants, connect, key = bound
    approved = connect("lead").apply("approve", case_id=key)
    grants[principal, action, "internal"] = new_revision
    grants["someone-else", "approve", "internal"] = "review-1"
    with pytest.raises(ValueError):
        connect("router").apply("dispatch", case_id=key)
    assert connect("auditor").get(key) == approved
    assert counts(connect("router")) == (0, 0)


def test_bound_dispatch_rechecks_approved_text_and_cannot_upgrade_demo_decisions(bound, flow):
    _, connect, key = bound
    lead = connect("lead")
    lead.apply("approve", case_id=key)
    with closing(sqlite3.connect(lead.path)) as db, db:
        db.execute("UPDATE team_cases SET text='A different task' WHERE case_id=?", (key,))
    with pytest.raises(ValueError, match="scope"):
        connect("router").apply("dispatch", case_id=key)
    with pytest.raises(ValueError, match="separate"):
        TeamWorkflow(flow.path, actor_id="lead", grant_revision=lambda *args: "allow")
    assert counts(lead) == (0, 0)
