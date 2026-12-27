"""Single-operator case intake and offline release checks. Zero network calls."""
from __future__ import annotations

from contextlib import closing
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from weflow.wechat.ingress import Room, Message
from weflow.wechat.reconnect import ReconnectInbox
from weflow.wechat.event_store import EventStore
from weflow.wechat.outbound import plain_text_binding
from weflow.wechat.debounce import evaluate_fast_gate
from weflow.forge_bridge.delivery_proof import verify_forge_delivery_seal
from weflow.forge_bridge.video_evidence import is_reviewed_cut
from weflow.orchestration.team_workflow import TeamWorkflow, replay


class TeamService:
    """An owner controls a private sample ledger. Room identities are fixtures."""

    def __init__(self, root, *, clock=time.time):
        root = Path(root)
        self.ingress = ReconnectInbox(root / "team-events.db", [
            Room("demo", name, "assistant", internal=name == "internal", worker_id="editor")
            for name in ("internal", "external")
        ], clock=clock)
        self.ledger = TeamWorkflow(root / "team-cases.db")

    def command(self, data):
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
        fields = data.copy()
        action = fields.pop("action", None)
        if action == "catch_up":
            plan = self.ingress.plan_batch("demo", "member", fields)
            case = None
            if plan.anchor_id:
                case = self.ledger.apply("receive", room=fields["room"],
                                         message_id=plan.anchor_id, text=plan.text)
            return {"state": case["state"] if case else "quiet", "case": case,
                    "anchor_id": plan.anchor_id, "decisions": plan.decisions,
                    "replayed": plan.replayed}
        if action == "get":
            return self.ledger.get(**fields)
        if action == "list" and not fields:
            return self.ledger.list_cases()
        if action == "receipt":
            case = self.ledger.apply(action, **fields)
            if case["state"] == "send_recorded":
                # Sender evidence is stored first. Replaying the receipt can repair
                # an interruption between commits without sending another copy.
                self.ingress.record_outbound("demo", case["room"], case["request_id"], case["body"], "sent")
            return case
        if action == "follow_up":
            if set(fields) != {"case_id", "message_id", "text"}:
                raise ValueError("Supply the original case and new message")
            parent = self.ledger.get(fields["case_id"])
            fields["room"] = parent["room"]
        elif action != "receive":
            return self.ledger.apply(action, **fields)
        if action == "receive" and set(fields) != {"message_id", "room", "text"}:
            raise ValueError("A room, ID and text are required")
        for field, limit in (("message_id", 100), ("text", 4096)):
            if not isinstance(fields[field], str) or not 0 < len(fields[field]) <= limit:
                raise ValueError("Invalid message")
        msg = Message("demo", fields["room"], fields["message_id"], "member", fields["text"], "editor")
        receipt = self.ingress.ingest(msg)
        if receipt.decision != "worker":
            return {"state": "withheld", "receipt": asdict(receipt)}
        # A crash after either commit is recoverable by resubmitting the same
        # envelope. TeamWorkflow enforces its own unique message identity.
        case = self.ledger.apply(action, **fields)
        self.ingress.ack("demo", msg.room_id, receipt.event_id)
        return case


def seal_sample():
    """Compare a canonical manifest with an independent status for one attempt."""
    status = {"task_id": "edit", "attempt_id": "a" * 32, "attempt_number": 2,
              "state": "REVIEW_REQUIRED", "retry_count": 1, "repo": "example/studio",
              "created_at": "10:00", "started_at": "10:03", "completed_at": "10:04"}
    body = b"Demo cut v2"
    digest = hashlib.sha256(body).hexdigest()
    candidate = dict(status, schema=1, artifacts=[
        {"name": "cut.txt", "size": len(body), "sha256": digest}])
    canonical = json.dumps(candidate, sort_keys=True, separators=(",", ":")).encode()
    candidate["manifest_id"] = hashlib.sha256(canonical).hexdigest()
    return candidate, status


def sample_trace():
    """Render observations only. No user or service state enters the HTML."""
    trace = replay()
    manifest, status = seal_sample()
    with TemporaryDirectory() as d:
        app = TeamService(d)
        request = dict(action="receive", room="internal", message_id="cut-1", text=trace["internal"]["text"])
        denied = app.command(dict(request, room="external"))
        first = app.command(request)
        same = TeamService(d).command(request)
        with closing(EventStore(str(Path(d) / "gateway.db"))) as db:
            case = trace["internal"]
            args = (case["request_id"], case["room"], case["body"])
            binding = plain_text_binding(*args)
            reserve = db.record_send_if_absent(*args, None, scope_hash=binding)
            again = db.record_send_if_absent(*args, None, scope_hash=binding)
        preview = {"project_id": "demo", "qa_status": "approved", "final_present": True,
                   "video_url": "https://example.org/sample.mp4", "approval_binding": "matched",
                   "reviewed_export": True, "artifact_version": "sha256:" + "b"*64}
        gate = evaluate_fast_gate(event_id="cut-1", chat="internal", is_echo=False,
                                  authorized=True, auth_reason="", triggered=True)
        trace["checks"] = {
            "external": denied["receipt"]["decision"], "gate": gate.verdict,
            "restart": first["case_id"] == same["case_id"], "reservation": reserve is not None and again is None,
            "attempt": bool(verify_forge_delivery_seal(manifest, status, "edit")),
            "wrong_attempt": bool(verify_forge_delivery_seal(manifest, dict(status, attempt_number=1), "edit")),
            "reviewed": is_reviewed_cut(preview, "demo"),
            "unbound": is_reviewed_cut(dict(preview, approval_binding="missing"), "demo"),
        }
        return trace


def render_team(template: str, *, hosted=False):
    data = json.dumps(sample_trace(), separators=(",", ":"), ensure_ascii=True).replace("<", r"\u003c")
    if hosted:
        template = template.replace(' nonce="__NONCE__"', '')
    return (template.replace("__TRACE__", data)
            .replace("__RECONNECT__", "reconnect.html" if hosted else "/reconnect")
            .replace("__ORIGIN__", "Pages snapshot" if hosted else "Local SQLite"))
