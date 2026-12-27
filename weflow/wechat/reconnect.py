"""Recover one addressed, chronological group window for the owner-operated desk."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import time

from .echo import EchoIngress, _parse, _time
from .conversation import is_echo_apology_meta_text, is_peer_closing_pleasantry
from .ingress import Message, _identifier


def _id(value):
    _identifier(value)
    if len(value) > 100:
        raise ValueError("Expected an ID of up to 100 characters")
    return value


def _when(value, now):
    if type(value) is not int or not 0 <= value <= now:
        raise ValueError("Expected a past Unix timestamp in seconds")
    return value


@dataclass(frozen=True)
class BatchPlan:
    anchor_id: str | None
    text: str
    decisions: list[dict]
    replayed: bool


def _sent_replies(answers, room, now):
    """Use explicit adapter relationships. Similar wording doesn't identify a reply."""
    if not isinstance(answers, list) or len(answers) > 30:
        raise ValueError("Expected up to 30 reply records")
    sent = {}
    for record in answers:
        if (not isinstance(record, dict) or set(record) != {"reply_to", "room", "status", "at"}
                or record["status"] not in ("queued", "sending", "partial", "sent", "failed", "unknown", "dry_run")):
            raise ValueError("Invalid reply record")
        key = _id(record["reply_to"])
        at = _when(record["at"], now)
        if room == _id(record["room"]) and record["status"] == "sent":
            sent[key] = max(sent.get(key, 0), at)
    return sent


class ReconnectInbox(EchoIngress):
    """Persist the plan and input hash together. A retry can complete the case write."""

    def __init__(self, path, rooms, *, clock=time.time):
        super().__init__(path, rooms, clock=clock)
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ingress_batches (
                account TEXT NOT NULL, room TEXT NOT NULL, batch TEXT NOT NULL,
                digest BLOB NOT NULL, decisions TEXT NOT NULL,
                PRIMARY KEY(account,room,batch))""")

    def _decide(self, db, policy, msg, at, sent, now):
        if self._prior(db, msg):
            return "already_seen"
        decision = policy.route(msg)
        if decision != "worker":
            return decision
        if self._matches(db, msg.account_id, msg.room_id, msg.text, 7200):
            return "outbound_echo_candidate"
        body, _, author = _parse(msg.text)
        if not author and (body.rstrip("!.。！") in ("ok", "thanks")
                           or is_peer_closing_pleasantry(msg.text)):
            return "chatter"
        if now - at > 1800:
            return "stale"
        if sent.get(msg.message_id, 0) > at:
            return "already_answered"
        return "included"

    def check_draft(self, account, room, source, draft):
        """Recheck a potential echo just before composing, without calling a sender."""
        self._room(account, room)
        if not isinstance(draft, str) or not draft.strip() or len(draft) > 4096:
            raise ValueError("Expected a short draft")
        if self.is_recent_outbound_echo(account, room, source):
            return "outbound_echo_candidate"
        if is_echo_apology_meta_text(draft):
            return "hold_meta_reply"
        return "review"

    def plan_batch(self, account, sender, fields):
        """Trusted desk inputs have one account, sender, room and configured addressee."""
        required = {"room", "batch_id", "messages"}
        if not required <= fields.keys() <= (required | {"answers"}):
            raise ValueError("Expected one room, batch ID, messages and optional answers")
        room = _id(fields["room"])
        key = (account, room, _id(fields["batch_id"]))
        policy = self._room(account, room)
        now = _time(self.clock())
        records = fields["messages"]
        if not isinstance(records, list) or not 1 <= len(records) <= 30 or not policy.worker_id:
            raise ValueError("Expected 1 to 30 addressed messages")
        sent = _sent_replies(fields.get("answers", []), room, now)
        rows = {}
        last = 0
        for record in records:
            if not isinstance(record, dict) or set(record) != {"message_id", "text", "at"}:
                raise ValueError("Expected message ID, text and timestamp")
            msg = Message(account, room, _id(record["message_id"]), sender, record["text"], policy.worker_id)
            at = _when(record["at"], now)
            if at < last or msg.message_id in rows or len(msg.text) > 4096:
                raise ValueError("Expected unique, ordered messages of up to 4096 characters")
            rows[msg.message_id] = msg, at
            last = at

        raw = json.dumps([sender, policy.worker_id, fields], sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(raw.encode()).digest()
        with self._transaction() as db:
            previous = db.execute("""SELECT digest,decisions FROM ingress_batches
                WHERE account=? AND room=? AND batch=?""", key).fetchone()
            if previous:
                if previous[0] != digest:
                    raise ValueError("Conflicting batch replay")
                decisions = json.loads(previous[1])
            else:
                decisions = []
                for mid, (msg, at) in rows.items():
                    reason = self._decide(db, policy, msg, at, sent, now)
                    if reason != "already_seen":
                        # One plan owns the whole batch. No per-message event is enqueued.
                        self._store(db, msg, reason)
                    decisions.append({"message_id": mid, "reason": reason})
                db.execute("INSERT INTO ingress_batches VALUES (?,?,?,?,?)",
                           (*key, digest, json.dumps(decisions, separators=(",", ":"))))

            selected = [rows[x["message_id"]][0] for x in decisions if x["reason"] == "included"]
            if any(policy.route(msg) != "worker" for msg in selected):
                raise PermissionError("The room policy has changed")
            text = "\n\n".join(msg.text for msg in selected)
            if len(text) > 4096:
                raise ValueError("Split the window into smaller batches")
            return BatchPlan(selected[-1].message_id if selected else None, text, decisions, bool(previous))
