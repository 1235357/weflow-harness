"""WeFlow-Harness v5.0 — JSON-RPC 2.0 Stdio MCP Server (`weflow mcp`).

Exposes WeFlow's 4-Tier RBAC Hybrid RAG, Multimodal Studio, Governed Social Distribution Hub,
and Concurrent Multi-Agent Git Worktree Auto-Healer directly as Model Context Protocol (MCP) tools
for Claude Code, OpenCode, Cursor, Codex, or The Grass Agent.
"""
from __future__ import annotations

import json
import sys
from typing import Any, Callable

from weflow import __version__
from weflow.agentops import EvalReport, GoldenEvalFlywheel, TrajectoryStore
from weflow.c_end_studio import C_END_SKU_CATALOG, CEndSeriesVideoOrchestrator, plan_sku_drop
from weflow.context_compiler import DynamicContextCompiler, ProgressiveSkillRegistry, ScratchpadOffloader
from weflow.distribution import GrowthDistributionRegistry, SocialDistributionHub
from weflow.memory import LosslessContextLedger
from weflow.egm import run_egm_packet, run_egm_verify
from weflow.git_pool.coordinator import ConcurrentGitCoordinator
from weflow.multimodal.studio import MultimodalStudio
from weflow.rag.engine import HybridRAGStore, validate_hard_guardrails
from weflow.forge_bridge import AgentFederationClient, LocalFederationHub, LocalRSIEngine
from weflow.forge_bridge.mcp_readonly_registry import MCPReadOnlyAnnotationRegistry
from weflow.wechat import ContactDirectory, ProactiveEventBus, WeChatSuperDriver


WEFLOW_PURE_READ_TOOLS: frozenset[str] = frozenset({
    "weflow_status",
    "weflow_rag_query",
    "weflow_guardrail_validate",
    "weflow_wechat_probe",
    "weflow_wechat_chats",
    "weflow_skill_discover",
    "wechat_resolve_dm_context",
    "weflow_context_ledger_search",
    "weflow_context_ledger_cold_read",
    "weflow_growth_list_platforms",
    "weflow_growth_daily_report",
})


class WeFlowMCPServer:
    """Runnable JSON-RPC 2.0 MCP Server with full `initialize`, `tools/list`, and `tools/call`."""

    def __init__(
        self,
        *,
        rag: HybridRAGStore | None = None,
        studio: MultimodalStudio | None = None,
        dist: SocialDistributionHub | None = None,
        git_coord: ConcurrentGitCoordinator | None = None,
        wechat_driver: WeChatSuperDriver | None = None,
        compiler: DynamicContextCompiler | None = None,
        trace_store: TrajectoryStore | None = None,
        contacts: ContactDirectory | None = None,
        event_bus: ProactiveEventBus | None = None,
        fed_hub: LocalFederationHub | None = None,
        rsi_engine: LocalRSIEngine | None = None,
        context_ledger: LosslessContextLedger | None = None,
        growth_registry: GrowthDistributionRegistry | None = None,
    ) -> None:
        self.rag = rag or HybridRAGStore()
        self.studio = studio or MultimodalStudio(rag_store=self.rag)
        self.dist = dist or SocialDistributionHub()
        self.git_coord = git_coord or ConcurrentGitCoordinator()
        self._wechat_driver = wechat_driver
        self.compiler = compiler or DynamicContextCompiler(ScratchpadOffloader(".weflow/scratch"))
        self.trace_store = trace_store or TrajectoryStore(".weflow/agentops.db")
        self.flywheel = GoldenEvalFlywheel(self.trace_store)
        self.cend_video = CEndSeriesVideoOrchestrator(dist_hub=self.dist)
        self.contacts = contacts or ContactDirectory(".weflow/contacts.db")
        self.event_bus = event_bus or ProactiveEventBus(".weflow/events.db")
        self.fed_hub = fed_hub or LocalFederationHub(".weflow/federation.db")
        self.rsi_engine = rsi_engine or LocalRSIEngine(".weflow/rsi.db")
        self.context_ledger = context_ledger or LosslessContextLedger(".weflow/context_ledger.sqlite3")
        self.growth_registry = growth_registry or GrowthDistributionRegistry(".weflow/growth_registry.sqlite3")
        self.readonly_registry = MCPReadOnlyAnnotationRegistry(WEFLOW_PURE_READ_TOOLS)
        self._tools: dict[str, tuple[dict[str, Any], Callable[[dict[str, Any]], Any]]] = {}
        self._register_tools()

    def _get_wechat(self) -> WeChatSuperDriver:
        if self._wechat_driver is None:
            self._wechat_driver = WeChatSuperDriver()
        return self._wechat_driver

    def _add(self, name: str, desc: str, props: dict[str, Any], req: list[str], fn: Callable[[dict[str, Any]], Any]) -> None:
        schema = {
            "name": name,
            "description": desc,
            "inputSchema": {"type": "object", "properties": props, **({"required": req} if req else {})},
        }
        self._tools[name] = (schema, fn)

    def _register_tools(self) -> None:
        self._add(
            "weflow_status",
            "Return WeFlow-Harness v5.0 runtime statistics (RAG chunks, RBAC domains, pending publications).",
            {},
            [],
            lambda _: {"version": __version__, "rag": self.rag.stats(), "distribution_watermark": self.dist.check_watermark()},
        )
        self._add(
            "weflow_rag_ingest",
            "Ingest verified text or file into the 4-tier Fail-Closed RBAC Hybrid RAG store with Provenance Lock.",
            {
                "project_id": {"type": "string"},
                "domain": {"type": "string", "enum": ["public_client", "welcoming_showcase", "private_company", "internal_dev"]},
                "title": {"type": "string"},
                "content": {"type": "string"},
                "provenance": {"type": "string", "enum": ["user_fact", "verified_system", "ai_candidate"]},
            },
            ["project_id", "domain", "title", "content"],
            lambda a: self.rag.ingest_text(
                project_id=a["project_id"],
                domain=a["domain"],
                title=a["title"],
                content=a["content"],
                provenance=a.get("provenance", "verified_system"),
            ),
        )
        self._add(
            "weflow_rag_query",
            "Query 4-tier Fail-Closed RBAC Hybrid RAG with calibrated 0-token Hard Abstention.",
            {
                "query": {"type": "string"},
                "caller_role": {"type": "string", "enum": ["client", "welcoming", "sales", "dev"]},
                "project_id": {"type": "string"},
            },
            ["query"],
            lambda a: self.rag.retrieve(a["query"], caller_role=a.get("caller_role", "client"), project_id=a.get("project_id")),
        )
        self._add(
            "weflow_guardrail_validate",
            "Run 5 deterministic privacy, pricing & CN Ad-Law guardrails on candidate model output.",
            {"text": {"type": "string"}, "target_domain": {"type": "string"}},
            ["text"],
            lambda a: validate_hard_guardrails(a["text"], target_domain=a.get("target_domain", "public_client")),
        )
        self._add(
            "weflow_studio_campaign",
            "Run closed-loop Multimodal Studio (Real-Photo Lock / Vision / RAG Copy / Editorial Cards / Vision QC) and stage drafts.",
            {
                "project_id": {"type": "string"},
                "brief": {"type": "string"},
                "platforms": {"type": "array", "items": {"type": "string"}},
                "source_image_path": {"type": "string"},
                "no_ai_allowed": {"type": "boolean"},
            },
            ["project_id", "brief"],
            self._run_and_stage_campaign,
        )
        self._add(
            "weflow_dist_approve",
            "Human-approve a staged `REVIEW_REQUIRED` social publication in the ledger.",
            {"pub_id": {"type": "string"}, "approver": {"type": "string"}},
            ["pub_id", "approver"],
            lambda a: self.dist.approve(a["pub_id"], approver=a["approver"]),
        )
        self._add(
            "weflow_git_pin_contract",
            "Pin shared interface/schema contract files on a repo before spawning concurrent worker agents.",
            {"repo_path": {"type": "string"}, "contract_files": {"type": "array", "items": {"type": "string"}}, "owner_agent": {"type": "string"}},
            ["repo_path", "contract_files"],
            lambda a: self.git_coord.pin_interface_contract(repo_path=a["repo_path"], contract_files=a["contract_files"], owner_agent=a.get("owner_agent", "architect")),
        )
        self._add(
            "weflow_git_allocate",
            "Allocate an isolated Git worktree (`agent/<id>/<task>`) with path/symbol overlap & pinned-contract checks.",
            {
                "repo_path": {"type": "string"},
                "agent_id": {"type": "string"},
                "task_id": {"type": "string"},
                "claimed_paths": {"type": "array", "items": {"type": "string"}},
                "intent_summary": {"type": "string"},
            },
            ["repo_path", "agent_id", "task_id"],
            lambda a: self.git_coord.allocate_worktree(
                repo_path=a["repo_path"],
                agent_id=a["agent_id"],
                task_id=a["task_id"],
                claimed_paths=a.get("claimed_paths"),
                intent_summary=a.get("intent_summary", ""),
            ),
        )
        self._add(
            "weflow_git_integrate",
            "Run Bors-style sequential rebase + Cross-File Python AST Semantic Gate + 0-token verify_cmd gate.",
            {"lease_id": {"type": "string"}, "verify_cmd": {"type": "string"}},
            ["lease_id"],
            lambda a: self.git_coord.enqueue_and_integrate(a["lease_id"], verify_cmd=a.get("verify_cmd")),
        )
        self._add(
            "weflow_git_auto_heal",
            "Autonomously heal a 3-way Git rebase conflict via LLM synthesis + Cross-File AST + 0-token verify_cmd.",
            {"lease_id": {"type": "string"}, "verify_cmd": {"type": "string"}},
            ["lease_id"],
            lambda a: self.git_coord.auto_heal_rebase_conflict(a["lease_id"], verify_cmd=a.get("verify_cmd")),
        )
        self._add(
            "weflow_wechat_probe",
            "Detect running WeChat generation, version, HWNDs, status, and safety capability matrix.",
            {"mode": {"type": "string", "enum": ["probe", "status", "capabilities"]}, "category": {"type": "string"}},
            [],
            self._mcp_wechat_probe,
        )
        self._add(
            "weflow_wechat_chats",
            "Inspect visible WeChat chats, active main chat, or single chat member metadata.",
            {"action": {"type": "string", "enum": ["list", "current", "info"]}, "chat": {"type": "string"}},
            [],
            self._mcp_wechat_chats,
        )
        self._add(
            "weflow_wechat_read_messages",
            "Read visible messages, bootstrap tail anchor, poll new inbound events, or transcribe voice.",
            {
                "action": {"type": "string", "enum": ["read_visible", "bootstrap", "poll", "voice_to_text", "download_media"]},
                "chat": {"type": "string"},
                "limit": {"type": "integer"},
                "msg_id": {"type": "string"},
                "dest_dir": {"type": "string"},
            },
            [],
            self._mcp_wechat_read,
        )
        self._add(
            "weflow_wechat_send",
            "Governed WeChat outbound messaging (text/@mention/image/file/quote/forward/recall, dry_run supported; financial blocked).",
            {
                "action": {"type": "string"},
                "chat": {"type": "string"},
                "text": {"type": "string"},
                "at": {"type": "array", "items": {"type": "string"}},
                "file_path": {"type": "string"},
                "target_msg_id": {"type": "string"},
                "target_chat": {"type": "string"},
                "client_request_id": {"type": "string"},
                "dry_run": {"type": "boolean"},
                "allow_foreground": {"type": "boolean"},
                "approval_token": {"type": "string"},
            },
            ["chat"],
            self._mcp_wechat_send,
        )
        self._add(
            "weflow_wechat_manage_social",
            "Manage WeChat contacts, friend requests, group chats, Moments feed, and owner approval tokens.",
            {
                "action": {"type": "string"},
                "query": {"type": "string"},
                "target": {"type": "string"},
                "text": {"type": "string"},
                "members": {"type": "array", "items": {"type": "string"}},
                "post_id": {"type": "string"},
                "request_id": {"type": "string"},
                "contact_id": {"type": "string"},
                "approver": {"type": "string"},
                "approval_token": {"type": "string"},
            },
            ["action"],
            self._mcp_wechat_social,
        )
        self._add(
            "weflow_wechat_popout",
            "Manage independent background WeChat popout chat windows, gateway mode, and session pin/mute/read.",
            {
                "action": {"type": "string", "enum": ["open", "close", "list", "set_mode", "pause", "pin", "mute", "mark_read"]},
                "chat": {"type": "string"},
                "mode": {"type": "string"},
                "pinned": {"type": "boolean"},
                "muted": {"type": "boolean"},
            },
            ["action"],
            self._mcp_wechat_popout,
        )
        self._add(
            "weflow_egm_packet",
            "Build sanitized EGM cold-review input packet excluding concepts.md.",
            {"root": {"type": "string"}, "stage": {"type": "string", "enum": ["design", "implementation"]}},
            ["root", "stage"],
            lambda a: run_egm_packet(a["root"], a["stage"])[1],
        )
        self._add(
            "weflow_egm_verify",
            "Validate EGM readiness or completion gate and optionally issue cryptographic receipt.",
            {
                "root": {"type": "string"},
                "stage": {"type": "string", "enum": ["readiness", "completion"]},
                "issue_receipt": {"type": "boolean"},
            },
            ["root", "stage"],
            lambda a: run_egm_verify(a["root"], a["stage"], issue_receipt=bool(a.get("issue_receipt", False)))[1],
        )
        self._add(
            "weflow_context_compile",
            "Compile KV-cache-stable dynamic context with role skill disclosure and scratchpad offloading.",
            {
                "role": {"type": "string"},
                "stage": {"type": "string"},
                "intent": {"type": "string"},
                "token_budget": {"type": "integer"},
                "system_rules": {"type": "string"},
                "workspace_facts": {"type": "string"},
                "history": {"type": "array", "items": {"type": "object"}},
                "rag_evidence": {"type": "string"},
            },
            ["role", "intent"],
            lambda a: self.compiler.compile(
                role=str(a.get("role", "dev")),
                stage=str(a.get("stage", "execute")),
                token_budget=int(a.get("token_budget", 2048)),
                system_rules=str(a.get("system_rules", "Follow strict evidence & RBAC boundaries.")),
                workspace_facts=str(a.get("workspace_facts", "")),
                history=list(a.get("history") or []),
                intent=str(a["intent"]),
                rag_evidence=a.get("rag_evidence"),
            ).to_dict(),
        )
        self._add(
            "weflow_skill_discover",
            "Progressively discover eligible Skill cards for caller role, stage, and intent.",
            {
                "role": {"type": "string"},
                "stage": {"type": "string"},
                "intent": {"type": "string"},
                "max_skills": {"type": "integer"},
            },
            ["role", "intent"],
            lambda a: self.compiler.skill_registry.discover(
                role=str(a.get("role", "client")),
                stage=str(a.get("stage", "execute")),
                intent=str(a["intent"]),
                max_skills=int(a.get("max_skills", 3)),
            ).to_dict(),
        )
        self._add(
            "weflow_trace_record",
            "Record redacted AgentOps execution trace and span into SQLite WAL TrajectoryStore.",
            {
                "run_id": {"type": "string"},
                "role": {"type": "string"},
                "model_tier": {"type": "string"},
                "task_summary": {"type": "string"},
                "outcome": {"type": "string"},
                "badcase_category": {"type": "string"},
                "score": {"type": "number"},
                "span_name": {"type": "string"},
                "latency_ms": {"type": "number"},
                "tokens_in": {"type": "integer"},
                "tokens_out": {"type": "integer"},
                "payload": {"type": "object"},
            },
            ["run_id", "role", "task_summary"],
            self._mcp_trace_record,
        )
        self._add(
            "weflow_eval_evolution_gate",
            "Evaluate baseline vs candidate metrics under Handbook Ch. 23 Controlled Self-Evolution Gate.",
            {
                "baseline_pass_rate": {"type": "number"},
                "candidate_pass_rate": {"type": "number"},
                "baseline_avg_tokens": {"type": "number"},
                "candidate_avg_tokens": {"type": "number"},
                "rbac_violations": {"type": "integer"},
                "guardrail_regressions": {"type": "integer"},
                "prescription": {"type": "string"},
            },
            ["baseline_pass_rate", "candidate_pass_rate"],
            self._mcp_eval_gate,
        )
        self._add(
            "weflow_cend_plan_sku_drop",
            "Plan C-End digital product SKU drop across 6 AIGC categories for studio.spartina.tech.",
            {
                "ip_name": {"type": "string"},
                "theme_brief": {"type": "string"},
                "category": {"type": "string", "enum": list(C_END_SKU_CATALOG.keys())},
                "sku_count": {"type": "integer"},
            },
            ["ip_name", "theme_brief"],
            lambda a: plan_sku_drop(
                ip_name=str(a["ip_name"]),
                theme_brief=str(a["theme_brief"]),
                category=str(a.get("category", "4k_wallpaper_drop")),
                sku_count=int(a.get("sku_count", 6)),
            ),
        )
        self._add(
            "weflow_cend_plan_series_video",
            "Generate episodic 9:16 series promo video campaign & Spartina Video MCP batch payload.",
            {
                "ip_name": {"type": "string"},
                "theme_brief": {"type": "string"},
                "category": {"type": "string"},
                "episodes": {"type": "integer"},
                "platforms": {"type": "array", "items": {"type": "string"}},
            },
            ["ip_name", "theme_brief"],
            lambda a: self.cend_video.plan_series_promo_video(
                ip_name=str(a["ip_name"]),
                sku_drop=plan_sku_drop(
                    ip_name=str(a["ip_name"]),
                    theme_brief=str(a["theme_brief"]),
                    category=str(a.get("category", "4k_wallpaper_drop")),
                    sku_count=int(a.get("episodes", 4)),
                ),
                episodes=int(a.get("episodes", 4)),
                platforms=tuple(a.get("platforms") or ("xiaohongshu", "douyin", "instagram_reels", "pinterest")),
            ),
        )
        self._add(
            "wechat_upsert_contact",
            "Upsert WeChat contact identity with trust_tier (internal/client_verified/public_lead) and bound_projects.",
            {
                "contact_id": {"type": "string"},
                "display_name": {"type": "string"},
                "wechat_alias": {"type": "string"},
                "role": {"type": "string"},
                "trust_tier": {"type": "string"},
                "bound_projects": {"type": "array", "items": {"type": "string"}},
            },
            ["contact_id", "display_name"],
            lambda a: self.contacts.upsert_contact(
                str(a["contact_id"]),
                str(a["display_name"]),
                wechat_alias=str(a.get("wechat_alias", "")),
                role=str(a.get("role", "client")),
                trust_tier=str(a.get("trust_tier", "client_verified")),
                bound_projects=a.get("bound_projects"),
            ),
        )
        self._add(
            "wechat_resolve_dm_context",
            "Resolve isolated 1:1 DM private namespaces and RBAC global namespaces for a conversation.",
            {
                "conversation_id": {"type": "string"},
                "sender_id": {"type": "string"},
                "is_dm": {"type": "boolean"},
            },
            ["conversation_id"],
            lambda a: self.contacts.resolve_context_scopes(
                str(a["conversation_id"]),
                sender_id=str(a.get("sender_id", "")),
                is_dm=bool(a.get("is_dm", False)),
            ),
        )
        self._add(
            "wechat_friend_accepted",
            "Handle new WeChat friend acceptance: register isolated dm:<contact_id> route & welcome prompt.",
            {
                "contact_id": {"type": "string"},
                "display_name": {"type": "string"},
                "role": {"type": "string"},
                "trust_tier": {"type": "string"},
                "bound_projects": {"type": "array", "items": {"type": "string"}},
            },
            ["contact_id", "display_name"],
            lambda a: self.contacts.on_friend_accepted(
                str(a["contact_id"]),
                str(a["display_name"]),
                role=str(a.get("role", "lead")),
                trust_tier=str(a.get("trust_tier", "client_verified")),
                bound_projects=a.get("bound_projects"),
            ),
        )
        self._add(
            "wechat_emit_proactive_event",
            "Register an optional proactive rule or emit an event through the debounced approval-gated trigger bus.",
            {
                "event_type": {"type": "string"},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "severity": {"type": "string"},
                "event_key": {"type": "string"},
                "rule_target_chat": {"type": "string"},
                "require_approval": {"type": "boolean"},
            },
            ["event_type", "title"],
            lambda a: self._mcp_emit_event(a),
        )
        self._add(
            "forge_federation_claim_work",
            "Register external agent (Dot/Gemini/AgentContinue) & atomically claim capability-matched work from Federation Hub.",
            {
                "agent_id": {"type": "string"},
                "agent_type": {"type": "string"},
                "capabilities": {"type": "array", "items": {"type": "string"}},
                "enqueue_title": {"type": "string"},
                "enqueue_kind": {"type": "string"},
            },
            ["agent_id"],
            lambda a: self._mcp_fed_claim(a),
        )
        self._add(
            "forge_rsi_trigger_cycle",
            "Trigger a bounded autonomous RSI exploration cycle with duplicate & watermark-brake protection.",
            {
                "trigger": {"type": "string"},
                "max_new_proposals": {"type": "integer"},
                "include_compatibility_matrix": {"type": "boolean"},
            },
            [],
            lambda a: self._mcp_rsi_cycle(a),
        )
        self._add(
            "weflow_context_ledger_search",
            "Search lossless enterprise conversation ledger turns (strictly excludes private/family scopes).",
            {
                "query": {"type": "string"},
                "channel": {"type": "string"},
                "session_id": {"type": "string"},
                "days": {"type": "integer"},
                "limit": {"type": "integer"},
            },
            [],
            lambda a: {
                "turns": self.context_ledger.search_turns(
                    query=str(a.get("query", "")),
                    channel=str(a.get("channel") or "").strip() or None,
                    session_id=str(a.get("session_id") or "").strip() or None,
                    days=int(a.get("days", 30)),
                    limit=int(a.get("limit", 20)),
                )
            },
        )
        self._add(
            "weflow_context_ledger_cold_read",
            "Synthesize RSI cold-read friction & brainstorm topics from lossless enterprise turns (read-only).",
            {"days": {"type": "integer"}, "limit": {"type": "integer"}},
            [],
            lambda a: {
                "stats": self.context_ledger.get_stats(),
                "cold_read": self.context_ledger.synthesize_rsi_cold_read(
                    days=int(a.get("days", 7)), limit=int(a.get("limit", 200))
                ),
            },
        )
        self._add(
            "weflow_growth_list_platforms",
            "List Growth Distribution Engine platform readiness states and compliance rules (read-only).",
            {"project_id": {"type": "string"}, "stage": {"type": "string"}},
            [],
            lambda a: {
                "platforms": self.growth_registry.list_platforms(
                    project_id=str(a.get("project_id") or "default"),
                    stage=str(a.get("stage") or "").strip() or None,
                )
            },
        )
        self._add(
            "weflow_growth_daily_report",
            "Build Daily 20:00 CST Growth operational report with honest N/A metrics without external sends (read-only).",
            {"project_id": {"type": "string"}, "date_cst": {"type": "string"}},
            [],
            lambda a: self.growth_registry.generate_daily_report(
                project_id=str(a.get("project_id") or "default"),
                date_cst=str(a.get("date_cst") or "").strip() or None,
            ),
        )

    def _mcp_emit_event(self, a: dict[str, Any]) -> dict[str, Any]:
        if a.get("rule_target_chat"):
            self.event_bus.upsert_rule(
                f"rule_{a['rule_target_chat']}",
                str(a["event_type"]),
                str(a["rule_target_chat"]),
                min_severity=str(a.get("severity", "info")),
                require_approval=bool(a.get("require_approval", True)),
            )
        return self.event_bus.emit_event(
            str(a["event_type"]),
            str(a["title"]),
            body=str(a.get("body", "")),
            severity=str(a.get("severity", "info")),
            event_key=str(a.get("event_key", "")),
        )

    def _mcp_fed_claim(self, a: dict[str, Any]) -> dict[str, Any]:
        aid = str(a["agent_id"])
        caps = list(a.get("capabilities") or [])
        self.fed_hub.register_agent(aid, str(a.get("agent_type", "external")), caps)
        if a.get("enqueue_title"):
            self.fed_hub.enqueue_work(
                str(a["enqueue_title"]),
                kind=str(a.get("enqueue_kind", "general")),
                required_capabilities=caps,
            )
        work = self.fed_hub.claim_work(aid, capabilities=caps or None)
        return {"claimed": work is not None, "work": work}

    def _mcp_rsi_cycle(self, a: dict[str, Any]) -> dict[str, Any]:
        res = self.rsi_engine.run_cycle(
            trigger=str(a.get("trigger", "mcp_probe")),
            max_new=int(a.get("max_new_proposals", 2)),
        )
        if bool(a.get("include_compatibility_matrix", True)):
            res["compatibility_matrix"] = AgentFederationClient().compatibility_matrix()
        return res

    def _mcp_trace_record(self, a: dict[str, Any]) -> dict[str, Any]:
        tid = self.trace_store.start_trace(
            run_id=str(a["run_id"]),
            role=str(a["role"]),
            model_tier=str(a.get("model_tier", "flash_primary")),
            task_summary=str(a["task_summary"]),
        )
        self.trace_store.record_span(
            tid,
            span_type="tool",
            name=str(a.get("span_name", "execution")),
            tokens_in=int(a.get("tokens_in", 0)),
            tokens_out=int(a.get("tokens_out", 0)),
            latency_ms=float(a.get("latency_ms", 0.0)),
            payload=a.get("payload") or {},
        )
        trace = self.trace_store.finish_trace(
            tid,
            outcome=str(a.get("outcome", "passed")),
            badcase_category=a.get("badcase_category"),
            score=float(a.get("score", 1.0)),
        )
        return {"trace": trace, "stats": self.trace_store.stats()}

    def _mcp_eval_gate(self, a: dict[str, Any]) -> dict[str, Any]:
        base = EvalReport(
            total=10,
            passed=int(round(float(a["baseline_pass_rate"]) * 10)),
            pass_rate=float(a["baseline_pass_rate"]),
            rbac_violations=0,
            guardrail_regressions=0,
            avg_latency_ms=100.0,
            avg_tokens=float(a.get("baseline_avg_tokens", 1000.0)),
        )
        cand = EvalReport(
            total=10,
            passed=int(round(float(a["candidate_pass_rate"]) * 10)),
            pass_rate=float(a["candidate_pass_rate"]),
            rbac_violations=int(a.get("rbac_violations", 0)),
            guardrail_regressions=int(a.get("guardrail_regressions", 0)),
            avg_latency_ms=100.0,
            avg_tokens=float(a.get("candidate_avg_tokens", a.get("baseline_avg_tokens", 1000.0))),
        )
        return self.flywheel.evaluate_evolution_candidate(
            base, cand, prescription=str(a.get("prescription", ""))
        ).to_dict()

    def _mcp_wechat_probe(self, a: dict[str, Any]) -> dict[str, Any]:
        drv = self._get_wechat()
        mode = a.get("mode", "probe")
        if mode == "status":
            return drv.status()
        if mode == "capabilities":
            return {"capabilities": drv.list_capabilities(category=a.get("category"))}
        return drv.probe().to_dict()

    def _mcp_wechat_chats(self, a: dict[str, Any]) -> dict[str, Any]:
        drv = self._get_wechat()
        act = a.get("action", "list")
        if act == "current":
            return drv.get_current_chat()
        if act == "info":
            return drv.get_chat_info(str(a["chat"]))
        return drv.list_chats()

    def _mcp_wechat_read(self, a: dict[str, Any]) -> dict[str, Any]:
        drv = self._get_wechat()
        act = a.get("action", "read_visible")
        if act == "bootstrap":
            return drv.bootstrap_receiver([a["chat"]] if a.get("chat") else None)
        if act == "poll":
            return drv.poll_new_messages([a["chat"]] if a.get("chat") else None)
        if act == "voice_to_text":
            return drv.read_voice_to_text(str(a["chat"]), str(a["msg_id"]))
        if act == "download_media":
            return drv.download_media(str(a["chat"]), str(a["msg_id"]), str(a["dest_dir"]))
        return drv.read_visible_messages(str(a["chat"]), limit=int(a.get("limit", 12)))

    def _mcp_wechat_send(self, a: dict[str, Any]) -> dict[str, Any]:
        drv = self._get_wechat()
        act = str(a.get("action") or "send_text")
        chat = str(a["chat"])
        if act in ("send_red_packet", "send_transfer", "accept_transfer"):
            return drv.send_red_packet(chat=chat)
        if act == "send_image":
            return drv.send_image(chat, str(a["file_path"]), caption=str(a.get("text", "")), allow_foreground=bool(a.get("allow_foreground", False)), dry_run=bool(a.get("dry_run", False)))
        if act == "send_file":
            return drv.send_file(chat, str(a["file_path"]), caption=str(a.get("text", "")), allow_foreground=bool(a.get("allow_foreground", False)), dry_run=bool(a.get("dry_run", False)))
        if act == "quote_reply":
            return drv.quote_reply(chat, str(a["target_msg_id"]), str(a["text"]), allow_foreground=bool(a.get("allow_foreground", False)))
        if act == "forward_message":
            return drv.forward_message(chat, str(a["target_chat"]), str(a["target_msg_id"]))
        if act == "recall_message":
            return drv.recall_message(chat, str(a["target_msg_id"]), approval_token=str(a.get("approval_token", "")))
        return drv.send_text(
            chat,
            str(a.get("text", "")),
            at=a.get("at"),
            client_request_id=a.get("client_request_id"),
            dry_run=bool(a.get("dry_run", False)),
            allow_foreground=bool(a.get("allow_foreground", False)),
        )

    def _mcp_wechat_social(self, a: dict[str, Any]) -> dict[str, Any]:
        drv = self._get_wechat()
        act = str(a["action"])
        tok = str(a.get("approval_token", ""))
        if act == "issue_approval_token":
            return drv.issue_approval_token(str(a["target"]), str(a.get("query", "")), str(a.get("approver", "owner")))
        if act == "list_contacts":
            return {"contacts": drv.list_contacts(query=str(a.get("query", "")))}
        if act == "update_remark":
            return drv.update_contact_remark(str(a["contact_id"]), str(a["text"]), approval_token=tok)
        if act == "list_friend_requests":
            return {"requests": drv.list_friend_requests()}
        if act == "accept_friend_request":
            return drv.accept_friend_request(str(a["request_id"]), approval_token=tok)
        if act == "send_friend_request":
            return drv.send_friend_request(str(a["target"]), greeting=str(a.get("text", "")), approval_token=tok)
        if act == "create_group":
            return drv.create_group(list(a.get("members") or []), name=str(a.get("target", "")), approval_token=tok)
        if act == "invite_group":
            return drv.invite_to_group(str(a["target"]), str(a["query"]), approval_token=tok)
        if act == "remove_group":
            return drv.remove_from_group(str(a["target"]), str(a["query"]), approval_token=tok)
        if act == "rename_group":
            return drv.rename_group(str(a["target"]), str(a["text"]), approval_token=tok)
        if act == "set_group_announcement":
            return drv.set_group_announcement(str(a["target"]), str(a["text"]), approval_token=tok)
        if act == "leave_group":
            return drv.leave_group(str(a["target"]), approval_token=tok)
        if act == "read_moments":
            return {"posts": drv.read_moments()}
        if act == "like_moment":
            return drv.like_moment(str(a["post_id"]))
        if act == "comment_moment":
            return drv.comment_moment(str(a["post_id"]), str(a["text"]))
        if act == "publish_moment":
            return drv.publish_moment(str(a["text"]), approval_token=tok)
        raise ValueError(f"Unknown social action: {act}")

    def _mcp_wechat_popout(self, a: dict[str, Any]) -> dict[str, Any]:
        drv = self._get_wechat()
        act = str(a["action"])
        if act == "open":
            return drv.open_popout_window(str(a["chat"]))
        if act == "close":
            return drv.close_popout_window(str(a["chat"]))
        if act == "list":
            return drv.list_popout_windows()
        if act == "set_mode":
            return drv.set_mode(str(a["mode"]))
        if act == "pause":
            return drv.pause()
        if act == "pin":
            return drv.pin_chat(str(a["chat"]), pinned=bool(a.get("pinned", True)))
        if act == "mute":
            return drv.mute_chat(str(a["chat"]), muted=bool(a.get("muted", True)))
        if act == "mark_read":
            return drv.mark_read(str(a["chat"]))
        raise ValueError(f"Unknown popout action: {act}")

    def _run_and_stage_campaign(self, a: dict[str, Any]) -> dict[str, Any]:
        camp = self.studio.run_campaign(
            project_id=a["project_id"],
            brief=a["brief"],
            platforms=a.get("platforms"),
            source_image_path=a.get("source_image_path"),
            no_ai_allowed=bool(a.get("no_ai_allowed", False)),
        )
        staged = []
        for plat, citem in camp["copy"].items():
            card = camp["cards"][plat]
            st = self.dist.stage_draft(
                project_id=camp["project_id"],
                campaign_id=camp["campaign_id"],
                platform=plat,
                draft={**citem, "image_paths": [s["path"] for s in card["slides"]], "image_path": card["path"]},
            )
            staged.append(st)
        return {"campaign": camp, "staged_publications": staged}

    def handle_jsonrpc(self, req: dict[str, Any]) -> dict[str, Any] | None:
        method = req.get("method", "")
        req_id = req.get("id")
        if method.startswith("notifications/"):
            return None
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "weflow-harness", "version": __version__},
                },
            }
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        self.readonly_registry.annotate_schema(name, schema)
                        for name, (schema, _) in self._tools.items()
                    ]
                },
            }
        if method == "tools/call":
            params = req.get("params") or {}
            tname = str(params.get("name") or "")
            targs = dict(params.get("arguments") or {})
            if tname not in self._tools:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {tname}"}}
            try:
                out = self._tools[tname][1](targs)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}], "isError": False},
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True},
                }
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def serve_stdio(self) -> None:
        for line in sys.stdin:
            s = line.strip()
            if not s:
                continue
            resp = self.handle_jsonrpc(json.loads(s))
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
