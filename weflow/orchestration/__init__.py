"""Orchestration subpackage: Router-Worker, Subscription Fast-Path, Inline/Spill Cache, Channel Guard."""
from .agent_report_dispatcher import (
    AgentReportDispatcher,
    classify_crm_telemetry,
    compute_relative_run_at,
    is_verbatim_echo,
)
from .channel import ChannelGuard, ChannelViolation
from .context_cache import DomainToolPruner, InlineSpillGraph, RoleToolPruner
from .router_worker import RouterWorkerHub, WorkerHandback

__all__ = [
    "AgentReportDispatcher",
    "ChannelGuard",
    "ChannelViolation",
    "DomainToolPruner",
    "InlineSpillGraph",
    "RoleToolPruner",
    "RouterWorkerHub",
    "WorkerHandback",
    "classify_crm_telemetry",
    "compute_relative_run_at",
    "is_verbatim_echo",
]
