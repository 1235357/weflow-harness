"""Offline group reply decisions and quote checks for structured ingress events."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import json
import re
import sqlite3
from typing import Callable, Iterable, Mapping

from .ingress import Ingress, Message, Receipt


@dataclass(frozen=True)
class Response:
    """The classifier adapter owns its deadline. Body is JSON or an already parsed object."""
    status: int
    body: object = None


Classifier = Callable[[str], Response]


@dataclass(frozen=True)
class Decision:
    message: Message
    join: bool
    reason: str
    attempts: tuple[str, ...] = ()


@dataclass(frozen=True)
class Editor:
    """Observations from an independent adapter, never a command to the desktop."""
    account_id: str
    room_id: str
    window_id: str
    ready: bool
    menu_open: bool
    owner_active: bool
    draft_present: bool
    preview_id: str | None = None

    def usable(self, message: Message) -> bool:
        return (
            self.account_id == message.account_id and self.room_id == message.room_id
            and isinstance(self.window_id, str) and bool(self.window_id.strip())
            and self.ready is True and self.menu_open is False
            and self.owner_active is False and self.draft_present is False
        )


@dataclass(frozen=True)
class QuotePlan:
    """A proposed action before composing. No option initiates delivery."""
    mode: str
    reason: str
    editor: Editor
    target: Message | None = None

    def preview_matches(self, observed: Editor) -> bool:
        """Check the selected bubble before inserting any draft."""
        return (
            self.mode == "quote" and self.target is not None
            and observed.window_id == self.editor.window_id
            and observed.usable(self.target) and observed.preview_id == self.target.message_id
        )


_QUESTION = re.compile(r"[?？]|吗|怎么|什么|为什么|如何|是否|能否|能不能")
_QUOTE = re.compile(r"引用|\bquote\b|回复(?:上面|刚才|那条|这条)|回上面|针对上面|https?://", re.I)
_PLACEHOLDER = re.compile(r"\[(?:sticker|image|video|voice|表情|动画表情|图片|视频|语音)\]", re.I)


def _unique_keys(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError("Duplicate classifier key")
        values[key] = value
    return values


def _classify(classifier: Classifier, text: str) -> str:
    try:
        result = classifier(text[:500])
    except TimeoutError:
        return "timeout"
    except ConnectionError:
        return "connection_error"
    except Exception:
        return "adapter_error"
    if not isinstance(result, Response) or type(result.status) is not int:
        return "invalid_response"
    if 500 <= result.status < 600:
        return "server_error"
    if result.status != 200:
        return "http_rejected"
    body = result.body
    if isinstance(body, str):
        try:
            body = json.loads(body, object_pairs_hook=_unique_keys)
        except (ValueError, RecursionError):
            return "invalid_response"
    if type(body) is not dict or type(body.get("join")) is not bool:
        return "invalid_response"
    return "approved" if body["join"] else "declined"


class ReplyPolicy:
    """Evaluate a fresh ingress receipt. Autonomous participation is opt-in per internal room."""

    def __init__(self, inbox: Ingress, *, primary: Classifier | None = None,
                 fallback: Classifier | None = None,
                 autonomous: Mapping[tuple[str, str], Iterable[str]] | None = None):
        self.inbox = inbox
        self.primary = primary
        self.fallback = fallback
        self._topics = {}
        for scope, terms in (autonomous or {}).items():
            if not inbox._room(*scope).internal:
                raise PermissionError("Autonomous replies require an internal room")
            if isinstance(terms, str):
                raise ValueError("Supply a sequence of project terms")
            terms = tuple(terms)
            if any(not isinstance(term, str) or not term.strip() for term in terms):
                raise ValueError("Invalid project term")
            self._topics[scope] = tuple(term.strip().casefold() for term in terms)

    def evaluate(self, message: Message, receipt: Receipt, *, forwarded: bool = False) -> Decision:
        """Call once per observation with its exact receipt from ingest or observe."""
        scope = (message.account_id, message.room_id)
        room = self.inbox._room(*scope)
        route = room.route(message)
        with closing(sqlite3.connect(self.inbox.path)) as db:
            prior = self.inbox._prior(db, message)
        if prior is None or (receipt.message_id, receipt.event_id, receipt.decision) != (
                prior.message_id, prior.event_id, prior.decision):
            raise ValueError("Unmatched ingress receipt")
        if receipt.duplicate is not False:
            return Decision(message, False, "duplicate")
        if receipt.decision == "baseline":
            return Decision(message, False, "baseline")
        if forwarded is not False:
            return Decision(message, False, "forwarded")
        if route != receipt.decision:
            return Decision(message, False, "route_changed")
        if route == "assistant":
            return Decision(message, True, "addressed")
        if route != "unaddressed":
            return Decision(message, False, route)
        if not room.internal or scope not in self._topics:
            return Decision(message, False, "autonomous_disabled")
        text = message.text.strip()
        if len("".join(text.split())) < 4 or not any(ch.isalnum() for ch in text):
            return Decision(message, False, "noise")
        if not _QUESTION.search(text) and not any(term in text.casefold() for term in self._topics[scope]):
            return Decision(message, False, "no_signal")
        if self.primary is None:
            return Decision(message, False, "unavailable")
        attempts = [_classify(self.primary, text)]
        if attempts[0] in ("timeout", "connection_error", "server_error") and self.fallback is not None:
            attempts.append(_classify(self.fallback, text))
        return Decision(message, attempts[-1] == "approved", attempts[-1], tuple(attempts))

    def plan_quote(self, decision: Decision, visible: Iterable[Message], editor: Editor, *,
                   segment_index: int = 0, intervening_count: int = 0) -> QuotePlan:
        """Check a group quote before the first segment, with no plain retry after an uncertain call."""
        if any(type(n) is not int or n < 0 for n in (segment_index, intervening_count)):
            raise ValueError("Counts must be nonnegative integers")
        msg = decision.message
        scope = (msg.account_id, msg.room_id)
        room = self.inbox._room(*scope)
        route = room.route(msg)
        direct = decision.reason == "addressed" and route == "assistant"
        autonomous = (decision.reason == "approved" and route == "unaddressed"
                      and room.internal and scope in self._topics)
        if decision.join is not True or not (direct or autonomous):
            return QuotePlan("blocked", "silent", editor)
        if not editor.usable(msg) or editor.preview_id is not None:
            return QuotePlan("blocked", "editor_unverified", editor)
        if segment_index:
            return QuotePlan("plain", "later_segment", editor)
        text = msg.text.strip()
        if _PLACEHOLDER.fullmatch(text) or sum(ch.isalnum() for ch in text) < 2:
            return QuotePlan("plain", "unquotable", editor)
        if not (autonomous or intervening_count or _QUOTE.search(text)):
            return QuotePlan("plain", "immediate_reply", editor)
        try:
            target = self.inbox.quote_target(*scope, visible, message_id=msg.message_id, text=msg.text)
        except (ValueError, PermissionError):
            return QuotePlan("blocked", "unverified_quote_target", editor)
        if target != msg:
            return QuotePlan("blocked", "message_changed", editor)
        return QuotePlan("quote", "verified_target", editor, target)
