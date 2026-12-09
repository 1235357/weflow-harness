"""Protocol-agnostic WeChat/WeCom TransportAdapter abstractions (Phase Z).

Replaces brittle DLL injection hooks and ban-prone unofficial reverse-engineered iPad
protocols with clean adapter interfaces covering:
- `Win32UIATransportAdapter`: zero-hook, zero-DB-decrypt physical desktop automation
- `WeComExternalGroupAdapter`: official Enterprise WeChat External Group callback target
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

FORBIDDEN_PROTOCOLS: tuple[str, ...] = (
    "native_dll_hook",
    "unofficial_ipad_protocol",
    "sqlcipher_db_decrypt",
)


def validate_transport_policy(protocol_name: str) -> None:
    """Fail-closed guard rejecting high-risk DLL injection or reverse-engineered protocols."""
    clean = (protocol_name or "").strip().lower()
    if clean in FORBIDDEN_PROTOCOLS:
        raise ValueError(
            f"Protocol {protocol_name!r} is forbidden by WeFlow security policy; "
            "use Win32UIATransportAdapter or WeComExternalGroupAdapter."
        )


@dataclass
class InboundEnvelope:
    """Normalized transport-agnostic message/media event."""

    chat_id: str
    sender_id: str = ""
    sender_name: str = ""
    text: str = ""
    msg_type: str = "text"
    media_bytes: bytes | None = None
    is_sticker: bool = False
    emoji_tags: list[dict[str, str]] = field(default_factory=list)
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class TransportAdapter(Protocol):
    """Protocol-agnostic interface decoupling Grass/WeFlow runtime from transport details."""

    name: str
    official: bool

    def capabilities(self) -> dict[str, Any]:
        ...

    def normalize_inbound(self, payload: dict[str, Any]) -> InboundEnvelope:
        ...


class Win32UIATransportAdapter:
    """Zero-DLL-hook, zero-DB-decrypt Win32 UI Automation transport adapter."""

    name = "win32_uia_desktop"
    official = False

    def capabilities(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "official": self.official,
            "zero_dll_hook": True,
            "zero_db_decrypt": True,
            "supports_group_mention": True,
            "supports_sticker_vision": True,
            "compliance_note": "Pure UIA accessibility automation on physical Windows host",
        }

    def normalize_inbound(self, payload: dict[str, Any]) -> InboundEnvelope:
        validate_transport_policy(str(payload.get("protocol") or self.name))
        msg_type = str(payload.get("msg_type") or "text")
        return InboundEnvelope(
            chat_id=str(payload.get("chat_id") or "").strip(),
            sender_id=str(payload.get("sender_id") or "").strip(),
            sender_name=str(payload.get("sender_name") or "").strip(),
            text=str(payload.get("text") or ""),
            msg_type=msg_type,
            media_bytes=payload.get("media_bytes"),
            is_sticker=bool(payload.get("is_sticker") or msg_type == "sticker"),
            raw_metadata=dict(payload),
        )


class WeComExternalGroupAdapter:
    """Official Enterprise WeChat (WeCom) External Customer Group callback foundation."""

    name = "wecom_official_external_group"
    official = True

    def __init__(self, corp_id: str = "", agent_id: str = "", configured: bool = False) -> None:
        self.corp_id = corp_id
        self.agent_id = agent_id
        self.configured = configured

    def capabilities(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "official": self.official,
            "configured": bool(self.configured and self.corp_id),
            "ban_risk": "zero_within_official_quota",
            "supports_external_userid": True,
            "supports_native_media_callback": True,
            "supports_per_member_isolation": True,
        }

    def normalize_inbound(self, payload: dict[str, Any]) -> InboundEnvelope:
        validate_transport_policy(str(payload.get("protocol") or self.name))
        ext_uid = str(payload.get("ExternalUserID") or payload.get("sender_id") or "").strip()
        msg_type = str(payload.get("MsgType") or payload.get("msg_type") or "text").lower()
        return InboundEnvelope(
            chat_id=str(payload.get("ChatId") or payload.get("chat_id") or "").strip(),
            sender_id=ext_uid,
            sender_name=str(payload.get("sender_name") or ext_uid),
            text=str(payload.get("Content") or payload.get("text") or ""),
            msg_type=msg_type,
            media_bytes=payload.get("media_bytes"),
            is_sticker=bool(payload.get("is_sticker") or msg_type in ("emotion", "sticker")),
            raw_metadata=dict(payload),
        )
