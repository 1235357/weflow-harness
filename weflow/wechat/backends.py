"""Pluggable WeChat UIA/Win32 backends: stateful MockWeChatBackend & pure-Windows Win32WeChatBackend.

Strictly enforces zero local SQLite DB reads, zero SQLCipher key extraction, and zero DLL/memory injection.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .models import (
    ChatWindowInfo,
    ClientProfile,
    WeChatCapabilityUnsupportedError,
    WeChatGeneration,
    WeChatWindowUnavailableError,
    parse_member_count,
)

WM_CLOSE = 0x0010
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
VK_RETURN = 0x0D

_UIA_LOCK = threading.Lock()


class WeChatBackend(ABC):
    """Abstract control plane backend implemented by ``MockWeChatBackend`` and ``Win32WeChatBackend``."""

    @abstractmethod
    def detect_client(self) -> ClientProfile: ...

    @abstractmethod
    def list_chats(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def current_chat(self) -> str | None: ...

    @abstractmethod
    def read_visible_messages(self, chat: str, *, allow_ocr_fallback: bool = True) -> dict[str, Any]: ...

    @abstractmethod
    def send_text(self, chat: str, text: str, *, at: list[str] | None = None, allow_foreground: bool = False) -> dict[str, Any]: ...

    @abstractmethod
    def send_media(self, chat: str, file_path: str, *, kind: str = "file", caption: str = "", allow_foreground: bool = False) -> dict[str, Any]: ...

    @abstractmethod
    def quote_reply(self, chat: str, target_msg_id: str, text: str, *, allow_foreground: bool = False) -> dict[str, Any]: ...

    @abstractmethod
    def forward_message(self, source_chat: str, target_chat: str, msg_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def recall_message(self, chat: str, msg_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def read_voice_to_text(self, chat: str, msg_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def download_media(self, chat: str, msg_id: str, dest_dir: str) -> dict[str, Any]: ...

    @abstractmethod
    def open_popout_window(self, chat: str) -> ChatWindowInfo: ...

    @abstractmethod
    def close_popout_window(self, chat: str) -> dict[str, Any]: ...

    @abstractmethod
    def list_popout_windows(self) -> dict[str, ChatWindowInfo]: ...

    @abstractmethod
    def pin_chat(self, chat: str, *, pinned: bool = True) -> dict[str, Any]: ...

    @abstractmethod
    def mute_chat(self, chat: str, *, muted: bool = True) -> dict[str, Any]: ...

    @abstractmethod
    def mark_read(self, chat: str) -> dict[str, Any]: ...

    @abstractmethod
    def list_contacts(self, *, query: str = "") -> list[dict[str, Any]]: ...

    @abstractmethod
    def update_contact_remark(self, contact_id: str, remark: str) -> dict[str, Any]: ...

    @abstractmethod
    def list_friend_requests(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def accept_friend_request(self, request_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def send_friend_request(self, user_query: str, greeting: str = "") -> dict[str, Any]: ...

    @abstractmethod
    def create_group(self, members: list[str], *, name: str = "") -> dict[str, Any]: ...

    @abstractmethod
    def manage_group_member(self, group: str, member: str, *, action: str) -> dict[str, Any]: ...

    @abstractmethod
    def set_group_topic_or_notice(self, group: str, *, name: str | None = None, announcement: str | None = None) -> dict[str, Any]: ...

    @abstractmethod
    def leave_group(self, group: str) -> dict[str, Any]: ...

    @abstractmethod
    def read_moments(self, *, limit: int = 10) -> list[dict[str, Any]]: ...

    @abstractmethod
    def like_moment(self, post_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def comment_moment(self, post_id: str, comment: str) -> dict[str, Any]: ...

    @abstractmethod
    def publish_moment(self, text: str, *, image_paths: list[str] | None = None) -> dict[str, Any]: ...


class MockWeChatBackend(WeChatBackend):
    """Stateful high-fidelity simulator of WeChat 4.2.x Qt + Win32 popouts for deterministic offline tests."""

    def __init__(self, *, active_chat: str = "测试群(5)", popouts: list[str] | None = None) -> None:
        self._lock = threading.RLock()
        self.active_chat: str | None = active_chat
        self.generation = WeChatGeneration.WECHAT_4X_QT
        self.version = "4.2.1.11"
        self.chats: dict[str, dict[str, Any]] = {
            "测试群(5)": {"pinned": False, "muted": False, "unread": 0},
            "文件传输助手": {"pinned": True, "muted": False, "unread": 0},
            "客户VIP群(12)": {"pinned": False, "muted": False, "unread": 2},
        }
        self.popouts: dict[str, ChatWindowInfo] = {}
        for idx, c in enumerate(popouts or ["测试群(5)"], start=1):
            base, cnt = parse_member_count(c)
            self.popouts[c] = ChatWindowInfo(
                chat=c,
                hwnd=91000 + idx,
                title=c,
                uia_class="mmui::ChatSingleWindow",
                automation_id=f"ChatSingleWindow_mock_{idx}",
                minimized=True,
                is_popout=True,
                member_count=cnt,
            )
            self.chats.setdefault(c, {"pinned": False, "muted": False, "unread": 0})
        self.messages: dict[str, list[dict[str, Any]]] = {
            "测试群(5)": [
                {"message_id": "m1", "sender": "Alice", "content": "欢迎来到测试群", "msg_type": "text", "class_name": "mmui::ChatTextItemView", "name": "Alice: 欢迎来到测试群", "is_self": False},
                {"message_id": "m2", "sender": "Bob", "content": "[语音 3\"]", "msg_type": "voice", "voice_transcript": "请发一份最新报价", "class_name": "mmui::ChatVoiceItemView", "name": "Bob: [语音 3\"]", "is_self": False},
            ],
            "文件传输助手": [
                {"message_id": "m3", "sender": "Me", "content": "baseline", "msg_type": "text", "class_name": "mmui::ChatTextItemView", "name": "Me: baseline", "is_self": True},
            ],
            "客户VIP群(12)": [
                {"message_id": "m4", "sender": "ClientA", "content": "样品何时发出？", "msg_type": "text", "class_name": "mmui::ChatTextItemView", "name": "ClientA: 样品何时发出？", "is_self": False},
            ],
        }
        self.contacts: dict[str, dict[str, Any]] = {
            "c_alice": {"contact_id": "c_alice", "nickname": "Alice", "remark": "Alice-Ops", "wxid_masked": "wxid_***a1", "is_group": False, "tags": ["team"]},
            "c_bob": {"contact_id": "c_bob", "nickname": "Bob", "remark": "", "wxid_masked": "wxid_***b2", "is_group": False, "tags": []},
        }
        self.friend_requests: dict[str, dict[str, Any]] = {
            "fr_01": {"request_id": "fr_01", "nickname": "Dr. Lin", "verify_msg": "NWU Lab collaboration", "status": "pending"}
        }
        self.outbound_friend_requests: list[dict[str, Any]] = []
        self.groups: dict[str, dict[str, Any]] = {
            "测试群(5)": {"members": ["Me", "Alice", "Bob"], "announcement": "Initial rules"}
        }
        self.moments: list[dict[str, Any]] = [
            {"post_id": "mom_1", "author": "Alice", "text": "Bene2Luxe showroom live", "media_count": 3, "liked_by_self": False, "comments": [], "created_at": time.time()}
        ]

    def inject_incoming_message(self, chat: str, sender: str, text: str, *, msg_type: str = "text") -> dict[str, Any]:
        with self._lock:
            msg_id = f"m_{uuid.uuid4().hex[:8]}"
            item = {
                "message_id": msg_id,
                "sender": sender,
                "content": text,
                "msg_type": msg_type,
                "class_name": "mmui::ChatTextItemView",
                "name": f"{sender}: {text}",
                "is_self": False,
                "timestamp": time.time(),
            }
            self.messages.setdefault(chat, []).append(item)
            self.chats.setdefault(chat, {"pinned": False, "muted": False, "unread": 0})
            self.chats[chat]["unread"] += 1
            return item

    def detect_client(self) -> ClientProfile:
        with self._lock:
            wins = [w.to_dict() for w in self.popouts.values()]
            return ClientProfile(
                running=True,
                generation=self.generation,
                version=self.version,
                exe_path=r"C:\Program Files\Tencent\Weixin\Weixin.exe",
                pids=[42420],
                main_hwnd=90001,
                main_class="Qt51514QWindowIcon",
                main_title="Weixin",
                popout_count=len(self.popouts),
                windows=wins,
                desktop_session_accessible=True,
                hint="MockWeChatBackend ready",
            )

    def list_chats(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {"chat_name": k, "class_name": "mmui::SessionCell", **v}
                for k, v in self.chats.items()
            ]

    def current_chat(self) -> str | None:
        with self._lock:
            return self.active_chat

    def read_visible_messages(self, chat: str, *, allow_ocr_fallback: bool = True) -> dict[str, Any]:
        with self._lock:
            if chat not in self.popouts and self.active_chat != chat:
                raise WeChatWindowUnavailableError(
                    f"chat_mismatch: {chat!r} has no popout window and main active_chat={self.active_chat!r}",
                    status_code=409,
                    code="chat_mismatch",
                )
            items = [dict(m) for m in self.messages.get(chat, [])[-15:]]
            return {"chat": chat, "items": items, "method": "popout_window" if chat in self.popouts else "main_background"}

    def _require_send_target(self, chat: str, *, allow_foreground: bool) -> str:
        if chat in self.popouts:
            return "popout_window"
        if self.active_chat == chat:
            return "background"
        if allow_foreground:
            self.active_chat = chat
            self.chats.setdefault(chat, {"pinned": False, "muted": False, "unread": 0})
            return "foreground(allow_foreground=true)"
        raise WeChatWindowUnavailableError(
            f"background send unavailable for {chat!r}; open popout or pass allow_foreground=True",
            status_code=409,
            code="window_unavailable",
        )

    def send_text(self, chat: str, text: str, *, at: list[str] | None = None, allow_foreground: bool = False) -> dict[str, Any]:
        with self._lock:
            method = self._require_send_target(chat, allow_foreground=allow_foreground)
            rendered = (" ".join(f"@{u}" for u in at) + " " + text).strip() if at else text
            msg = {
                "message_id": f"m_{uuid.uuid4().hex[:8]}",
                "sender": "Me",
                "content": rendered,
                "msg_type": "text",
                "class_name": "mmui::ChatTextItemView",
                "name": f"Me: {rendered}",
                "is_self": True,
                "timestamp": time.time(),
            }
            self.messages.setdefault(chat, []).append(msg)
            return {"sent": True, "method": method, "message_id": msg["message_id"], "text": rendered}

    def send_media(self, chat: str, file_path: str, *, kind: str = "file", caption: str = "", allow_foreground: bool = False) -> dict[str, Any]:
        with self._lock:
            method = self._require_send_target(chat, allow_foreground=allow_foreground)
            msg = {
                "message_id": f"m_{uuid.uuid4().hex[:8]}",
                "sender": "Me",
                "content": caption or Path(file_path).name,
                "msg_type": kind,
                "media_path": file_path,
                "class_name": "mmui::ChatImageItemView" if kind == "image" else "mmui::ChatFileItemView",
                "name": f"Me: [{kind}] {Path(file_path).name}",
                "is_self": True,
                "timestamp": time.time(),
            }
            self.messages.setdefault(chat, []).append(msg)
            return {"sent": True, "method": method, "message_id": msg["message_id"], "kind": kind, "file_path": file_path}

    def quote_reply(self, chat: str, target_msg_id: str, text: str, *, allow_foreground: bool = False) -> dict[str, Any]:
        with self._lock:
            method = self._require_send_target(chat, allow_foreground=allow_foreground)
            target = next((m for m in self.messages.get(chat, []) if m["message_id"] == target_msg_id), None)
            if target is None:
                raise WeChatWindowUnavailableError(f"Message {target_msg_id!r} not visible in {chat!r}", status_code=409, code="message_not_found")
            msg = {
                "message_id": f"m_{uuid.uuid4().hex[:8]}",
                "sender": "Me",
                "content": text,
                "quoted_preview": str(target.get("content", ""))[:80],
                "msg_type": "quote",
                "class_name": "mmui::ChatReferItemView",
                "name": f"Me: {text} [ref:{target.get('sender')}]",
                "is_self": True,
                "timestamp": time.time(),
            }
            self.messages[chat].append(msg)
            return {"sent": True, "method": method, "message_id": msg["message_id"], "quoted_msg_id": target_msg_id}

    def forward_message(self, source_chat: str, target_chat: str, msg_id: str) -> dict[str, Any]:
        with self._lock:
            src = next((m for m in self.messages.get(source_chat, []) if m["message_id"] == msg_id), None)
            if src is None:
                raise WeChatWindowUnavailableError(f"Message {msg_id!r} not found in {source_chat!r}", status_code=409, code="message_not_found")
            fwd = dict(src)
            fwd["message_id"] = f"m_{uuid.uuid4().hex[:8]}"
            fwd["sender"] = "Me"
            fwd["is_self"] = True
            fwd["name"] = f"Me: {fwd['content']}"
            self.messages.setdefault(target_chat, []).append(fwd)
            return {"forwarded": True, "source_chat": source_chat, "target_chat": target_chat, "new_message_id": fwd["message_id"]}

    def recall_message(self, chat: str, msg_id: str) -> dict[str, Any]:
        with self._lock:
            msgs = self.messages.get(chat, [])
            for idx, m in enumerate(msgs):
                if m["message_id"] == msg_id:
                    if not m.get("is_self"):
                        raise WeChatCapabilityUnsupportedError("Cannot recall message sent by another participant", status_code=400, code="not_author")
                    msgs.pop(idx)
                    return {"recalled": True, "chat": chat, "message_id": msg_id}
            raise WeChatWindowUnavailableError(f"Message {msg_id!r} not found in {chat!r}", status_code=409, code="message_not_found")

    def read_voice_to_text(self, chat: str, msg_id: str) -> dict[str, Any]:
        with self._lock:
            target = next((m for m in self.messages.get(chat, []) if m["message_id"] == msg_id), None)
            if target is None or target.get("msg_type") != "voice":
                raise WeChatWindowUnavailableError(f"Voice message {msg_id!r} not visible in {chat!r}", status_code=409, code="voice_not_found")
            transcript = target.get("voice_transcript") or "[empty voice transcript]"
            return {"chat": chat, "message_id": msg_id, "transcript": transcript, "method": "uia_voice_transcribe"}

    def download_media(self, chat: str, msg_id: str, dest_dir: str) -> dict[str, Any]:
        with self._lock:
            target = next((m for m in self.messages.get(chat, []) if m["message_id"] == msg_id), None)
            if target is None:
                raise WeChatWindowUnavailableError(f"Media message {msg_id!r} not found", status_code=409, code="media_not_found")
            out_dir = Path(dest_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            out_file = out_dir / f"{msg_id}_{Path(target.get('media_path') or 'attachment.txt').name}"
            out_file.write_text(str(target.get("content") or "media"), encoding="utf-8")
            return {"chat": chat, "message_id": msg_id, "saved_path": str(out_file)}

    def open_popout_window(self, chat: str) -> ChatWindowInfo:
        with self._lock:
            if chat in self.popouts:
                return self.popouts[chat]
            _, cnt = parse_member_count(chat)
            win = ChatWindowInfo(
                chat=chat,
                hwnd=91000 + len(self.popouts) + 1,
                title=chat,
                uia_class="mmui::ChatSingleWindow",
                automation_id=f"ChatSingleWindow_mock_{len(self.popouts)+1}",
                minimized=True,
                is_popout=True,
                member_count=cnt,
            )
            self.popouts[chat] = win
            self.chats.setdefault(chat, {"pinned": False, "muted": False, "unread": 0})
            return win

    def close_popout_window(self, chat: str) -> dict[str, Any]:
        with self._lock:
            removed = self.popouts.pop(chat, None)
            if removed is None:
                raise WeChatWindowUnavailableError(f"No popout window for {chat!r}", status_code=404, code="no_popout_window")
            return {"ok": True, "chat": chat, "closed_hwnd": removed.hwnd}

    def list_popout_windows(self) -> dict[str, ChatWindowInfo]:
        with self._lock:
            return dict(self.popouts)

    def pin_chat(self, chat: str, *, pinned: bool = True) -> dict[str, Any]:
        with self._lock:
            self.chats.setdefault(chat, {"pinned": False, "muted": False, "unread": 0})["pinned"] = pinned
            return {"ok": True, "chat": chat, "pinned": pinned}

    def mute_chat(self, chat: str, *, muted: bool = True) -> dict[str, Any]:
        with self._lock:
            self.chats.setdefault(chat, {"pinned": False, "muted": False, "unread": 0})["muted"] = muted
            return {"ok": True, "chat": chat, "muted": muted}

    def mark_read(self, chat: str) -> dict[str, Any]:
        with self._lock:
            self.chats.setdefault(chat, {"pinned": False, "muted": False, "unread": 0})["unread"] = 0
            return {"ok": True, "chat": chat, "unread": 0}

    def list_contacts(self, *, query: str = "") -> list[dict[str, Any]]:
        with self._lock:
            q = query.strip().lower()
            return [
                dict(c)
                for c in self.contacts.values()
                if not q or q in c["nickname"].lower() or q in c.get("remark", "").lower()
            ]

    def update_contact_remark(self, contact_id: str, remark: str) -> dict[str, Any]:
        with self._lock:
            c = self.contacts.get(contact_id)
            if c is None:
                raise WeChatWindowUnavailableError(f"Contact {contact_id!r} not found", status_code=404, code="contact_not_found")
            c["remark"] = remark
            return dict(c)

    def list_friend_requests(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self.friend_requests.values()]

    def accept_friend_request(self, request_id: str) -> dict[str, Any]:
        with self._lock:
            req = self.friend_requests.get(request_id)
            if req is None:
                raise WeChatWindowUnavailableError(f"Friend request {request_id!r} not found", status_code=404, code="request_not_found")
            req["status"] = "accepted"
            new_cid = f"c_{request_id}"
            self.contacts[new_cid] = {"contact_id": new_cid, "nickname": req["nickname"], "remark": "", "wxid_masked": "wxid_***new", "is_group": False, "tags": []}
            return {"ok": True, "request_id": request_id, "contact": self.contacts[new_cid]}

    def send_friend_request(self, user_query: str, greeting: str = "") -> dict[str, Any]:
        with self._lock:
            item = {"request_id": f"out_{uuid.uuid4().hex[:8]}", "target": user_query, "greeting": greeting, "status": "sent"}
            self.outbound_friend_requests.append(item)
            return item

    def create_group(self, members: list[str], *, name: str = "") -> dict[str, Any]:
        with self._lock:
            gname = name or f"新建群聊({len(members) + 1})"
            self.groups[gname] = {"members": ["Me", *members], "announcement": ""}
            self.chats[gname] = {"pinned": False, "muted": False, "unread": 0}
            self.messages.setdefault(gname, [])
            return {"ok": True, "group": gname, **self.groups[gname]}

    def manage_group_member(self, group: str, member: str, *, action: str) -> dict[str, Any]:
        with self._lock:
            g = self.groups.setdefault(group, {"members": ["Me"], "announcement": ""})
            if action == "invite" and member not in g["members"]:
                g["members"].append(member)
            elif action == "remove" and member in g["members"]:
                g["members"].remove(member)
            return {"ok": True, "group": group, "action": action, "member": member, "members": list(g["members"])}

    def set_group_topic_or_notice(self, group: str, *, name: str | None = None, announcement: str | None = None) -> dict[str, Any]:
        with self._lock:
            g = self.groups.setdefault(group, {"members": ["Me"], "announcement": ""})
            target_key = group
            if name:
                self.groups[name] = self.groups.pop(group)
                self.chats[name] = self.chats.pop(group, {"pinned": False, "muted": False, "unread": 0})
                self.messages[name] = self.messages.pop(group, [])
                target_key = name
                g = self.groups[target_key]
            if announcement is not None:
                g["announcement"] = announcement
            return {"ok": True, "group": target_key, "announcement": g["announcement"]}

    def leave_group(self, group: str) -> dict[str, Any]:
        with self._lock:
            self.groups.pop(group, None)
            self.chats.pop(group, None)
            self.popouts.pop(group, None)
            return {"ok": True, "left_group": group}

    def read_moments(self, *, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(m) for m in self.moments[-max(1, limit) :]]

    def like_moment(self, post_id: str) -> dict[str, Any]:
        with self._lock:
            p = next((m for m in self.moments if m["post_id"] == post_id), None)
            if p is None:
                raise WeChatWindowUnavailableError(f"Moment {post_id!r} not found", status_code=404, code="moment_not_found")
            p["liked_by_self"] = not p["liked_by_self"]
            return {"ok": True, "post_id": post_id, "liked_by_self": p["liked_by_self"]}

    def comment_moment(self, post_id: str, comment: str) -> dict[str, Any]:
        with self._lock:
            p = next((m for m in self.moments if m["post_id"] == post_id), None)
            if p is None:
                raise WeChatWindowUnavailableError(f"Moment {post_id!r} not found", status_code=404, code="moment_not_found")
            entry = {"author": "Me", "text": comment}
            p["comments"].append(entry)
            return {"ok": True, "post_id": post_id, "comment": entry}

    def publish_moment(self, text: str, *, image_paths: list[str] | None = None) -> dict[str, Any]:
        with self._lock:
            post = {
                "post_id": f"mom_{uuid.uuid4().hex[:8]}",
                "author": "Me",
                "text": text,
                "media_count": len(image_paths or []),
                "liked_by_self": False,
                "comments": [],
                "created_at": time.time(),
            }
            self.moments.append(post)
            return post


class Win32WeChatBackend(WeChatBackend):
    """Real non-invasive Windows WeChat backend using ctypes Win32, UIA, clipboard, and OCR fallback.

    Reads ONLY process metadata, Win32 HWNDs, UIA accessibility controls, and clipboard/OCR text.
    Never opens encrypted SQLite databases, reads process memory, or injects DLL hooks.
    """

    def __init__(self, *, attachment_root: str | Path | None = None) -> None:
        self.attachment_root = Path(attachment_root) if attachment_root else None

    @staticmethod
    def _read_exe_version(exe_path: str) -> str:
        if not exe_path:
            return ""
        try:
            import win32api  # type: ignore

            info = win32api.GetFileVersionInfo(exe_path, "\\")
            ms, ls = int(info["FileVersionMS"]), int(info["FileVersionLS"])
            return f"{win32api.HIWORD(ms)}.{win32api.LOWORD(ms)}.{win32api.HIWORD(ls)}.{win32api.LOWORD(ls)}"
        except Exception:
            return ""

    @staticmethod
    def _enum_windows_for_pids(pids: set[int]) -> tuple[list[dict[str, Any]], int]:
        """Enumerate top-level windows with raw ``user32.EnumWindows`` using ``WINFUNCTYPE(BOOL, HWND, LPARAM)``."""
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        matched: list[dict[str, Any]] = []
        total_top = 0

        def _cb(hwnd: int, _lp: int) -> bool:
            nonlocal total_top
            total_top += 1
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                tlen = user32.GetWindowTextLengthW(hwnd)
                tbuf = ctypes.create_unicode_buffer(max(1, tlen + 1))
                user32.GetWindowTextW(hwnd, tbuf, max(1, tlen + 1))
                cbuf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cbuf, 256)
                matched.append(
                    {
                        "hwnd": int(hwnd),
                        "pid": int(pid.value),
                        "class_name": cbuf.value,
                        "title": tbuf.value,
                        "visible": bool(user32.IsWindowVisible(hwnd)),
                        "minimized": bool(user32.IsIconic(hwnd)),
                    }
                )
            return True

        cb_ref = WNDENUMPROC(_cb)
        user32.EnumWindows(cb_ref, 0)
        return matched, total_top

    @staticmethod
    def _post_enter(hwnd: int) -> None:
        """Send Enter keystroke cleanly to background/minimized popout HWND without stealing focus."""
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.PostMessageW(wt.HWND(hwnd), WM_KEYDOWN, VK_RETURN, 0)
        user32.PostMessageW(wt.HWND(hwnd), WM_CHAR, VK_RETURN, 0)
        user32.PostMessageW(wt.HWND(hwnd), WM_KEYUP, VK_RETURN, 0)

    @staticmethod
    def ocr_image_text(image_path: str | Path) -> str:
        """Best-effort local OCR fallback using Pillow + pytesseract without network calls."""
        try:
            from PIL import Image  # type: ignore
            import pytesseract  # type: ignore

            with Image.open(image_path) as img:
                return str(pytesseract.image_to_string(img, lang="chi_sim+eng")).strip()
        except Exception as exc:
            return f"[ocr_unavailable: {type(exc).__name__}]"

    @staticmethod
    def _set_clipboard_text(text: str) -> None:
        import win32clipboard  # type: ignore
        import win32con  # type: ignore

        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
        finally:
            win32clipboard.CloseClipboard()

    def detect_client(self) -> ClientProfile:
        import psutil  # type: ignore

        pids: list[int] = []
        exe_path = ""
        generation = WeChatGeneration.UNKNOWN
        for proc in psutil.process_iter(["name", "exe"]):
            try:
                pname = str(proc.info.get("name") or "").lower()
                if pname == "weixin.exe":
                    pids.append(proc.pid)
                    generation = WeChatGeneration.WECHAT_4X_QT
                    if not exe_path and proc.info.get("exe"):
                        exe_path = str(proc.info["exe"])
                elif pname == "wechat.exe":
                    pids.append(proc.pid)
                    if generation == WeChatGeneration.UNKNOWN:
                        generation = WeChatGeneration.WECHAT_3X_WIN32
                    if not exe_path and proc.info.get("exe"):
                        exe_path = str(proc.info["exe"])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        version = self._read_exe_version(exe_path)
        windows, total_top = self._enum_windows_for_pids(set(pids)) if pids else ([], 0)
        desktop_ok = total_top > 0
        main_win = next((w for w in windows if w["visible"] and w["class_name"]), windows[0] if windows else None)
        popouts = [w for w in windows if w["class_name"] == "Qt51514QWindowIcon" and w is not main_win]
        hint = ""
        if pids and not desktop_ok:
            hint = (
                "WeChat process is running, but EnumWindows returned 0 top-level desktop windows in this "
                "isolated/non-interactive WinStation shell; run `weflow wechat-gateway` inside an interactive desktop session for UIA."
            )
        return ClientProfile(
            running=bool(pids),
            generation=generation,
            version=version,
            exe_path=exe_path,
            pids=pids,
            main_hwnd=main_win["hwnd"] if main_win else None,
            main_class=main_win["class_name"] if main_win else "",
            main_title=main_win["title"] if main_win else "",
            popout_count=len(popouts),
            windows=windows,
            desktop_session_accessible=desktop_ok,
            hint=hint,
        )

    def _require_live_desktop(self, chat: str = "") -> ClientProfile:
        prof = self.detect_client()
        if not prof.running:
            raise WeChatWindowUnavailableError("WeChat client process is not running", status_code=409, code="wechat_not_running")
        if not prof.desktop_session_accessible or not prof.windows:
            raise WeChatWindowUnavailableError(
                prof.hint or f"No accessible WeChat HWND for {chat or 'main window'} in current desktop session",
                status_code=409,
                code="desktop_session_inaccessible",
            )
        return prof

    def list_popout_windows(self) -> dict[str, ChatWindowInfo]:
        with _UIA_LOCK:
            prof = self.detect_client()
            out: dict[str, ChatWindowInfo] = {}
            for w in prof.windows:
                title = str(w.get("title") or "")
                if w["hwnd"] != prof.main_hwnd and title:
                    _, cnt = parse_member_count(title)
                    out[title] = ChatWindowInfo(
                        chat=title,
                        hwnd=int(w["hwnd"]),
                        title=title,
                        uia_class=str(w.get("class_name") or ""),
                        minimized=bool(w.get("minimized")),
                        is_popout=True,
                        member_count=cnt,
                        source="win32_enum",
                    )
            return out

    def list_chats(self) -> list[dict[str, Any]]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live UIA tree traversal requires `uiautomation` COM bridge inside interactive desktop session", status_code=501)

    def current_chat(self) -> str | None:
        with _UIA_LOCK:
            prof = self.detect_client()
            if not prof.desktop_session_accessible or not prof.main_title:
                return None
            return prof.main_title

    def read_visible_messages(self, chat: str, *, allow_ocr_fallback: bool = True) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live UIA message list requires interactive COM `uiautomation` tree", status_code=501)

    def send_text(self, chat: str, text: str, *, at: list[str] | None = None, allow_foreground: bool = False) -> dict[str, Any]:
        with _UIA_LOCK:
            prof = self._require_live_desktop(chat)
            pop = next((w for w in prof.windows if w["title"] == chat and w["hwnd"] != prof.main_hwnd), None)
            if pop is None:
                raise WeChatWindowUnavailableError(f"No matching WeChat popout HWND found for {chat!r}", status_code=409, code="window_unavailable")
            self._set_clipboard_text(text)
            self._post_enter(pop["hwnd"])
            return {"sent": True, "method": "win32_popout_postmessage", "hwnd": pop["hwnd"]}

    def send_media(self, chat: str, file_path: str, *, kind: str = "file", caption: str = "", allow_foreground: bool = False) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live UIA media paste requires interactive desktop session", status_code=501)

    def quote_reply(self, chat: str, target_msg_id: str, text: str, *, allow_foreground: bool = False) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live UIA quote reply requires interactive desktop session", status_code=501)

    def forward_message(self, source_chat: str, target_chat: str, msg_id: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(source_chat)
            raise WeChatCapabilityUnsupportedError("Live UIA forward requires interactive desktop session", status_code=501)

    def recall_message(self, chat: str, msg_id: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live UIA recall requires interactive desktop session", status_code=501)

    def read_voice_to_text(self, chat: str, msg_id: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live UIA voice transcription requires interactive desktop session", status_code=501)

    def download_media(self, chat: str, msg_id: str, dest_dir: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live media retrieval requires interactive desktop session", status_code=501)

    def open_popout_window(self, chat: str) -> ChatWindowInfo:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Opening popout requires interactive UIA double-click", status_code=501)

    def close_popout_window(self, chat: str) -> dict[str, Any]:
        with _UIA_LOCK:
            wins = self.list_popout_windows()
            win = wins.get(chat)
            if win is None:
                raise WeChatWindowUnavailableError(f"No popout window for {chat!r}", status_code=404, code="no_popout_window")
            ctypes.WinDLL("user32", use_last_error=True).PostMessageW(wt.HWND(win.hwnd), WM_CLOSE, 0, 0)
            return {"ok": True, "chat": chat, "closed_hwnd": win.hwnd}

    def pin_chat(self, chat: str, *, pinned: bool = True) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live UIA session context menu requires interactive desktop session", status_code=501)

    def mute_chat(self, chat: str, *, muted: bool = True) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live UIA session context menu requires interactive desktop session", status_code=501)

    def mark_read(self, chat: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(chat)
            raise WeChatCapabilityUnsupportedError("Live UIA session context menu requires interactive desktop session", status_code=501)

    def list_contacts(self, *, query: str = "") -> list[dict[str, Any]]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live contacts enumeration requires interactive UIA session", status_code=501)

    def update_contact_remark(self, contact_id: str, remark: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live contact remark edit requires interactive UIA session", status_code=501)

    def list_friend_requests(self) -> list[dict[str, Any]]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live friend request read requires interactive UIA session", status_code=501)

    def accept_friend_request(self, request_id: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live friend accept requires interactive UIA session", status_code=501)

    def send_friend_request(self, user_query: str, greeting: str = "") -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live friend request send requires interactive UIA session", status_code=501)

    def create_group(self, members: list[str], *, name: str = "") -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live group creation requires interactive UIA session", status_code=501)

    def manage_group_member(self, group: str, member: str, *, action: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(group)
            raise WeChatCapabilityUnsupportedError("Live group member management requires interactive UIA session", status_code=501)

    def set_group_topic_or_notice(self, group: str, *, name: str | None = None, announcement: str | None = None) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(group)
            raise WeChatCapabilityUnsupportedError("Live group drawer requires interactive UIA session", status_code=501)

    def leave_group(self, group: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop(group)
            raise WeChatCapabilityUnsupportedError("Live leave-group requires interactive UIA session", status_code=501)

    def read_moments(self, *, limit: int = 10) -> list[dict[str, Any]]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live Moments window requires interactive UIA session", status_code=501)

    def like_moment(self, post_id: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live Moments like requires interactive UIA session", status_code=501)

    def comment_moment(self, post_id: str, comment: str) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live Moments comment requires interactive UIA session", status_code=501)

    def publish_moment(self, text: str, *, image_paths: list[str] | None = None) -> dict[str, Any]:
        with _UIA_LOCK:
            self._require_live_desktop()
            raise WeChatCapabilityUnsupportedError("Live Moments publish requires interactive UIA session", status_code=501)
