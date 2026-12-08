"""Core models, exceptions, capability catalog, and honest metadata parsers for WeFlow WeChat Super-Driver."""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class WeChatError(RuntimeError):
    """Base error for WeFlow WeChat driver with HTTP-compatible status & machine code."""

    def __init__(self, detail: str, *, status_code: int = 500, code: str = "wechat_error") -> None:
        self.detail = detail
        self.status_code = status_code
        self.code = code
        super().__init__(detail)


class WeChatPolicyViolation(WeChatError):
    """Raised when safety firewall, whitelist, approval lock, or financial redline blocks an action."""

    def __init__(self, detail: str, *, status_code: int = 403, code: str = "policy_violation") -> None:
        super().__init__(detail, status_code=status_code, code=code)


class WeChatWindowUnavailableError(WeChatError):
    """Raised when the requested WeChat chat window or UIA desktop session cannot be accessed."""

    def __init__(self, detail: str, *, status_code: int = 409, code: str = "window_unavailable") -> None:
        super().__init__(detail, status_code=status_code, code=code)


class WeChatCapabilityUnsupportedError(WeChatError):
    """Raised when a capability is unsupported on the detected client or current environment."""

    def __init__(self, detail: str, *, status_code: int = 501, code: str = "capability_unsupported") -> None:
        super().__init__(detail, status_code=status_code, code=code)


class WeChatGeneration(str, Enum):
    WECHAT_4X_QT = "wechat_4x_qt"
    WECHAT_3X_WIN32 = "wechat_3x_win32"
    UNKNOWN = "unknown"


class GatewayMode(str, Enum):
    BACKGROUND_ONLY = "BACKGROUND_ONLY"
    INTERACTIVE = "INTERACTIVE"
    PAUSED = "PAUSED"


class ActionRisk(str, Enum):
    READ_ONLY = "read_only"
    LOW_WRITE = "low_write"
    HIGH_RISK_APPROVAL = "high_risk_approval"
    FORBIDDEN_FINANCIAL = "forbidden_financial"


FORBIDDEN_FINANCIAL_ACTIONS = frozenset({"send_red_packet", "send_transfer", "accept_transfer"})


def _serialize_value(val: Any) -> Any:
    if isinstance(val, Enum):
        return val.value
    if isinstance(val, list):
        return [_serialize_value(x) for x in val]
    if isinstance(val, dict):
        return {k: _serialize_value(v) for k, v in val.items()}
    if hasattr(val, "to_dict"):
        return val.to_dict()
    return val


@dataclass
class ClientProfile:
    running: bool
    generation: WeChatGeneration = WeChatGeneration.UNKNOWN
    version: str = ""
    exe_path: str = ""
    pids: list[int] = field(default_factory=list)
    main_hwnd: int | None = None
    main_class: str = ""
    main_title: str = ""
    popout_count: int = 0
    windows: list[dict[str, Any]] = field(default_factory=list)
    desktop_session_accessible: bool = False
    hint: str = ""
    db_access: str = "disabled-by-policy"
    probed_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return _serialize_value(asdict(self))


@dataclass
class ChatWindowInfo:
    chat: str
    hwnd: int
    title: str = ""
    uia_class: str = "mmui::ChatSingleWindow"
    automation_id: str = ""
    minimized: bool = False
    is_popout: bool = True
    member_count: int | None = None
    source: str = "uia"

    def to_dict(self) -> dict[str, Any]:
        return _serialize_value(asdict(self))


@dataclass
class WeChatMessage:
    message_id: str
    chat: str
    sender: str
    content: str
    msg_type: str = "text"
    fingerprint: str = ""
    timestamp: float = field(default_factory=time.time)
    is_self: bool = False
    quoted_preview: str = ""
    media_path: str = ""
    ocr_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return _serialize_value(asdict(self))


@dataclass
class WeChatContact:
    contact_id: str
    nickname: str
    remark: str = ""
    wxid_masked: str = ""
    is_group: bool = False
    member_count: int | None = None
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return _serialize_value(asdict(self))


@dataclass
class WeChatMomentPost:
    post_id: str
    author: str
    text: str
    media_count: int = 0
    liked_by_self: bool = False
    comments: list[dict[str, str]] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return _serialize_value(asdict(self))


@dataclass(frozen=True)
class CapabilitySpec:
    name: str
    category: str
    risk: ActionRisk
    mechanism: str
    supports_4x: bool = True
    supports_3x: bool = True
    requires_foreground: bool = False
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return _serialize_value(asdict(self))


_CAP_SPECS: tuple[CapabilitySpec, ...] = (
    # Messaging
    CapabilitySpec("send_text", "messaging", ActionRisk.LOW_WRITE, "uia_value_postmessage", description="Send text via popout PostMessage or foreground fallback"),
    CapabilitySpec("send_image", "messaging", ActionRisk.LOW_WRITE, "clipboard_image_postmessage", description="Paste image onto chat input and trigger Send"),
    CapabilitySpec("send_file", "messaging", ActionRisk.LOW_WRITE, "clipboard_cf_hdrop_postmessage", description="Stage CF_HDROP file payload into chat input"),
    CapabilitySpec("send_mention", "messaging", ActionRisk.LOW_WRITE, "uia_at_picker", description="Send @member group mention with UIA popup selection"),
    CapabilitySpec("quote_reply", "messaging", ActionRisk.LOW_WRITE, "uia_context_menu", description="Context-menu quote reply onto a visible target message"),
    CapabilitySpec("forward_message", "messaging", ActionRisk.LOW_WRITE, "uia_forward_dialog", description="Forward a message from source chat to target chat"),
    CapabilitySpec("recall_message", "messaging", ActionRisk.HIGH_RISK_APPROVAL, "uia_context_menu", description="Recall recent self-authored message (2-minute client window)"),
    CapabilitySpec("read_visible_messages", "messaging", ActionRisk.READ_ONLY, "uia_recycler_list_or_ocr", description="Zero-activation read of visible chat list + OCR fallback"),
    CapabilitySpec("read_voice_to_text", "messaging", ActionRisk.READ_ONLY, "uia_voice_transcribe", description="Invoke built-in Speech-to-Text context menu and read transcript"),
    CapabilitySpec("download_media", "messaging", ActionRisk.READ_ONLY, "uia_save_as_file", description="Read media file saved under WeChat attachment tree"),
    # Windows & sessions
    CapabilitySpec("list_chats", "sessions", ActionRisk.READ_ONLY, "uia_session_list", description="Enumerate visible chats and parse first-line titles"),
    CapabilitySpec("get_current_chat", "sessions", ActionRisk.READ_ONLY, "uia_main_header", description="Zero-activation probe of current active main-window chat"),
    CapabilitySpec("get_chat_info", "sessions", ActionRisk.READ_ONLY, "uia_session_list", description="Inspect single chat metadata with honest member count"),
    CapabilitySpec("open_popout_window", "sessions", ActionRisk.LOW_WRITE, "uia_double_click_minimize", requires_foreground=True, description="Double-click chat row to pop out independent ChatSingleWindow"),
    CapabilitySpec("close_popout_window", "sessions", ActionRisk.LOW_WRITE, "win32_wm_close", description="Close managed popout window via WM_CLOSE"),
    CapabilitySpec("list_popout_windows", "sessions", ActionRisk.READ_ONLY, "win32_enum_windows", description="List tracked popout chat windows and HWND health"),
    CapabilitySpec("pin_chat", "sessions", ActionRisk.LOW_WRITE, "uia_context_menu", description="Pin or unpin session in left sidebar"),
    CapabilitySpec("mute_chat", "sessions", ActionRisk.LOW_WRITE, "uia_context_menu", description="Toggle do-not-disturb / mute state for chat"),
    CapabilitySpec("mark_read", "sessions", ActionRisk.LOW_WRITE, "uia_context_menu", description="Clear unread badge on chat session"),
    CapabilitySpec("search_chats", "sessions", ActionRisk.READ_ONLY, "uia_search_box", requires_foreground=True, description="Query WeChat sidebar search results cleanly"),
    # Contacts & groups
    CapabilitySpec("list_contacts", "contacts_groups", ActionRisk.READ_ONLY, "uia_contacts_tree", description="Read visible contacts/groups directory without DB access"),
    CapabilitySpec("search_contact", "contacts_groups", ActionRisk.READ_ONLY, "uia_contacts_search", description="Search contact by nickname, remark, or group name"),
    CapabilitySpec("update_contact_remark", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_contact_profile", description="Edit contact remark label after explicit owner approval"),
    CapabilitySpec("list_friend_requests", "contacts_groups", ActionRisk.READ_ONLY, "uia_new_friends_panel", description="Read pending inbound friend verification requests"),
    CapabilitySpec("accept_friend_request", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_new_friends_accept", description="Accept inbound friend request with single-use approval token"),
    CapabilitySpec("send_friend_request", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_add_friend_dialog", description="Initiate outbound friend request with single-use approval token"),
    CapabilitySpec("create_group", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_create_group_dialog", description="Create group chat from approved contact list"),
    CapabilitySpec("invite_to_group", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_group_drawer", description="Invite contacts into an existing group chat"),
    CapabilitySpec("remove_from_group", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_group_drawer", description="Remove member from owned group after owner approval"),
    CapabilitySpec("rename_group", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_group_drawer", description="Rename group topic after owner approval"),
    CapabilitySpec("set_group_announcement", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_group_notice", description="Publish group announcement after owner approval"),
    CapabilitySpec("leave_group", "contacts_groups", ActionRisk.HIGH_RISK_APPROVAL, "uia_group_drawer", description="Leave group conversation after owner approval"),
    # Moments
    CapabilitySpec("read_moments", "moments", ActionRisk.READ_ONLY, "uia_moments_window", description="Read visible Moments feed entries from UIA panel"),
    CapabilitySpec("like_moment", "moments", ActionRisk.LOW_WRITE, "uia_moments_like", description="Toggle like on a visible Moments post"),
    CapabilitySpec("comment_moment", "moments", ActionRisk.LOW_WRITE, "uia_moments_comment", description="Post comment reply on a visible Moments post"),
    CapabilitySpec("publish_moment", "moments", ActionRisk.HIGH_RISK_APPROVAL, "uia_moments_compose", description="Publish a text/media Moments post after owner approval"),
    # Unconditional financial redlines
    CapabilitySpec("send_red_packet", "forbidden_financial", ActionRisk.FORBIDDEN_FINANCIAL, "blocked_by_redline", supports_4x=False, supports_3x=False, description="Hard-blocked: WeFlow never touches financial transfers or red packets"),
    CapabilitySpec("send_transfer", "forbidden_financial", ActionRisk.FORBIDDEN_FINANCIAL, "blocked_by_redline", supports_4x=False, supports_3x=False, description="Hard-blocked: WeFlow never initiates WeChat transfers"),
    CapabilitySpec("accept_transfer", "forbidden_financial", ActionRisk.FORBIDDEN_FINANCIAL, "blocked_by_redline", supports_4x=False, supports_3x=False, description="Hard-blocked: WeFlow never accepts WeChat transfers"),
)

WECHAT_CAPABILITY_MATRIX: dict[str, CapabilitySpec] = {spec.name: spec for spec in _CAP_SPECS}

_MEMBER_COUNT_RE = re.compile(r"^(.*?)[(（](\d+)[)）]\s*$")


def list_capabilities(category: str | None = None) -> list[dict[str, Any]]:
    """Return serializable capability matrix filtered optionally by category."""
    items = [s for s in _CAP_SPECS if category is None or s.category == category]
    return [s.to_dict() for s in items]


def parse_member_count(raw_title: str) -> tuple[str, int | None]:
    """Parse base chat title and honest trailing ``(N)`` member count from first line only."""
    lines = [ln.strip() for ln in (raw_title or "").splitlines() if ln.strip()]
    first = lines[0] if lines else ""
    if not first:
        return "", None
    match = _MEMBER_COUNT_RE.match(first)
    if match:
        return match.group(1).strip(), int(match.group(2))
    return first, None
