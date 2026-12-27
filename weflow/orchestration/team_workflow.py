"""A single-project SQLite inbox, local worker and reply queue.

A trusted host may bind an authenticated actor and an authorization lookup.
Without them a separate demo ledger simulates the roles. Neither mode sends
messages or executes the brief. See docs/TEAM-RUNTIME.md for the boundary.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import closing, contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from weflow.models import GateVerdict, PolicySnapshot, Trigger
from weflow.orchestration.agent_report_dispatcher import AgentReportDispatcher
from weflow.orchestration.receipts import Attempt, Receipt, assess
from weflow.pipeline.eval_gate import FastPathGate


POLICY = PolicySnapshot("sample-1", frozenset({"member"}), frozenset(), {})
FOLLOW_UP_STATES = {"running", "pending_review", "awaiting_receipt", "send_recorded"}


def _text(value, name, limit=4096):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Invalid {name}")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Invalid {name}") from exc
    return value


def _scope(case):
    keys = ("case_id", "parent_id", "root_id", "room", "message_id", "sender_id", "text", "brief")
    data = json.dumps([case[k] for k in keys], ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _queue_reply(db, case, allowed):
    def draft(**_):
        return {"ok": True, "body": case["summary"]}

    def enqueue(*, chat, text, client_request_id):
        db.execute("INSERT INTO team_queue VALUES(?,?,?,?)",
                   (client_request_id, case["case_id"], chat, text))
        return {"status": "queued"}

    dispatcher = AgentReportDispatcher(draft, enqueue, lambda room: room == case["room"] and allowed(case))
    result = dispatcher.dispatch(chat_id=case["room"], directive=case["brief"], schedule_id=case["case_id"])
    if not result["delivered"]:
        raise ValueError(result["reason"])
    # The dispatcher counts a queue entry as accepted. Only a subsequent
    # observation of the same request, room and body can record a send.
    case.update(request_id=result["request_id"], body=result["text"], state="awaiting_receipt")


class TeamWorkflow:
    """Open a file shared by local processes. Each call owns a short transaction."""

    def __init__(self, db_path, *, actor_id: str | None = None,
                 grant_revision: Callable[[str, str, str], str | None] | None = None):
        if actor_id is not None or grant_revision is not None:
            _text(actor_id, "authenticated actor", 100)
            if not callable(grant_revision):
                raise ValueError("A grant lookup is required for a named actor")
        self._actor = actor_id
        self._lookup = grant_revision
        self.path = Path(db_path).absolute()
        if str(db_path) == ":memory:":
            raise ValueError("Use a regular SQLite file")
        self._mode = "bound" if self._lookup is not None else "demo"
        with closing(self._connect()) as db, db:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS team_mode(id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS team_approvals(
                    case_id TEXT PRIMARY KEY, actor TEXT, approval_revision TEXT, requester_revision TEXT, scope TEXT);
                CREATE TABLE IF NOT EXISTS team_cases(
                    case_id TEXT PRIMARY KEY, room TEXT, message_id TEXT, sender_id TEXT, text TEXT,
                    state TEXT, dispatch_id TEXT, task_id TEXT, summary TEXT, request_id TEXT, body TEXT,
                    UNIQUE(room, message_id));
                CREATE TABLE IF NOT EXISTS team_events(
                    case_id TEXT, seq INTEGER, kind TEXT, role TEXT, detail TEXT, PRIMARY KEY(case_id, seq));
                CREATE TABLE IF NOT EXISTS team_links(
                    case_id TEXT PRIMARY KEY, parent_id TEXT, root_id TEXT, brief TEXT);
                CREATE INDEX IF NOT EXISTS team_by_parent ON team_links(parent_id);
                CREATE TABLE IF NOT EXISTS team_worker(
                    dispatch_id TEXT PRIMARY KEY, case_id TEXT UNIQUE, task_id TEXT UNIQUE, brief TEXT);
                CREATE TABLE IF NOT EXISTS team_queue(
                    request_id TEXT PRIMARY KEY, case_id TEXT UNIQUE, room TEXT, body TEXT);
            """)
            # Older files predate named grants. Treat their recorded decisions as demos.
            if db.execute("SELECT 1 FROM team_cases LIMIT 1").fetchone():
                db.execute("INSERT OR IGNORE INTO team_mode VALUES(1,'demo')")
            db.execute("INSERT OR IGNORE INTO team_mode VALUES(1,?)", (self._mode,))
            self._check_mode(db)

    def _connect(self):
        if self.path.is_symlink():
            raise ValueError("Use a regular SQLite file")
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _check_mode(self, db):
        row = db.execute("SELECT mode FROM team_mode WHERE id=1").fetchone()
        if not row or row[0] != self._mode:
            raise ValueError("Use separate ledgers for demo and bound actors")

    @contextmanager
    def _transaction(self, *, write=False):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            self._check_mode(db)
            yield db

    def _grant(self, actor, action, room):
        if self._lookup is None:
            return POLICY.version
        revision = self._lookup(actor, action, room)
        return None if revision is None else _text(revision, "grant revision", 100)

    def _require(self, action, room):
        revision = self._grant(self._actor, action, room)
        if revision is None:
            raise ValueError("Actor lacks this action in this room")
        return revision

    def _requester(self, case):
        if case["room"] != "internal":
            return None
        sender = case["sender_id"]
        policy = POLICY
        if self._lookup is not None:
            revision = self._grant(sender, "request", case["room"])
            if revision is None:
                return None
            policy = PolicySnapshot(revision, frozenset({sender}), frozenset(), {})
        trigger = Trigger(case["message_id"], "sample", case["room"], sender,
                          "human", case["room"], True, {}, case["text"])
        verdict, _ = FastPathGate.evaluate(trigger, policy)
        return policy.version if verdict == GateVerdict.EXPLICIT_REQUEST else None

    def _check_approval(self, db, case, requester_revision):
        saved = db.execute("SELECT * FROM team_approvals WHERE case_id=?", (case["case_id"],)).fetchone()
        if (not saved or saved["scope"] != _scope(case)
                or saved["requester_revision"] != requester_revision
                or saved["approval_revision"] != self._grant(saved["actor"], "approve", case["room"])):
            raise ValueError("Approval scope or grant changed")

    @staticmethod
    def _read(db, case_id):
        row = db.execute("""SELECT c.*, l.parent_id, COALESCE(l.root_id,c.case_id) AS root_id,
                                   COALESCE(l.brief,c.text) AS brief FROM team_cases c
                            LEFT JOIN team_links l USING(case_id) WHERE c.case_id=?""", (case_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown case")
        events = db.execute("SELECT seq,kind,role,detail FROM team_events WHERE case_id=? ORDER BY seq",
                            (case_id,))
        children = db.execute("SELECT case_id FROM team_links WHERE parent_id=? ORDER BY rowid", (case_id,))
        return dict(row, events=[dict(event) for event in events], follow_up_ids=[child[0] for child in children])

    def get(self, case_id):
        with self._transaction() as db:
            case = self._read(db, _text(case_id, "case_id", 100))
            self._require("get", case["room"])
            return case

    def list_cases(self):
        with self._transaction() as db:
            ids = db.execute("SELECT case_id, room FROM team_cases ORDER BY rowid DESC")
            return [self._read(db, row[0]) for row in ids if self._grant(self._actor, "list", row[1])]

    def _receive(self, db, fields, parent=None):
        room = fields.get("room", parent["room"] if parent else None)
        if room not in ("internal", "external"):
            raise ValueError("Unknown room")
        if not parent:
            self._require("receive", room)
            if self._lookup is not None and "sender_id" not in fields:
                raise ValueError("Bound intake requires a sender ID")
        message_id = _text(fields.get("message_id"), "message_id", 100)
        sender = _text(fields.get("sender_id", parent["sender_id"] if parent else "member"), "sender_id", 100)
        text = _text(fields.get("text"), "text")
        if parent and (room != parent["room"] or sender != parent["sender_id"]):
            raise ValueError("Follow-up requires the same room and sender")
        parent_id = parent["case_id"] if parent else None
        source = Trigger(message_id, "sample", room, sender, "human", room, True, {}, text)
        key = "case-" + source.idempotency_key()
        old = db.execute("""SELECT room,message_id,sender_id,text,parent_id FROM team_cases
                            LEFT JOIN team_links USING(case_id) WHERE case_id=?""", (key,)).fetchone()
        if old:
            if tuple(old) != (room, message_id, sender, text, parent_id):
                raise ValueError("Conflicting message replay")
            return key
        if parent and parent["state"] not in FOLLOW_UP_STATES:
            raise ValueError("Original case has no active or completed work")
        db.execute("""INSERT INTO team_cases(case_id,room,message_id,sender_id,text,state)
                      VALUES(?,?,?,?,?,'pending_approval')""", (key, room, message_id, sender, text))
        db.execute("INSERT INTO team_events VALUES(?,1,'received','gateway',?)", (key, message_id))
        if parent:
            # A change of scope creates a separate reviewable brief. Never
            # mutate the worker's existing instructions or approval.
            brief = _text(parent["brief"] + "\n" + text, "combined brief", 16384)
            db.execute("INSERT INTO team_links VALUES(?,?,?,?)", (key, parent_id, parent["root_id"], brief))
            db.execute("INSERT INTO team_events VALUES(?,2,'follow_up','gateway',?)", (key, parent_id))
        elif not self._requester(self._read(db, key)):
            db.execute("UPDATE team_cases SET state='policy_denied' WHERE case_id=?", (key,))
            db.execute("INSERT INTO team_events VALUES(?,2,'policy_denied','router',?)",
                       (key, "external_room" if room == "external" else "unlisted_sender"))
        return key

    def apply(self, action, **fields):
        """Apply one explicit command. Replays of an input return its current case."""
        if not isinstance(action, str) or action not in _ACTIONS:
            raise ValueError("Unknown action")
        role, states, keys = _ACTIONS[action]
        if fields.pop("role", role) != role:
            raise ValueError("Wrong role for this action")
        if fields.keys() - keys:
            raise ValueError("Unexpected fields for this action")
        with self._transaction(write=True) as db:
            if action == "receive":
                return self._read(db, self._receive(db, fields))
            key = _text(fields.get("case_id"), "case_id", 100)
            case = self._read(db, key)
            revision = self._require(action, case["room"])
            requester_revision = self._requester(case)
            if not requester_revision:
                raise ValueError("Room or sender cannot request work")
            if action == "follow_up":
                return self._read(db, self._receive(db, fields, case))
            if case["state"] not in states:
                raise ValueError(f"Cannot {action} in {case['state']}")
            if self._lookup is not None:
                if action == "approve":
                    db.execute("INSERT INTO team_approvals VALUES(?,?,?,?,?)",
                               (key, self._actor, revision, requester_revision, _scope(case)))
                elif action == "dispatch":
                    self._check_approval(db, case, requester_revision)
            kind, detail = _advance(db, case, action, fields, self._requester)
            if action == "approve" and self._lookup is not None:
                detail = self._actor
            if kind is None:  # exact replay of a confirmed send
                return case
            db.execute("""UPDATE team_cases SET state=:state,dispatch_id=:dispatch_id,
                          task_id=:task_id,summary=:summary,request_id=:request_id,body=:body
                          WHERE case_id=:case_id""", case)
            db.execute("INSERT INTO team_events VALUES(?,?,?,?,?)",
                       (key, len(case["events"]) + 1, kind, role, detail))
            return self._read(db, key)


# Scope at this local console is fixed by the action, never by words in the chat.
_ACTIONS = {
    "receive": ("gateway", set(), {"room", "message_id", "sender_id", "text"}),
    "follow_up": ("gateway", FOLLOW_UP_STATES,
                  {"case_id", "room", "sender_id", "message_id", "text"}),
    "approve": ("approver", {"pending_approval"}, {"case_id"}),
    "reject": ("reviewer", {"pending_approval", "pending_review"}, {"case_id", "reason"}),
    "dispatch": ("router", {"approved"}, {"case_id", "blocked"}),
    "verify": ("router", {"needs_verification"}, {"case_id", "found", "dispatch_id"}),
    "complete": ("worker", {"running"}, {"case_id", "task_id", "summary"}),
    "review": ("reviewer", {"pending_review"}, {"case_id"}),
    "receipt": ("gateway", {"awaiting_receipt", "send_recorded"},
                {"case_id", "request_id", "room", "body", "status", "dry_run"}),
    "wait": ("observer", {"needs_verification", "running", "awaiting_receipt"}, {"case_id"}),
}
ACTION_NAMES = tuple(_ACTIONS)


def _advance(db, case, action, fields, allowed):
    key = case["case_id"]
    if action == "approve":
        case["state"] = "approved"
        return "approved", POLICY.version
    if action == "reject":
        case["state"] = "rejected"
        return "rejected", _text(fields.get("reason"), "reason")
    if action == "wait":
        return "waiting", case["request_id"] or case["task_id"] or case["dispatch_id"]
    if action == "dispatch":
        blocked = fields.get("blocked", False)
        if type(blocked) is not bool:
            raise ValueError("Invalid blocked flag")
        case["dispatch_id"] = "work-" + key
        db.execute("INSERT INTO team_worker VALUES(?,?,?,?)",
                   (case["dispatch_id"], key, "task-" + key, case["brief"]))
        case["state"] = "needs_verification"
        if blocked:  # Lose the response after the local worker has taken the job.
            return "ack_blocked", case["dispatch_id"]
    if action in ("dispatch", "verify"):
        found = fields.get("found", True)
        if type(found) is not bool:
            raise ValueError("Invalid found flag")
        # A positive observation only exposes the lookup. It cannot fabricate
        # a task if the worker has no matching record.
        observed = fields.get("dispatch_id", case["dispatch_id"])
        if observed != case["dispatch_id"]:
            return "lookup_mismatch", case["dispatch_id"]
        row = db.execute("""SELECT task_id FROM team_worker
                            WHERE dispatch_id=? AND case_id=? AND brief=?""",
                         (observed, key, case["brief"])).fetchone() if found else None
        if row is None:
            return "lookup_missing", observed
        case.update(state="running", task_id=row["task_id"])
        return ("verified" if action == "verify" else "dispatched"), case["task_id"]
    if action == "complete":
        if fields.get("task_id", case["task_id"]) != case["task_id"]:
            raise ValueError("Wrong worker task")
        case.update(state="pending_review", summary=_text(fields.get("summary"), "summary"))
        return "result_ready", case["task_id"]
    if action == "review":
        _queue_reply(db, case, allowed)
        return "reply_queued", case["request_id"]

    expected = db.execute("SELECT request_id, room, body FROM team_queue WHERE case_id=?", (key,)).fetchone()
    if not expected:
        raise ValueError("Missing queue entry")
    if tuple(expected) != (case["request_id"], case["room"], case["body"]):
        raise ValueError("Queue entry conflicts with approved reply")
    observed = Attempt(*(_text(fields.get(k), k) for k in ("request_id", "room", "body")))
    dry_run = fields.get("dry_run", False)
    if type(dry_run) is not bool:
        raise ValueError("Invalid dry_run flag")
    status = _text(fields.get("status"), "status", 40)
    decision = assess(Attempt(*expected), Receipt(observed, status, dry_run))
    if case["state"] == "send_recorded":
        if decision != "send_recorded":
            raise ValueError("Conflicting receipt after a recorded send")
        return None, None
    if decision == "send_recorded":
        case["state"] = decision
    if decision == "mismatch":
        return decision, ", ".join(k for k in expected.keys() if expected[k] != fields[k])
    return decision, "dry_run" if dry_run else status


def last_verified_cut(catalog, reviews):
    """A review ID alone does not establish which version the reviewer accepted."""
    for cut in sorted(catalog, key=lambda item: item["version"], reverse=True):
        review = reviews.get(cut["review"])
        if review and review["version"] == cut["version"] and review["accepted"] is True:
            return cut
    raise ValueError("No matching accepted review")


def replay():
    """Compare one request across rooms, retries and conflicting observations."""
    with TemporaryDirectory(prefix="weflow-team-") as folder:
        path = Path(folder) / "team.sqlite3"
        flow = TeamWorkflow(path)
        original = dict(message_id="cut-1", text="Find the last verified cut.")
        denied = flow.apply("receive", room="external", **original)
        first = flow.apply("receive", room="internal", **original)
        key = first["case_id"]
        flow.apply("approve", case_id=key)
        blocked = flow.apply("dispatch", case_id=key, blocked=True)
        flow = TeamWorkflow(path)
        repeated = flow.apply("receive", room="internal", **original)
        flow.apply("verify", case_id=key, found=False)
        flow.apply("wait", case_id=key)
        task = flow.apply("verify", case_id=key, found=True)
        # A newer cut exists, but the sample catalog has no review for it.
        catalog = [{"version": 1, "review": "sample-01"}, {"version": 2, "review": "sample-02"},
                   {"version": 3, "review": None}]
        reviews = {"sample-01": {"version": 1, "accepted": True}, "sample-02": {"version": 2, "accepted": True}}
        cut = last_verified_cut(catalog, reviews)
        summary = f"Demo cut v{cut['version']}. Reference: {cut['review']}."
        flow.apply("complete", case_id=key, task_id=task["task_id"], summary=summary)
        queued = flow.apply("review", case_id=key)
        receipt = {k: queued[k] for k in ("case_id", "request_id", "room", "body")}
        mismatch = flow.apply("receipt", **dict(receipt, room="external"), status="sent")
        flow.apply("receipt", **receipt, status="sent")
        added = flow.apply("follow_up", case_id=key, message_id="cut-2", text="Include the review date.")
        return {"mode": "local_simulation", "external": denied, "internal": flow.get(key),
                "catalog": catalog, "reviews": reviews, "follow_up": added,
                "after_ack_loss": blocked["state"], "replayed_same_case": repeated == blocked,
                "after_wrong_room": mismatch["state"], "after_queue": queued["state"]}
