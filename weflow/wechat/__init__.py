"""WeFlow-Harness Personal WeChat Full-Control Super-Driver (Zero DB Decryption, Zero Hooks)."""
from __future__ import annotations

from .anchor import WeChatEventStore, fingerprint_item, tail_anchor
from .anti_ban import SafetyPolicy, WeChatSafetyShield
from .backends import MockWeChatBackend, WeChatBackend, Win32WeChatBackend
from .contact_context import (
    ContactDirectory,
    ProactiveEventBus,
    SEVERITY_RANK,
    SenderIdentityResolver,
    VALID_TRUST_TIERS,
)
from .driver import PopoutWindowManager, WeChatSuperDriver
from .gateway_server import WeChatGatewayServer
from .transport_adapter import (
    FORBIDDEN_PROTOCOLS,
    InboundEnvelope,
    TransportAdapter,
    WeComExternalGroupAdapter,
    Win32UIATransportAdapter,
    validate_transport_policy,
)
from .models import (
    ActionRisk,
    CapabilitySpec,
    ChatWindowInfo,
    ClientProfile,
    FORBIDDEN_FINANCIAL_ACTIONS,
    GatewayMode,
    WECHAT_CAPABILITY_MATRIX,
    WeChatCapabilityUnsupportedError,
    WeChatContact,
    WeChatError,
    WeChatGeneration,
    WeChatMessage,
    WeChatMomentPost,
    WeChatPolicyViolation,
    WeChatWindowUnavailableError,
    list_capabilities,
    parse_member_count,
)

__all__ = [
    "ActionRisk",
    "CapabilitySpec",
    "ChatWindowInfo",
    "ClientProfile",
    "ContactDirectory",
    "FORBIDDEN_FINANCIAL_ACTIONS",
    "FORBIDDEN_PROTOCOLS",
    "GatewayMode",
    "InboundEnvelope",
    "MockWeChatBackend",
    "PopoutWindowManager",
    "ProactiveEventBus",
    "SEVERITY_RANK",
    "SafetyPolicy",
    "SenderIdentityResolver",
    "TransportAdapter",
    "VALID_TRUST_TIERS",
    "WECHAT_CAPABILITY_MATRIX",
    "WeChatBackend",
    "WeChatCapabilityUnsupportedError",
    "WeChatContact",
    "WeChatError",
    "WeChatEventStore",
    "WeChatGatewayServer",
    "WeChatGeneration",
    "WeChatMessage",
    "WeChatMomentPost",
    "WeChatPolicyViolation",
    "WeChatSafetyShield",
    "WeChatSuperDriver",
    "WeChatWindowUnavailableError",
    "WeComExternalGroupAdapter",
    "Win32UIATransportAdapter",
    "Win32WeChatBackend",
    "fingerprint_item",
    "list_capabilities",
    "parse_member_count",
    "tail_anchor",
    "validate_transport_policy",
]
