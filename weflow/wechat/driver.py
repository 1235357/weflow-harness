"""WeChatSuperDriver — Orchestrates UIA/Win32 backends, PopoutWindowManager, safety shield, and event store."""
from __future__ import annotations

import threading
import time
import uuid
from typing import Any

from .anchor import WeChatEventStore, fingerprint_item, tail_anchor
from .anti_ban import SafetyPolicy, WeChatSafetyShield
from .backends import WeChatBackend, Win32WeChatBackend
from .models import (
    ChatWindowInfo,
    ClientProfile,
    GatewayMode,
    WeChatError,
    WeChatPolicyViolation,
    WeChatWindowUnavailableError,
    list_capabilities,
    parse_member_count,
)


class PopoutWindowManager:
    """Identity-verified registry of independent WeChat popout chat windows."""

    def __init__(self, backend: WeChatBackend) -> None:
        self._backend = backend
        self._lock = threading.RLock()
        self._managed: dict[str, ChatWindowInfo] = {}

    def sync(self) -> dict[str, ChatWindowInfo]:
        live = self._backend.list_popout_windows()
        with self._lock:
            self._managed = {k: v for k, v in live.items()}
            return dict(self._managed)

    def open_popout(self, chat: str) -> ChatWindowInfo:
        win = self._backend.open_popout_window(chat)
        with self._lock:
            self._managed[chat] = win
        return win

    def close_popout(self, chat: str) -> dict[str, Any]:
        res = self._backend.close_popout_window(chat)
        with self._lock:
            self._managed.pop(chat, None)
        return res

    def status(self) -> dict[str, Any]:
        live = self.sync()
        return {
            "count": len(live),
            "managed": {k: v.to_dict() for k, v in live.items()},
        }


class WeChatSuperDriver:
    """Full-control, policy-governed Personal WeChat harness driver for autonomous agents."""

    def __init__(
        self,
        *,
        backend: WeChatBackend | None = None,
        shield: WeChatSafetyShield | None = None,
        policy: SafetyPolicy | None = None,
        store: WeChatEventStore | None = None,
        watch_chats: list[str] | None = None,
    ) -> None:
        self.backend = backend or Win32WeChatBackend()
        self.shield = shield or WeChatSafetyShield(policy)
        self.store = store or WeChatEventStore()
        self.popouts = PopoutWindowManager(self.backend)
        self.watch_chats: list[str] = list(watch_chats or [])
        self._lock = threading.RLock()
        self._baselines: dict[str, list[str]] = {}
        self._start_ts = time.time()

    def close(self) -> None:
        self.store.close()

    # ---- Mode & Telemetry ----

    def set_mode(self, mode: GatewayMode | str) -> dict[str, Any]:
        parsed = GatewayMode(str(mode))
        old = self.shield.policy.mode
        self.shield.policy.mode = parsed
        return {"mode": parsed.value, "previous": old.value}

    def pause(self) -> dict[str, Any]:
        return self.set_mode(GatewayMode.PAUSED)

    def probe(self) -> ClientProfile:
        return self.backend.detect_client()

    def health(self) -> dict[str, Any]:
        det = self.probe()
        return {
            "status": "ok" if det.running else "degraded",
            "wechat_running": det.running,
            "generation": det.generation.value,
            "version": det.version,
            "desktop_session_accessible": det.desktop_session_accessible,
            "db_access": det.db_access,
            "uptime_s": round(time.time() - self._start_ts, 2),
        }

    def status(self) -> dict[str, Any]:
        det = self.probe().to_dict()
        pol = self.shield.policy
        return {
            "driver": "weflow-wechat-superdriver",
            "uptime_s": round(time.time() - self._start_ts, 2),
            "wechat": det,
            "popout_windows": self.popouts.status(),
            "watch_chats": list(self.watch_chats),
            "queue": self.store.counts(),
            "policy": {
                "mode": pol.mode.value,
                "allow_send": pol.allow_send,
                "allow_all_chats": pol.allow_all_chats,
                "chat_whitelist": list(pol.chat_whitelist),
                "per_chat_limit": pol.per_chat_limit,
                "global_limit": pol.global_limit,
                "db_access": "disabled-by-policy",
            },
        }

    def list_capabilities(self, *, category: str | None = None) -> list[dict[str, Any]]:
        return list_capabilities(category=category)

    def issue_approval_token(self, action: str, target: str, approver: str) -> dict[str, Any]:
        return self.shield.issue_approval_token(action, target, approver)

    def audit_log(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.shield.audit_log(limit=limit)

    # ---- Read-Only Session & Receiver Surface ----

    def list_chats(self) -> dict[str, Any]:
        self.shield.check_and_consume("list_chats")
        raw = self.backend.list_chats()
        current = self.backend.current_chat()
        watched = set(self.watch_chats)
        items = []
        for entry in raw:
            title_raw = str(entry.get("chat_name") or "")
            base, cnt = parse_member_count(title_raw)
            items.append(
                {
                    "chat_name": base,
                    "raw_title": title_raw,
                    "member_count": cnt,
                    "is_current": title_raw == current or base == current,
                    "watched": title_raw in watched or base in watched,
                    "pinned": bool(entry.get("pinned", False)),
                    "muted": bool(entry.get("muted", False)),
                    "unread": int(entry.get("unread", 0)),
                    "class_name": entry.get("class_name", ""),
                    "source": "uia_session_list",
                }
            )
        return {"chats": items, "count": len(items), "current_chat": current}

    def get_current_chat(self) -> dict[str, Any]:
        self.shield.check_and_consume("get_current_chat")
        cur = self.backend.current_chat()
        if not cur:
            return {"ok": False, "current_chat": None}
        base, cnt = parse_member_count(cur)
        return {"ok": True, "current_chat": cur, "chat_name": base, "member_count": cnt, "watched": cur in self.watch_chats}

    def get_chat_info(self, chat: str) -> dict[str, Any]:
        self.shield.check_and_consume("get_chat_info", target=chat)
        listing = self.list_chats()["chats"]
        for c in listing:
            if c["raw_title"] == chat or c["chat_name"] == chat:
                return {"ok": True, **c}
        return {"ok": False, "chat_name": chat, "member_count": None, "detail": "chat not found in visible session list"}

    def read_visible_messages(self, chat: str, *, limit: int = 12) -> dict[str, Any]:
        self.shield.check_and_consume("read_visible_messages", target=chat)
        res = self.backend.read_visible_messages(chat)
        items = list(res.get("items") or [])[-max(1, min(limit, 50)) :]
        enriched = []
        for it in items:
            row = dict(it)
            row["fingerprint"] = fingerprint_item(row)
            enriched.append(row)
        return {"chat": chat, "messages": enriched, "count": len(enriched), "method": res.get("method", "uia")}

    def bootstrap_receiver(self, chats: list[str] | None = None) -> dict[str, Any]:
        targets = list(chats or self.watch_chats)
        bootstrapped: list[str] = []
        need_window: list[str] = []
        for ch in targets:
            try:
                res = self.read_visible_messages(ch, limit=30)
                fps = [m["fingerprint"] for m in res["messages"]]
                _, mode = tail_anchor([], fps)
                with self._lock:
                    self._baselines[ch] = fps
                bootstrapped.append(ch)
            except WeChatWindowUnavailableError:
                need_window.append(ch)
        return {"ok": not need_window, "bootstrapped": bootstrapped, "need_window": need_window}

    def poll_new_messages(self, chats: list[str] | None = None) -> dict[str, Any]:
        targets = list(chats or self.watch_chats)
        emitted: list[dict[str, Any]] = []
        reasons: dict[str, str] = {}
        for ch in targets:
            try:
                res = self.read_visible_messages(ch, limit=30)
            except WeChatWindowUnavailableError as exc:
                reasons[ch] = exc.code
                continue
            msgs = res["messages"]
            curr_fps = [m["fingerprint"] for m in msgs]
            with self._lock:
                prev_fps = self._baselines.get(ch, [])
                indices, reason = tail_anchor(prev_fps, curr_fps)
                self._baselines[ch] = curr_fps
            reasons[ch] = reason
            for idx in indices:
                m = msgs[idx]
                if m.get("is_self"):
                    continue
                ev = self.store.add_event(
                    chat=ch,
                    sender=str(m.get("sender") or ""),
                    text=str(m.get("content") or ""),
                    msg_type=str(m.get("msg_type") or "text"),
                    fingerprint=str(m.get("fingerprint") or ""),
                    raw=m,
                )
                emitted.append(ev)
        return {"events": emitted, "count": len(emitted), "reasons": reasons}

    # ---- Popout Window Management ----

    def open_popout_window(self, chat: str) -> dict[str, Any]:
        self.shield.check_and_consume("open_popout_window", target=chat)
        win = self.popouts.open_popout(chat)
        return {"ok": True, **win.to_dict()}

    def close_popout_window(self, chat: str) -> dict[str, Any]:
        self.shield.check_and_consume("close_popout_window", target=chat, authorize_chat_check=False)
        return self.popouts.close_popout(chat)

    def list_popout_windows(self) -> dict[str, Any]:
        self.shield.check_and_consume("list_popout_windows")
        return self.popouts.status()

    # ---- Messaging & Media Writes ----

    def send_text(
        self,
        chat: str,
        text: str,
        *,
        at: list[str] | None = None,
        client_request_id: str | None = None,
        dry_run: bool = False,
        allow_foreground: bool = False,
    ) -> dict[str, Any]:
        req_id = client_request_id or str(uuid.uuid4())
        existing = self.store.get_send_record(req_id)
        if existing is not None:
            return {
                "request_id": req_id,
                "status": existing["status"],
                "duplicate": True,
                "method": existing["method"],
                "delivered_at": existing["delivered_at"],
                "error": existing["error"],
            }

        action = "send_mention" if at else "send_text"
        self.shield.check_and_consume(action, target=chat, dry_run=dry_run)
        if dry_run:
            rec = self.store.record_send(req_id, chat, text, at, status="dry_run", method="dry_run")
            return {"request_id": req_id, "status": "dry_run", "duplicate": False, "detail": "dry-run validated", "record": rec}

        if self.shield.policy.mode == GatewayMode.INTERACTIVE:
            allow_foreground = True

        res = self.backend.send_text(chat, text, at=at, allow_foreground=allow_foreground)
        rec = self.store.record_send(req_id, chat, text, at, status="sent", method=str(res.get("method", "uia")))
        return {
            "request_id": req_id,
            "status": "sent",
            "duplicate": False,
            "method": rec["method"],
            "message_id": res.get("message_id", ""),
            "delivered_at": rec["delivered_at"],
            "error": "",
        }

    def send_image(self, chat: str, image_path: str, *, caption: str = "", allow_foreground: bool = False, dry_run: bool = False) -> dict[str, Any]:
        self.shield.check_and_consume("send_image", target=chat, dry_run=dry_run)
        if dry_run:
            return {"status": "dry_run", "chat": chat, "image_path": image_path}
        return self.backend.send_media(chat, image_path, kind="image", caption=caption, allow_foreground=allow_foreground)

    def send_file(self, chat: str, file_path: str, *, caption: str = "", allow_foreground: bool = False, dry_run: bool = False) -> dict[str, Any]:
        self.shield.check_and_consume("send_file", target=chat, dry_run=dry_run)
        if dry_run:
            return {"status": "dry_run", "chat": chat, "file_path": file_path}
        return self.backend.send_media(chat, file_path, kind="file", caption=caption, allow_foreground=allow_foreground)

    def send_mention(self, chat: str, text: str, at: list[str], **kw: Any) -> dict[str, Any]:
        if not at:
            raise WeChatError("send_mention requires at least one member in `at`", status_code=422, code="invalid_mention")
        return self.send_text(chat, text, at=at, **kw)

    def quote_reply(self, chat: str, target_msg_id: str, text: str, *, allow_foreground: bool = False) -> dict[str, Any]:
        self.shield.check_and_consume("quote_reply", target=chat)
        return self.backend.quote_reply(chat, target_msg_id, text, allow_foreground=allow_foreground)

    def forward_message(self, source_chat: str, target_chat: str, msg_id: str) -> dict[str, Any]:
        self.shield.check_and_consume("forward_message", target=target_chat)
        return self.backend.forward_message(source_chat, target_chat, msg_id)

    def recall_message(self, chat: str, msg_id: str, *, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("recall_message", target=chat, approval_token=approval_token)
        return self.backend.recall_message(chat, msg_id)

    def read_voice_to_text(self, chat: str, msg_id: str) -> dict[str, Any]:
        self.shield.check_and_consume("read_voice_to_text", target=chat)
        return self.backend.read_voice_to_text(chat, msg_id)

    def download_media(self, chat: str, msg_id: str, dest_dir: str) -> dict[str, Any]:
        self.shield.check_and_consume("download_media", target=chat)
        return self.backend.download_media(chat, msg_id, dest_dir)

    # ---- Session Pin/Mute/Read ----

    def pin_chat(self, chat: str, *, pinned: bool = True) -> dict[str, Any]:
        self.shield.check_and_consume("pin_chat", target=chat)
        return self.backend.pin_chat(chat, pinned=pinned)

    def mute_chat(self, chat: str, *, muted: bool = True) -> dict[str, Any]:
        self.shield.check_and_consume("mute_chat", target=chat)
        return self.backend.mute_chat(chat, muted=muted)

    def mark_read(self, chat: str) -> dict[str, Any]:
        self.shield.check_and_consume("mark_read", target=chat)
        return self.backend.mark_read(chat)

    # ---- Contacts, Friend Requests, Groups ----

    def list_contacts(self, *, query: str = "") -> list[dict[str, Any]]:
        self.shield.check_and_consume("list_contacts", target=query)
        return self.backend.list_contacts(query=query)

    def update_contact_remark(self, contact_id: str, remark: str, *, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("update_contact_remark", target=contact_id, approval_token=approval_token, authorize_chat_check=False)
        return self.backend.update_contact_remark(contact_id, remark)

    def list_friend_requests(self) -> list[dict[str, Any]]:
        self.shield.check_and_consume("list_friend_requests")
        return self.backend.list_friend_requests()

    def accept_friend_request(self, request_id: str, *, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("accept_friend_request", target=request_id, approval_token=approval_token, authorize_chat_check=False)
        return self.backend.accept_friend_request(request_id)

    def send_friend_request(self, user_query: str, *, greeting: str = "", approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("send_friend_request", target=user_query, approval_token=approval_token, authorize_chat_check=False)
        return self.backend.send_friend_request(user_query, greeting=greeting)

    def create_group(self, members: list[str], *, name: str = "", approval_token: str) -> dict[str, Any]:
        target = name or ",".join(members)
        self.shield.check_and_consume("create_group", target=target, approval_token=approval_token, authorize_chat_check=False)
        return self.backend.create_group(members, name=name)

    def invite_to_group(self, group: str, member: str, *, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("invite_to_group", target=group, approval_token=approval_token)
        return self.backend.manage_group_member(group, member, action="invite")

    def remove_from_group(self, group: str, member: str, *, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("remove_from_group", target=group, approval_token=approval_token)
        return self.backend.manage_group_member(group, member, action="remove")

    def rename_group(self, group: str, name: str, *, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("rename_group", target=group, approval_token=approval_token)
        return self.backend.set_group_topic_or_notice(group, name=name)

    def set_group_announcement(self, group: str, announcement: str, *, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("set_group_announcement", target=group, approval_token=approval_token)
        return self.backend.set_group_topic_or_notice(group, announcement=announcement)

    def leave_group(self, group: str, *, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("leave_group", target=group, approval_token=approval_token)
        return self.backend.leave_group(group)

    # ---- Moments ----

    def read_moments(self, *, limit: int = 10) -> list[dict[str, Any]]:
        self.shield.check_and_consume("read_moments")
        return self.backend.read_moments(limit=limit)

    def like_moment(self, post_id: str) -> dict[str, Any]:
        self.shield.check_and_consume("like_moment", target=post_id, authorize_chat_check=False)
        return self.backend.like_moment(post_id)

    def comment_moment(self, post_id: str, comment: str) -> dict[str, Any]:
        self.shield.check_and_consume("comment_moment", target=post_id, authorize_chat_check=False)
        return self.backend.comment_moment(post_id, comment)

    def publish_moment(self, text: str, *, image_paths: list[str] | None = None, approval_token: str) -> dict[str, Any]:
        self.shield.check_and_consume("publish_moment", target="moments", approval_token=approval_token, authorize_chat_check=False)
        return self.backend.publish_moment(text, image_paths=image_paths)

    # ---- Financial Redlines (Always Hard-Blocked) ----

    def send_red_packet(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self.shield.check_and_consume("send_red_packet", target=str(kwargs.get("chat", "")))
        raise WeChatPolicyViolation("Unreachable financial block")

    def send_transfer(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self.shield.check_and_consume("send_transfer", target=str(kwargs.get("chat", "")))
        raise WeChatPolicyViolation("Unreachable financial block")

    def accept_transfer(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self.shield.check_and_consume("accept_transfer", target=str(kwargs.get("chat", "")))
        raise WeChatPolicyViolation("Unreachable financial block")
