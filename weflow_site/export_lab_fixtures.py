"""Export sanitized, Python-verified fixtures for the interactive WeFlow Harness Lab.

Runs real WeFlow-Harness modules inside an isolated temporary directory so every
fixture constant, retrieval score, hash, pruning count, and guardrail outcome in
``weflow_site/lab/fixtures/verified-weflow-fixtures.json`` matches Python execution.

Usage:
    python weflow_site/export_lab_fixtures.py
    python weflow_site/export_lab_fixtures.py --check
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import gc
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from weflow import __version__
from weflow.agentops import TrajectoryStore, redact_sensitive
from weflow.context_compiler import DynamicContextCompiler, ScratchpadOffloader
from weflow.distribution import GrowthDistributionRegistry, SocialDistributionHub
from weflow.distribution.growth_registry import DEFAULT_GROWTH_PLATFORMS, READINESS_STATES
from weflow.forge_bridge import LocalFederationHub, LocalRSIEngine
from weflow.forge_bridge.mcp_readonly_registry import MCPReadOnlyAnnotationRegistry
from weflow.git_pool.coordinator import ConcurrentGitCoordinator
from weflow.mcp_server import WEFLOW_PURE_READ_TOOLS, WeFlowMCPServer
from weflow.memory.context_ledger import (
    PRIVATE_EXACT_TOKENS,
    PRIVATE_PREFIXES,
    VALID_CHANNELS,
    LosslessContextLedger,
    is_private_scope,
)
from weflow.multimodal.studio import MultimodalStudio
from weflow.orchestration.context_cache import RoleToolPruner
from weflow.power_context.engine import PowerContextEngine
from weflow.rag.engine import (
    ALLOWED_DOMAINS_BY_ROLE,
    PROVENANCE_RANK,
    HybridRAGStore,
    ProvenanceLockError,
    validate_hard_guardrails,
)
from weflow.wechat import ContactDirectory, MockWeChatBackend, ProactiveEventBus, WeChatEventStore, WeChatSuperDriver
from weflow_site.sanitization import scan_tier_b

FIXTURE_PATH = Path(__file__).resolve().parent / "lab" / "fixtures" / "verified-weflow-fixtures.json"


def _compute_package_counts() -> dict[str, int]:
    pkg = REPO_ROOT / "weflow"
    subpkgs = [p for p in pkg.iterdir() if p.is_dir() and (p / "__init__.py").exists()]
    top_pys = [p for p in pkg.iterdir() if p.is_file() and p.suffix == ".py"]
    all_pys = [p for p in pkg.rglob("*.py") if "__pycache__" not in p.parts]
    return {
        "subpackages": len(subpkgs),
        "top_modules": len([p for p in top_pys if p.name != "__init__.py"]),
        "top_py_files": len(top_pys),
        "total_py_files": len(all_pys),
        "pillars": 16,
    }


def _close_quietly(obj: Any) -> None:
    try:
        close_fn = getattr(obj, "close", None)
        if callable(close_fn):
            close_fn()
            return
        conn = getattr(obj, "_conn", None)
        if conn is not None:
            conn.close()
    except Exception:
        pass


def build_verified_fixtures() -> dict[str, Any]:
    """Execute real WeFlow subsystems under an isolated temp dir and return sanitized fixtures."""
    tmp_ctx = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    tmp = Path(tmp_ctx.name)
    closables: list[Any] = []
    try:
        rag = HybridRAGStore(db_path=tmp / "rag.db")
        studio = MultimodalStudio(output_root=tmp / "studio", rag_store=rag)
        dist = SocialDistributionHub(db_path=tmp / "dist.db")
        git_coord = ConcurrentGitCoordinator(db_path=tmp / "git.db", worktree_root=tmp / "wt")
        wechat_store = WeChatEventStore(tmp / "wechat_events.db")
        wechat_driver = WeChatSuperDriver(backend=MockWeChatBackend(), store=wechat_store)
        compiler = DynamicContextCompiler(ScratchpadOffloader(tmp / "scratch", threshold_chars=2400))
        trace_store = TrajectoryStore(tmp / "agentops.db")
        contacts = ContactDirectory(tmp / "contacts.db")
        event_bus = ProactiveEventBus(tmp / "events.db")
        fed_hub = LocalFederationHub(tmp / "federation.db")
        rsi_engine = LocalRSIEngine(tmp / "rsi.db")
        context_ledger = LosslessContextLedger(tmp / "context_ledger.db")
        growth_registry = GrowthDistributionRegistry(tmp / "growth.db")
        power_context = PowerContextEngine(tmp / "power_context.sqlite3")

        closables.extend([
            context_ledger,
            power_context,
            contacts,
            event_bus,
            fed_hub,
            rsi_engine,
            wechat_driver,
            trace_store,
        ])

        mcp = WeFlowMCPServer(
            rag=rag,
            studio=studio,
            dist=dist,
            git_coord=git_coord,
            wechat_driver=wechat_driver,
            compiler=compiler,
            trace_store=trace_store,
            contacts=contacts,
            event_bus=event_bus,
            fed_hub=fed_hub,
            rsi_engine=rsi_engine,
            context_ledger=context_ledger,
            growth_registry=growth_registry,
        )

        rpc_list = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) or {}
        raw_tools = list((rpc_list.get("result") or {}).get("tools") or [])
        ro_registry = MCPReadOnlyAnnotationRegistry(WEFLOW_PURE_READ_TOOLS)
        mcp_all: list[dict[str, Any]] = []
        for t in raw_tools:
            name = str(t["name"])
            hints = dict(t.get("annotations") or ro_registry.annotations_for(name))
            mcp_all.append({
                "name": name,
                "readOnlyHint": bool(hints.get("readOnlyHint", False)),
                "idempotentHint": bool(hints.get("idempotentHint", False)),
                "destructiveHint": bool(hints.get("destructiveHint", False)),
                "description": str(t.get("description") or "").strip(),
            })
        tool_names = [t["name"] for t in mcp_all]
        ro_names = sorted(t["name"] for t in mcp_all if t["readOnlyHint"])
        small_pruner_pool = tool_names[:16]

        # ---- Scenario 1: Scope Matrix (PowerContextEngine) ----
        isolated_family_scope = "group:\u5bb6"
        isolated_hash = hashlib.sha256(isolated_family_scope.encode("utf-8")).hexdigest()[:12]
        power_context.ensure_scope("project:open-showcase", scope_type="project", display_name="Open Showcase", project_id="open-showcase")
        power_context.commit_artifact(
            "art_arch_v1",
            "org:spartina",
            "architecture_note",
            "Decoupled Harness Control Plane",
            "Control plane owns context ledger, RBAC SQL filtering, and git worktree arbitration.",
            created_by="architect",
        )
        power_context.commit_artifact(
            "art_open_showcase",
            "project:open-showcase",
            "spec_note",
            "Showcase Delivery Spec",
            "Public technical documentation uses self-contained Light figures and zero-network parity fixtures.",
            created_by="dev",
        )
        power_context.commit_artifact(
            "art_private_family",
            isolated_family_scope,
            "personal_note",
            "Private Household Schedule",
            "School pickup and weekend errands remain strictly isolated from enterprise queries.",
            created_by="owner",
        )

        enterprise_recall = power_context.recall(
            ["org:spartina", "project:open-showcase", isolated_family_scope],
            "Decoupled Harness",
            token_budget=2400,
            caller_scope="",
        )
        private_recall = power_context.recall(
            ["org:spartina", isolated_family_scope],
            "Schedule",
            token_budget=2400,
            caller_scope=isolated_family_scope,
        )
        cross_private_denied = power_context.recall(
            [isolated_family_scope],
            "Schedule",
            token_budget=2400,
            caller_scope="project:open-showcase",
        )

        # ---- Scenario 2: 4-Tier RBAC Hybrid RAG & Hard Guardrails ----
        rag_docs = [
            (
                "open-showcase",
                "public_client",
                "Harness Decoupling",
                "WeFlow-Harness decouples deterministic safety gates and RBAC SQL filtering from model weight swaps across 34 MCP tools.",
                "user_fact",
            ),
            (
                "open-showcase",
                "welcoming_showcase",
                "Showcase Benchmarks",
                "Zero-dependency browser lab mirrors Python behavior across scope isolation, RBAC retrieval, prefix compilation, MCP pruning, and social readiness.",
                "verified_system",
            ),
            (
                "open-showcase",
                "private_company",
                "Unit Cost & Margin Schedule",
                "Internal gross margin band 38 percent and supplier wholesale tier USD 42/unit are restricted to sales and dev callers.",
                "verified_system",
            ),
            (
                "open-showcase",
                "internal_dev",
                "Internal Staging Operations",
                "Staging tunnel rotation and operator diagnostics require internal_dev clearance and never surface to client callers.",
                "verified_system",
            ),
        ]
        for pid, dom, title, body, prov in rag_docs:
            rag.ingest_text(project_id=pid, domain=dom, title=title, content=body, provenance=prov)

        provenance_lock_blocked = False
        try:
            rag.ingest_text(
                project_id="open-showcase",
                domain="public_client",
                title="Harness Decoupling",
                content="Unverified AI overwrite attempt on locked user fact.",
                provenance="ai_candidate",
            )
        except ProvenanceLockError:
            provenance_lock_blocked = True

        rbac_role_runs: dict[str, Any] = {}
        for role in ("client", "welcoming", "sales", "dev"):
            res = rag.retrieve("Harness Decoupling Showcase Margin Internal", caller_role=role, project_id="open-showcase")
            rbac_role_runs[role] = {
                "allowed_domains": list(res["allowed_domains"]),
                "abstained": bool(res["abstained"]),
                "abstain_reason": str(res["abstain_reason"]),
                "vector_active": bool(res["vector_active"]),
                "top_vec_score": float(res["top_vec_score"]),
                "top_bm25_score": float(res["top_bm25_score"]),
                "hit_domains": [h["domain"] for h in res["hits"]],
                "hit_sections": [h["section"] for h in res["hits"]],
            }

        abstain_probe = rag.retrieve(
            "quantumflux nonexistent secretmargin calibration",
            caller_role="client",
            project_id="open-showcase",
        )
        guardrail_sample = validate_hard_guardrails(
            "Connect 127.0.0.1 using sk-test1234567890ab at /etc/secrets/token",
            target_domain="public_client",
        )

        # ---- Scenario 3: Lossless Context Ledger & DynamicContextCompiler ----
        context_ledger.record_turn("forge_chat", "sess_arch_01", "user", "Verify KV prefix hash stability before opening issue.", scope_id="project:open-showcase")
        context_ledger.record_turn("grass_enterprise", "sess_arch_01", "assistant", "Prefix hash remains deterministic when system rules stay immutable.", scope_id="project:open-showcase")
        context_ledger.record_turn("super_agent", "sess_arch_01", "tool", "Pruned write tools under read-only mode to keep 11 tools active.", scope_id="project:open-showcase")
        grass_private_rejected = False
        try:
            context_ledger.record_turn("grass_enterprise", "sess_priv_01", "user", "Family reminder outside work.", scope_id=isolated_family_scope)
        except PermissionError:
            grass_private_rejected = True
        forge_private_rec = context_ledger.record_turn("forge_chat", "sess_priv_01", "user", "Family reminder outside work.", scope_id=isolated_family_scope)
        context_ledger.record_turn("forge_chat", "sess_arch_02", "user", "Confirm fail-closed MCP annotations remain intact.", scope_id="project:open-showcase")

        ledger_stats = context_ledger.get_stats()
        ledger_search_hits = context_ledger.search_turns("Prefix hash", limit=10)
        private_search_hits = context_ledger.search_turns("Family reminder", limit=10)
        trace_redaction_sample = redact_sensitive("Check 127.0.0.1 with sk-test1234567890ab safely.")

        sys_rules = "Fail-closed RBAC and deterministic verification gates govern every harness action."
        c1 = compiler.compile(
            role="dev",
            stage="execute",
            token_budget=2048,
            system_rules=sys_rules,
            workspace_facts="Repo clean, 108 baseline tests passing.",
            history=[{"role": "user", "content": "Inspect context prefix."}],
            intent="Compile execute short context",
        )
        long_facts = ("Architecture checkpoint entry covering immutable KV prefix caching. " * 60).strip()
        c2 = compiler.compile(
            role="dev",
            stage="execute",
            token_budget=2048,
            system_rules=sys_rules,
            workspace_facts=long_facts,
            history=[{"role": "user", "content": "Inspect context prefix."}, {"role": "assistant", "content": "Checking scratchpad offload."}],
            intent="Compile execute long context",
        )
        c_stage_change = compiler.compile(
            role="dev",
            stage="plan",
            token_budget=2048,
            system_rules=sys_rules,
            workspace_facts="Repo clean, 108 baseline tests passing.",
            history=[{"role": "user", "content": "Inspect context prefix."}],
            intent="Compile plan context",
        )

        # ---- Scenario 4: MCP Pruning (RoleToolPruner) ----
        ro_empty_query = RoleToolPruner.prune(
            "",
            tool_names,
            threshold=20,
            read_only_tools_only=True,
            read_only_tools=WEFLOW_PURE_READ_TOOLS,
        )
        rw_coding_query = RoleToolPruner.prune(
            "forge bug diff",
            tool_names,
            threshold=20,
            read_only_tools_only=False,
            read_only_tools=WEFLOW_PURE_READ_TOOLS,
        )
        rw_inventory_query = RoleToolPruner.prune(
            "list tools",
            tool_names,
            threshold=20,
            read_only_tools_only=False,
            read_only_tools=WEFLOW_PURE_READ_TOOLS,
        )
        fail_closed_none_ro = RoleToolPruner.prune(
            "wechat send",
            tool_names,
            threshold=20,
            read_only_tools_only=True,
            read_only_tools=None,
        )
        small_pool_untouched = RoleToolPruner.prune(
            "anything",
            small_pruner_pool,
            threshold=20,
            read_only_tools_only=False,
            read_only_tools=WEFLOW_PURE_READ_TOOLS,
        )

        # ---- Scenario 5: Growth Distribution Registry ----
        def _try_schedule(project_id: str, platform_id: str, account_id: str, *, approved: bool, daily_limit: int) -> tuple[dict[str, Any], str]:
            try:
                res = growth_registry.schedule_or_fail_closed(
                    project_id, platform_id, account_id, approved=approved, daily_limit=daily_limit
                )
                return {"allowed": True, "status": str(res["status"])}, str(res["job_id"])
            except PermissionError as exc:
                return {"allowed": False, "error": str(exc)}, ""

        for state in READINESS_STATES[1:]:
            growth_registry.set_readiness("open-showcase", "07", state, actor="owner")
        for state in ("AUTHORIZED", "TESTED", "PUBLIC_VERIFIED"):
            growth_registry.set_readiness("open-showcase", "06", state, actor="owner")

        sched_mastodon_ok, jid_1 = _try_schedule("open-showcase", "07", "acct_mast", approved=True, daily_limit=3)
        sched_mastodon_2, jid_2 = _try_schedule("open-showcase", "07", "acct_mast", approved=True, daily_limit=3)
        if not jid_1 or not jid_2 or not sched_mastodon_2["allowed"]:
            raise RuntimeError("Expected two approved PRODUCTION_READY Mastodon jobs to schedule cleanly")
        sched_tiktok_blocked, _ = _try_schedule("open-showcase", "35", "acct_tk", approved=True, daily_limit=3)
        sched_bluesky_unapproved, _ = _try_schedule("open-showcase", "06", "acct_bsky", approved=False, daily_limit=3)

        q1 = growth_registry.reserve_daily_quota("acct_bsky", "06", "2026-12-09", limit=2)
        q2 = growth_registry.reserve_daily_quota("acct_bsky", "06", "2026-12-09", limit=2)
        q3 = growth_registry.reserve_daily_quota("acct_bsky", "06", "2026-12-09", limit=2)

        rec_ver_raw = growth_registry.reconcile_ambiguous_timeout("open-showcase", jid_1, remote_post_id="remote_post_9981")
        rec_unc_raw = growth_registry.reconcile_ambiguous_timeout("open-showcase", jid_2, remote_post_id="")

        growth_registry.set_emergency_stop(True, actor="owner", reason="drill_halt")
        sched_during_estop, _ = _try_schedule("open-showcase", "07", "acct_mast", approved=True, daily_limit=3)
        growth_registry.set_emergency_stop(False, actor="owner", reason="drill_resume")
        daily_report = growth_registry.generate_daily_report("open-showcase", date_cst="2026-12-09")

        payload: dict[str, Any] = {
            "weflow_version": str(__version__),
            "package_counts": _compute_package_counts(),
            "mcp_tools": {
                "total_count": len(mcp_all),
                "read_only_count": len(ro_names),
                "write_count": len(mcp_all) - len(ro_names),
                "read_only": ro_names,
                "all": mcp_all,
            },
            "small_pruner_pool": small_pruner_pool,
            "role_allowed_domains": {k: list(v) for k, v in ALLOWED_DOMAINS_BY_ROLE.items()},
            "provenance_rank": dict(PROVENANCE_RANK),
            "valid_channels": sorted(VALID_CHANNELS),
            "private_exact_tokens_ascii": sorted(t for t in PRIVATE_EXACT_TOKENS if t.isascii()),
            "private_prefixes_ascii": sorted(t for t in PRIVATE_PREFIXES if t.isascii()),
            "private_exact_token_sha256s": sorted(hashlib.sha256(t.encode("utf-8")).hexdigest() for t in PRIVATE_EXACT_TOKENS),
            "private_prefix_sha256s": sorted(hashlib.sha256(t.encode("utf-8")).hexdigest() for t in PRIVATE_PREFIXES),
            "readiness_states": list(READINESS_STATES),
            "growth_platforms": [asdict(p) for p in DEFAULT_GROWTH_PLATFORMS],
            "scenarios": {
                "scope_matrix": {
                    "corpus_documents": [
                        {
                            "id": "doc_org_arch",
                            "scope_id": "org:spartina",
                            "title": "Decoupled Harness Control Plane",
                            "summary": "Control plane owns context ledger, RBAC SQL filtering, and git worktree arbitration.",
                        },
                        {
                            "id": "doc_proj_showcase",
                            "scope_id": "project:open-showcase",
                            "title": "Showcase Delivery Spec",
                            "summary": "Public technical documentation uses self-contained Light figures and zero-network parity fixtures.",
                        },
                        {
                            "id": "doc_priv_household",
                            "scope_id": "group:private-isolated",
                            "title": "Private Household Schedule",
                            "summary": "Personal errands strictly isolated from enterprise queries.",
                        },
                    ],
                    "enterprise_default_recall": {
                        "effective_scopes": list(enterprise_recall.get("effective_scopes") or []),
                        "isolated_private_excluded": isolated_family_scope not in (enterprise_recall.get("effective_scopes") or []),
                        "items_returned": len(enterprise_recall.get("items") or []),
                        "tokens_used": int(enterprise_recall.get("tokens_used") or 0),
                    },
                    "private_caller_isolation": {
                        "isolated_scope_sha256_prefix": isolated_hash,
                        "effective_scope_count": len(private_recall.get("effective_scopes") or []),
                        "enterprise_leak_count": sum(
                            1
                            for item in (private_recall.get("items") or [])
                            if item.get("scope_id") in ("org:spartina", "project:open-showcase")
                        ),
                        "items_returned": len(private_recall.get("items") or []),
                    },
                    "cross_private_denied": {
                        "effective_scopes": list(cross_private_denied.get("effective_scopes") or []),
                        "items_returned": len(cross_private_denied.get("items") or []),
                    },
                    "is_private_scope_check": {
                        "private_token_flagged": is_private_scope(isolated_family_scope),
                        "enterprise_token_flagged": is_private_scope("project:open-showcase"),
                    },
                },
                "rbac_retrieval": {
                    "corpus_documents": [
                        {
                            "chunk_id": f"c_{i + 1}",
                            "project_id": pid,
                            "domain": dom,
                            "section": title,
                            "content": body,
                            "provenance": prov,
                        }
                        for i, (pid, dom, title, body, prov) in enumerate(rag_docs)
                    ],
                    "provenance_lock_blocked": provenance_lock_blocked,
                    "roles": rbac_role_runs,
                    "abstain_probe": {
                        "abstained": bool(abstain_probe["abstained"]),
                        "abstain_reason": str(abstain_probe["abstain_reason"]),
                        "llm_tokens_burned": 0,
                        "hit_count": len(abstain_probe["hits"]),
                    },
                    "guardrail_sample": {
                        "passed": bool(guardrail_sample.get("passed")),
                        "violations": list(guardrail_sample.get("violations") or []),
                        "sanitized_text": str(guardrail_sample.get("sanitized_text") or ""),
                    },
                },
                "ledger_and_compiler": {
                    "ledger_stats": {
                        "total_turns": int(ledger_stats.get("total_turns") or 0),
                        "channels_recorded": sorted((ledger_stats.get("by_channel") or {}).keys()),
                        "channel_counts": {k: int(v.get("count") or 0) for k, v in sorted((ledger_stats.get("by_channel") or {}).items())},
                        "grass_enterprise_private_rejected": grass_private_rejected,
                        "forge_chat_private_rsi_eligible": int(forge_private_rec.get("rsi_eligible", -1)),
                        "private_excluded": len(private_search_hits) == 0,
                    },
                    "search_prefix_hits": len(ledger_search_hits),
                    "trace_redaction_sample": str(trace_redaction_sample),
                    "compile_execute_short": {
                        "prefix_hash": c1.prefix_hash,
                        "prefix_hash_len": len(c1.prefix_hash),
                        "est_tokens": int(c1.est_tokens),
                        "offloaded_count": len(c1.offloaded_artifacts),
                    },
                    "compile_execute_long": {
                        "prefix_hash": c2.prefix_hash,
                        "prefix_hash_identical_across_turns": c1.prefix_hash == c2.prefix_hash,
                        "est_tokens": int(c2.est_tokens),
                        "offloaded_count": len(c2.offloaded_artifacts),
                        "offloaded_scratch_ids": [a.scratch_id for a in c2.offloaded_artifacts],
                    },
                    "compile_plan_stage_change": {
                        "prefix_hash": c_stage_change.prefix_hash,
                        "differs_from_execute": c_stage_change.prefix_hash != c1.prefix_hash,
                    },
                },
                "mcp_pruning": {
                    "ro_empty_query": {
                        "input_count": len(tool_names),
                        "threshold": 20,
                        "output_count": len(ro_empty_query),
                        "tools": ro_empty_query,
                    },
                    "rw_coding_query": {
                        "query": "forge bug diff",
                        "input_count": len(tool_names),
                        "threshold": 20,
                        "output_count": len(rw_coding_query),
                        "tools": rw_coding_query,
                    },
                    "rw_inventory_query": {
                        "query": "list tools",
                        "input_count": len(tool_names),
                        "threshold": 20,
                        "output_count": len(rw_inventory_query),
                        "tools": rw_inventory_query,
                    },
                    "fail_closed_none_ro": {
                        "output_count": len(fail_closed_none_ro),
                        "tools": fail_closed_none_ro,
                    },
                    "small_pool_untouched": {
                        "input_count": len(small_pruner_pool),
                        "threshold": 20,
                        "output_count": len(small_pool_untouched),
                        "tools": small_pool_untouched,
                    },
                },
                "growth_dispatch": {
                    "mastodon_production_approved": sched_mastodon_ok,
                    "tiktok_tier_c_blocked": sched_tiktok_blocked,
                    "bluesky_unapproved_blocked": sched_bluesky_unapproved,
                    "quota_reservations": [q1, q2, q3],
                    "reconcile_verified": {"status": str(rec_ver_raw["status"])},
                    "reconcile_uncertain": {"status": str(rec_unc_raw["status"])},
                    "blocked_during_emergency_stop": sched_during_estop,
                    "daily_report": daily_report,
                },
            },
        }
        return payload
    finally:
        for obj in closables:
            _close_quietly(obj)
        gc.collect()
        tmp_ctx.cleanup()


def main() -> int:
    parser = argparse.ArgumentParser(description="Export or verify verified-weflow-fixtures.json.")
    parser.add_argument("--check", action="store_true", help="Fail if committed JSON drifts from Python behavior or fails Tier-B.")
    args = parser.parse_args()

    payload = build_verified_fixtures()
    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    tier_b_issues = scan_tier_b(serialized, label="verified-weflow-fixtures.json", forbid_cjk_home=True)
    if tier_b_issues:
        for issue in tier_b_issues:
            print(f"[ERROR] {issue}", file=sys.stderr)
        return 1

    if args.check:
        if not FIXTURE_PATH.exists():
            print(f"[ERROR] Missing fixture file: {FIXTURE_PATH}", file=sys.stderr)
            return 1
        existing = FIXTURE_PATH.read_text(encoding="utf-8")
        if existing != serialized:
            print(f"[ERROR] Fixture drift detected in {FIXTURE_PATH}", file=sys.stderr)
            return 1
        print(f"verified-weflow-fixtures.json matches Python {payload['weflow_version']} ({payload['mcp_tools']['total_count']} tools, {len(payload['growth_platforms'])} platforms)")
        return 0

    FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_PATH.write_text(serialized, encoding="utf-8", newline="\n")
    print(f"Wrote {FIXTURE_PATH} ({len(serialized)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
