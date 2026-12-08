"""WeFlow-Harness v5.0.0 — Production Open-Source Super-Agent Harness for The Grass Agent <-> Spartina Forge."""
from __future__ import annotations

__version__ = "5.0.0"

from .models import (
    AgentProfile,
    EvalMode,
    GateVerdict,
    InlineSpillCard,
    Mandate,
    MediaAsset,
    MediaTask,
    MediaTaskState,
    MemoryDomain,
    PolicySnapshot,
    Thread,
    Ticket,
    TicketState,
    Trigger,
)
from .rag import (
    ALLOWED_DOMAINS_BY_ROLE,
    HybridRAGStore,
    ProvenanceLockError,
    validate_hard_guardrails,
    verify_numeric_faithfulness,
)
from .multimodal import (
    ComfyUIPoolClient,
    MultimodalStudio,
    RealPhotoAnchorViolation,
    VisionVLMClient,
    build_editorial_card_html,
    build_wenyan_wechat_html,
)
from .distribution import (
    InstagramGraphConnector,
    LinkedInPostsConnector,
    PinterestConnector,
    PublicationGateError,
    SocialDistributionHub,
    WeChatOAConnector,
    XiaohongshuConnector,
)
from .git_pool import ConcurrentGitCoordinator, check_cross_file_python_ast
from .harness_proxy import HARNESS_PROFILES, HarnessedAgentProxy
from .mcp_server import WeFlowMCPServer

__all__ = [
    "__version__",
    "ALLOWED_DOMAINS_BY_ROLE",
    "AgentProfile",
    "ComfyUIPoolClient",
    "ConcurrentGitCoordinator",
    "EvalMode",
    "GateVerdict",
    "HARNESS_PROFILES",
    "HarnessedAgentProxy",
    "HybridRAGStore",
    "InlineSpillCard",
    "InstagramGraphConnector",
    "LinkedInPostsConnector",
    "Mandate",
    "MediaAsset",
    "MediaTask",
    "MediaTaskState",
    "MemoryDomain",
    "MultimodalStudio",
    "PinterestConnector",
    "PolicySnapshot",
    "ProvenanceLockError",
    "PublicationGateError",
    "RealPhotoAnchorViolation",
    "SocialDistributionHub",
    "Thread",
    "Ticket",
    "TicketState",
    "Trigger",
    "VisionVLMClient",
    "WeChatOAConnector",
    "WeFlowMCPServer",
    "XiaohongshuConnector",
    "build_editorial_card_html",
    "build_wenyan_wechat_html",
    "check_cross_file_python_ast",
    "validate_hard_guardrails",
    "verify_numeric_faithfulness",
]
