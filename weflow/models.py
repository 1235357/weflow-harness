"""Core domain objects for WeFlow-Harness v4.0.

Unifies:
- DeepSeek Harness (`dsh-superagent`): Trigger, Thread, PolicySnapshot, Mandate, Ticket, InlineSpillCard
- Toonflow Multi-Modal Production: MediaAsset, MediaTask (Task-Identity state machine)
- WeFlow Enterprise Governance: MemoryDomain (3-Domain RBAC), AgentProfile
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import time
from typing import Any


class GateVerdict(str, Enum):
    EXPLICIT_REQUEST = "explicit_request"
    INFERRED_CANDIDATE = "inferred_candidate"
    REJECTED = "rejected"


class EvalMode(str, Enum):
    OBSERVE = "observe"  # Default: assess & log shadow record, never dispatch or notify
    AUTO = "auto"        # Create ticket & execute when Assessment passes 3 preconditions
    OFF = "off"          # Skip Assessment entirely; handle explicit requests only


class TicketState(str, Enum):
    OPEN = "open"
    RUNNING = "running"
    BLOCKED = "blocked"
    READY = "ready"
    CLOSED = "closed"
    SILENT_DROPPED = "silent_dropped"


class MemoryDomain(str, Enum):
    PUBLIC_CLIENT = "public_client"        # Customer-facing groups / B2B external delivery
    PRIVATE_COMPANY = "private_company"    # Internal company ops / CRM / finance
    INTERNAL_DEV = "internal_dev"          # R&D / Forge / Git / Server infra


class MediaTaskState(str, Enum):
    DRAFT_PENDING_CONFIRM = "draft_pending_confirm"
    SUBMITTED = "submitted"
    RUNNING = "running"
    GENERATED_UNVERIFIED = "generated_unverified"
    FAILED_REFUNDED = "failed_refunded"
    ADOPTED = "adopted"
    REJECTED = "rejected"


@dataclass(frozen=True)
class Trigger:
    """Immutable, idempotent external event (Control/Data plane separated)."""

    trigger_id: str
    source: str                 # wechat | feishu | github | forge_a2a | cron
    thread_key: str             # Platform-native sequence point
    sender_id: str
    sender_kind: str            # human | bot | system
    scope_id: str               # chat_id or repo name
    addressed_directly: bool    # @mentioned or 1v1 DM
    reply_address: dict[str, Any]
    body_text: str              # Data plane (never read by Gate)
    created_at: float = field(default_factory=time.time)
    parent_trigger_id: str = ""

    def idempotency_key(self) -> str:
        raw = f"{self.source}:{self.scope_id}:{self.trigger_id}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class Thread:
    """Platform-native conversation sequence point (max 1 concurrent Eval)."""

    thread_key: str
    source: str
    scope_id: str
    triggers: list[Trigger] = field(default_factory=list)
    subscribed_ticket_ids: set[str] = field(default_factory=set)
    eval_in_flight: bool = False


@dataclass(frozen=True)
class PolicySnapshot:
    """Versioned team authorization policy."""

    version: str
    allowed_humans: frozenset[str]
    allowed_bots: frozenset[str]
    scope_admission: dict[str, dict[str, GateVerdict]]
    proactive_rules: tuple[str, ...] = ()
    eval_mode: EvalMode = EvalMode.OBSERVE
    silent_speculative_rules: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Mandate:
    """Immutable authorization record pinned to a Ticket at creation time."""

    policy_version: str
    admission_level: GateVerdict
    trigger_sender_id: str
    scope_id: str
    matched_rule: str
    approved_scope_summary: str
    silent_speculative: bool = False
    created_at: float = field(default_factory=time.time)


@dataclass
class Ticket:
    """Long-lived work unit decoupled from any single LLM session."""

    ticket_id: str
    title: str
    mandate: Mandate
    origin_thread_key: str
    reply_address: dict[str, Any]
    state: TicketState = TicketState.OPEN
    subscribed_threads: set[str] = field(default_factory=set)
    worker_notes: list[str] = field(default_factory=list)
    deliverable_summary: str = ""
    blocked_question: str = ""
    confirm_sent: bool = False
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        self.subscribed_threads.add(self.origin_thread_key)


@dataclass(frozen=True)
class AgentProfile:
    profile_id: str
    name: str
    domain: MemoryDomain
    allowed_tools: tuple[str, ...]
    system_role_prompt: str = ""


@dataclass(frozen=True)
class InlineSpillCard:
    """DeepSeek Harness Inline & Spill Chain-of-Recall reference card."""

    object_type: str
    object_id: str
    preview: str
    total_chars: int
    spilled: bool
    next_hop_ids: dict[str, str] = field(default_factory=dict)
    spill_locator: str = ""


@dataclass(frozen=True)
class MediaAsset:
    """Toonflow immutable identity anchor (character/scene/prop reference)."""

    asset_id: str
    kind: str  # character | scene | prop | brand_visual
    version: int
    reference_uri: str
    provenance: str  # user_fact | ai_candidate
    constraints: dict[str, Any] = field(default_factory=dict)


@dataclass
class MediaTask:
    """Toonflow Task-Identity media generation ledger entry."""

    task_id: str
    node_id: str
    provider: str           # comfyui_8400 | spartina_video_8010
    prompt: str
    asset_ids: list[str]
    estimated_cost_units: float
    state: MediaTaskState = MediaTaskState.DRAFT_PENDING_CONFIRM
    user_confirmed: bool = False
    output_uri: str = ""
    qc_passed: bool | None = None
    qc_notes: str = ""
    created_at: float = field(default_factory=time.time)
