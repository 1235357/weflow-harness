"""WeFlow-Harness v5.13.0 — Lazy-Loading Unified Command-Line Interface (`weflow` / `python -m weflow.cli`)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from weflow import __version__

_C_END_CATEGORIES: tuple[str, ...] = (
    "4k_wallpaper_drop",
    "live_animated_wallpaper",
    "printable_wall_art_set",
    "icon_widget_theme_pack",
    "creator_notion_template_pack",
    "phone_case_merch_art",
)


def _print_json(data: object) -> None:
    if sys.stdout is None:
        return
    try:
        sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        sys.stdout.flush()
    except OSError:
        pass


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="weflow",
        description=f"WeFlow-Harness v{__version__} — Super-Agent Harness CLI, Thin-Edge Offload & MCP Server",
    )
    p.add_argument("--state-dir", default=".weflow", help="Directory for SQLite state & outputs (default: .weflow)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Show RAG, RBAC & Distribution ledger status")

    p_ing = sub.add_parser("rag-ingest", help="Ingest a file or text into the 4-tier RBAC Hybrid RAG store")
    p_ing.add_argument("--project", required=True)
    p_ing.add_argument("--domain", default="public_client", choices=["public_client", "welcoming_showcase", "private_company", "internal_dev"])
    p_ing.add_argument("--provenance", default="verified_system", choices=["user_fact", "verified_system", "ai_candidate"])
    p_ing.add_argument("--file", help="Path to .md/.txt/.json/.pdf/.docx file")
    p_ing.add_argument("--title", default="Fact")
    p_ing.add_argument("--text", help="Inline text to ingest")

    p_q = sub.add_parser("rag-query", help="Query 4-tier Fail-Closed RBAC Hybrid RAG")
    p_q.add_argument("query")
    p_q.add_argument("--role", default="client", choices=["client", "welcoming", "sales", "dev"])
    p_q.add_argument("--project", default=None)

    p_g = sub.add_parser("guardrail-check", help="Validate text against 5 deterministic hard guardrails")
    p_g.add_argument("text")
    p_g.add_argument("--domain", default="public_client")

    p_st = sub.add_parser("studio-campaign", help="Run Multimodal Studio & stage REVIEW_REQUIRED social drafts")
    p_st.add_argument("--project", required=True)
    p_st.add_argument("--brief", required=True)
    p_st.add_argument("--image", default=None, help="Optional real product photo path")
    p_st.add_argument("--no-ai-allowed", action="store_true", help="Lock real product photo SHA-256")
    p_st.add_argument("--platforms", default="xiaohongshu,wechat_oa,instagram,linkedin")

    p_dl = sub.add_parser("dist-list", help="List staged/published items in SocialDistributionHub")
    p_dl.add_argument("--project", default=None)

    p_da = sub.add_parser("dist-approve", help="Human-approve a staged publication")
    p_da.add_argument("pub_id")
    p_da.add_argument("--approver", required=True)

    p_ga = sub.add_parser("git-allocate", help="Allocate an isolated multi-agent Git worktree")
    p_ga.add_argument("--repo", required=True)
    p_ga.add_argument("--agent", required=True)
    p_ga.add_argument("--task", required=True)
    p_ga.add_argument("--paths", default="", help="Comma-separated claimed relative paths")
    p_ga.add_argument("--intent", default="")

    p_gi = sub.add_parser("git-integrate", help="Integrate worktree via Rebase + Cross-File AST + 0-token gate")
    p_gi.add_argument("lease_id")
    p_gi.add_argument("--verify-cmd", default=None)

    p_gh = sub.add_parser("git-heal", help="Autonomously heal a 3-way Git conflict via LLM + AST + 0-token gate")
    p_gh.add_argument("lease_id")
    p_gh.add_argument("--verify-cmd", default=None)

    sub.add_parser("mcp", help="Run JSON-RPC 2.0 Stdio MCP Server (30 tools)")

    p_sv = sub.add_parser("serve", help="Run OpenAI-compatible Harness Proxy HTTP Server (/v1/chat/completions)")
    p_sv.add_argument("--host", default="127.0.0.1")
    p_sv.add_argument("--port", type=int, default=8790)

    p_ef = sub.add_parser("egm-freeze", help="Freeze an EGM design or implementation manifest")
    p_ef.add_argument("--root", required=True)
    p_ef.add_argument("--kind", required=True, choices=["design", "implementation"])

    p_ep = sub.add_parser("egm-packet", help="Build a cold-review input packet (excluding concepts.md)")
    p_ep.add_argument("--root", required=True)
    p_ep.add_argument("--stage", required=True, choices=["design", "implementation"])

    p_ev = sub.add_parser("egm-verify", help="Verify EGM readiness or completion gate")
    p_ev.add_argument("--root", required=True)
    p_ev.add_argument("--stage", required=True, choices=["readiness", "completion"])
    p_ev.add_argument("--issue-receipt", action="store_true")

    sub.add_parser("wechat-probe", help="Detect live desktop WeChat client without focus steal or DB access")

    p_wc = sub.add_parser("wechat-capabilities", help="Print Personal WeChat Super-Driver capability matrix")
    p_wc.add_argument("--category", default=None)

    p_wg = sub.add_parser("wechat-gateway", help="Run GrassGatewayAdapter-compatible WeChat Super-Driver HTTP server")
    p_wg.add_argument("--host", default="127.0.0.1")
    p_wg.add_argument("--port", type=int, default=8765)
    p_wg.add_argument("--api-key", default="")
    p_wg.add_argument("--allow-all-chats", action="store_true")
    p_wg.add_argument("--mock", action="store_true", help="Use stateful MockWeChatBackend instead of live Win32")

    p_cc = sub.add_parser("context-compile", help="Compile budgeted KV-stable context & progressively disclosed skills")
    p_cc.add_argument("--role", default="dev", choices=["client", "welcoming", "sales", "dev"])
    p_cc.add_argument("--stage", default="execute", choices=["plan", "execute", "verify", "reply"])
    p_cc.add_argument("--intent", required=True)
    p_cc.add_argument("--budget", type=int, default=2048)
    p_cc.add_argument("--facts", default="")

    p_ev_ops = sub.add_parser("agentops-eval", help="Harvest badcase trajectories & check Controlled Self-Evolution Gate")
    p_ev_ops.add_argument("--baseline-pass", type=float, default=0.8)
    p_ev_ops.add_argument("--candidate-pass", type=float, default=0.9)
    p_ev_ops.add_argument("--prescription", default="Upgrade context compiler skill routing")

    p_csku = sub.add_parser("cend-sku-plan", help="Plan C-End digital product SKU drop for studio.spartina.tech")
    p_csku.add_argument("--ip", required=True)
    p_csku.add_argument("--brief", required=True)
    p_csku.add_argument("--category", default="4k_wallpaper_drop", choices=_C_END_CATEGORIES)
    p_csku.add_argument("--count", type=int, default=6)

    p_cvid = sub.add_parser("cend-video-series", help="Plan 9:16 episodic promo video campaign & Video MCP batch")
    p_cvid.add_argument("--ip", required=True)
    p_cvid.add_argument("--brief", required=True)
    p_cvid.add_argument("--category", default="4k_wallpaper_drop", choices=_C_END_CATEGORIES)
    p_cvid.add_argument("--episodes", type=int, default=4)

    p_fh = sub.add_parser("federation-heartbeat", help="Probe local AgentContinue /readyz and register/watch heartbeat with Spartina Forge")
    p_fh.add_argument("--forge-url", default="", help="Full Forge registration URL. Required unless using --dry-run.")
    p_fh.add_argument("--readyz-url", default="http://127.0.0.1:39140/readyz")
    p_fh.add_argument("--agent-id", default="agentcontinue-win-v45")
    p_fh.add_argument("--dry-run", action="store_true")
    p_fh.add_argument("--watch", action="store_true", help="Continuously keep heartbeat alive on --interval seconds")
    p_fh.add_argument("--interval", type=float, default=90.0, help="Heartbeat interval in seconds when --watch is enabled")
    p_fh.add_argument("--max-ticks", type=int, default=0, help="Maximum watch ticks (0 = unlimited)")
    p_fh.add_argument("--log-file", default="", help="Optional JSONL path to append heartbeat tick receipts")
    p_fh.add_argument("--low-power", action="store_true", help="Enable Windows thin-edge preset (adaptive 240-300s interval, WS trim, 64KB compact log, IDLE priority)")
    p_fh.add_argument("--edge-mode", default="", help="Optional federation edge mode (e.g. thin)")
    p_fh.add_argument("--heartbeat-ttl", type=int, default=0, help="Optional stale TTL in seconds (120..900)")
    p_fh.add_argument("--adaptive", action="store_true", help="Adopt server recommended_interval_s dynamically")
    p_fh.add_argument("--compact-log", action="store_true", help="Write compact ~180B summary entries to --log-file")
    p_fh.add_argument("--max-log-bytes", type=int, default=65536, help="Log rotation threshold in bytes (default: 65536)")
    p_fh.add_argument("--quiet", action="store_true", help="Suppress per-tick stdout output during --watch")

    p_es = sub.add_parser("edge-status", help="Show zero-dependency Windows edge telemetry and optional server offload plan")
    p_es.add_argument("--forge-url", default="", help="Optional Forge base URL for the offload plan. Defaults to local telemetry only.")
    p_es.add_argument("--no-remote", action="store_true", help="Collect local Win32 telemetry only without hitting Forge")

    p_eo = sub.add_parser("edge-offload", help="Query a configured Forge service or media worker")
    p_eo.add_argument("--forge-url", default="", help="Forge base URL for all actions except node15-telemetry.")
    p_eo.add_argument("--worker-url", "--node15-url", dest="node15_url", metavar="BASE_URL", default="", help="Media worker base URL for node15-telemetry.")
    p_eo.add_argument("--action", default="offload-plan", choices=["offload-plan", "github-repo", "owner-memory", "compile-brief", "org-snapshots", "node15-telemetry"])
    p_eo.add_argument("--repo", default="", help="Repository in OWNER/REPO format for github-repo.")
    p_eo.add_argument("--resource", default="summary")
    p_eo.add_argument("--project", default="", help="Project ID for compile-brief.")
    p_eo.add_argument("--goal", default="")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "egm-freeze":
        from weflow.egm import run_egm_freeze

        code, payload = run_egm_freeze(args.root, args.kind)
        _print_json(payload)
        return code
    if args.cmd == "egm-packet":
        from weflow.egm import run_egm_packet

        code, payload = run_egm_packet(args.root, args.stage)
        _print_json(payload)
        return code
    if args.cmd == "egm-verify":
        from weflow.egm import run_egm_verify

        code, payload = run_egm_verify(args.root, args.stage, issue_receipt=args.issue_receipt)
        _print_json(payload)
        return code
    if args.cmd == "wechat-probe":
        from weflow.wechat import Win32WeChatBackend

        _print_json(Win32WeChatBackend().detect_client().to_dict())
        return 0
    if args.cmd == "wechat-capabilities":
        from weflow.wechat import list_capabilities

        caps = list_capabilities(category=args.category)
        _print_json({"count": len(caps), "db_access": "disabled-by-policy", "capabilities": caps})
        return 0
    if args.cmd == "edge-status":
        from weflow.edge_heartbeat import collect_windows_edge_telemetry
        from weflow.edge_offload import ThinEdgeOffloadRouter

        out: dict[str, object] = {"version": __version__, "telemetry": collect_windows_edge_telemetry()}
        if args.forge_url.strip() and not args.no_remote:
            try:
                out["offload_plan"] = ThinEdgeOffloadRouter(forge_base_url=args.forge_url).fetch_offload_plan()
            except Exception as exc:
                out["offload_plan_error"] = f"{type(exc).__name__}: {exc}"
        _print_json(out)
        return 0
    if args.cmd == "edge-offload":
        from weflow.edge_offload import ThinEdgeOffloadRouter

        if args.action == "node15-telemetry":
            if not args.node15_url.strip():
                parser.error("node15-telemetry requires --worker-url")
        elif not args.forge_url.strip():
            parser.error(f"{args.action} requires --forge-url")
        if args.action == "github-repo" and not args.repo.strip():
            parser.error("github-repo requires --repo OWNER/REPO")
        if args.action == "compile-brief" and not args.project.strip():
            parser.error("compile-brief requires --project")
        router = ThinEdgeOffloadRouter(forge_base_url=args.forge_url, node15_base_url=args.node15_url)
        if args.action == "offload-plan":
            _print_json(router.fetch_offload_plan())
        elif args.action == "github-repo":
            _print_json(router.query_github_repo(args.repo, resource=args.resource))
        elif args.action == "owner-memory":
            _print_json(router.fetch_owner_memory())
        elif args.action == "compile-brief":
            _print_json(router.compile_brief(args.project, args.goal or "Synchronize cluster status"))
        elif args.action == "org-snapshots":
            _print_json(router.fetch_org_snapshots())
        elif args.action == "node15-telemetry":
            _print_json(router.probe_node15_telemetry())
        return 0
    if args.cmd == "federation-heartbeat":
        from weflow.forge_bridge import AgentContinueFederationBridge

        if not args.dry_run and not args.forge_url.strip():
            parser.error("federation-heartbeat requires --forge-url unless using --dry-run")
        bridge = AgentContinueFederationBridge(
            readyz_url=args.readyz_url,
            forge_register_url=args.forge_url,
            agent_id=args.agent_id,
        )
        low_power = bool(args.low_power)
        edge_mode = args.edge_mode.strip() or ("thin" if low_power else "")
        ttl = int(args.heartbeat_ttl) if int(args.heartbeat_ttl) > 0 else (600 if low_power else None)
        if args.watch and not args.dry_run:
            max_ticks = int(args.max_ticks) if int(args.max_ticks) > 0 else None
            log_file = args.log_file.strip() or None
            interval_s = float(args.interval) if float(args.interval) != 90.0 or not low_power else 240.0
            on_tick = None if (low_power or args.quiet) else _print_json
            ticks = bridge.run_heartbeat_loop(
                interval_s=interval_s,
                max_ticks=max_ticks,
                log_file=log_file,
                on_tick=on_tick,
                max_log_bytes=int(args.max_log_bytes),
                compact_log=bool(args.compact_log or low_power),
                adaptive_interval=bool(args.adaptive or low_power),
                edge_mode=edge_mode,
                heartbeat_ttl_s=ttl,
                include_host_telemetry=low_power,
                trim_working_set=low_power,
                lower_priority=low_power,
            )
            return 0 if any(t.get("ok") for t in ticks) else 1
        out = bridge.probe_and_register(
            dry_run=bool(args.dry_run),
            edge_mode=edge_mode,
            heartbeat_ttl_s=ttl,
        )
        _print_json(out)
        return 0 if out.get("ok") else 1
    if args.cmd == "wechat-gateway":
        from weflow.wechat import (
            MockWeChatBackend,
            SafetyPolicy,
            WeChatEventStore,
            WeChatGatewayServer,
            WeChatSuperDriver,
            Win32WeChatBackend,
        )

        sdir = Path(args.state_dir)
        backend = MockWeChatBackend() if args.mock else Win32WeChatBackend()
        policy = SafetyPolicy(allow_all_chats=bool(args.allow_all_chats))
        drv = WeChatSuperDriver(
            backend=backend,
            policy=policy,
            store=WeChatEventStore(db_path=sdir / "wechat_gateway.db"),
        )
        srv = WeChatGatewayServer(drv, host=args.host, port=args.port, api_key=args.api_key)
        _print_json({"status": "listening", "base_url": srv.base_url, "mock": bool(args.mock), "db_access": "disabled-by-policy"})
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            srv.stop()
            drv.close()
        return 0

    if args.cmd == "context-compile":
        from weflow.context_compiler import DynamicContextCompiler, ProgressiveSkillRegistry, ScratchpadOffloader

        sdir = Path(args.state_dir)
        compiler = DynamicContextCompiler(ScratchpadOffloader(sdir / "scratch"), ProgressiveSkillRegistry())
        res = compiler.compile(
            role=args.role,
            stage=args.stage,
            token_budget=args.budget,
            system_rules="Follow fail-closed RBAC & EGM evidence requirements.",
            workspace_facts=args.facts,
            history=[],
            intent=args.intent,
        )
        _print_json(res.to_dict())
        return 0
    if args.cmd == "agentops-eval":
        from weflow.agentops import EvalReport, GoldenEvalFlywheel, TrajectoryStore

        sdir = Path(args.state_dir)
        store = TrajectoryStore(sdir / "agentops.db")
        fly = GoldenEvalFlywheel(store)
        harvested = fly.harvest_badcases_to_golden()
        base = EvalReport(10, int(round(args.baseline_pass * 10)), args.baseline_pass, 0, 0, 100.0, 1000.0)
        cand = EvalReport(10, int(round(args.candidate_pass * 10)), args.candidate_pass, 0, 0, 95.0, 980.0)
        gate = fly.evaluate_evolution_candidate(base, cand, prescription=args.prescription)
        _print_json({"harvested_golden": len(harvested), "stats": store.stats(), "gate": gate.to_dict()})
        return 0
    if args.cmd == "cend-sku-plan":
        from weflow.c_end_studio import plan_sku_drop

        _print_json(plan_sku_drop(args.ip, args.brief, category=args.category, sku_count=args.count))
        return 0
    if args.cmd == "cend-video-series":
        from weflow.c_end_studio import CEndSeriesVideoOrchestrator, plan_sku_drop
        from weflow.distribution.connectors import SocialDistributionHub

        sdir = Path(args.state_dir)
        dist = SocialDistributionHub(db_path=sdir / "distribution.db")
        drop = plan_sku_drop(args.ip, args.brief, category=args.category, sku_count=args.episodes)
        orch = CEndSeriesVideoOrchestrator(dist_hub=dist)
        _print_json(orch.plan_series_promo_video(args.ip, drop, episodes=args.episodes))
        return 0

    from weflow.distribution.connectors import SocialDistributionHub
    from weflow.git_pool.coordinator import ConcurrentGitCoordinator
    from weflow.harness_proxy import HarnessedAgentProxy, serve_harness_http
    from weflow.mcp_server import WeFlowMCPServer
    from weflow.multimodal.studio import MultimodalStudio
    from weflow.rag.engine import HybridRAGStore, validate_hard_guardrails

    sdir = Path(args.state_dir)
    rag = HybridRAGStore(db_path=sdir / "rag.db")
    dist = SocialDistributionHub(db_path=sdir / "distribution.db")
    studio = MultimodalStudio(output_root=sdir / "studio_outputs", rag_store=rag)
    git_c = ConcurrentGitCoordinator(db_path=sdir / "git_pool.db", worktree_root=sdir / "worktrees")

    if args.cmd == "status":
        _print_json({"version": __version__, "rag": rag.stats(), "distribution_watermark": dist.check_watermark()})
    elif args.cmd == "rag-ingest":
        if args.file:
            _print_json(rag.ingest_file(project_id=args.project, domain=args.domain, file_path=args.file, provenance=args.provenance))
        elif args.text:
            _print_json(rag.ingest_text(project_id=args.project, domain=args.domain, title=args.title, content=args.text, provenance=args.provenance))
        else:
            raise SystemExit("Provide either --file or --text")
    elif args.cmd == "rag-query":
        _print_json(rag.grounded_answer(args.query, caller_role=args.role, project_id=args.project))
    elif args.cmd == "guardrail-check":
        _print_json(validate_hard_guardrails(args.text, target_domain=args.domain))
    elif args.cmd == "studio-campaign":
        plats = [x.strip() for x in args.platforms.split(",") if x.strip()]
        camp = studio.run_campaign(project_id=args.project, brief=args.brief, platforms=plats, source_image_path=args.image, no_ai_allowed=args.no_ai_allowed)
        staged = []
        for plat, citem in camp["copy"].items():
            card = camp["cards"][plat]
            exp_dir = (Path(camp["active_image_path"]).parent / "xiaohongshu_pack") if plat == "xiaohongshu" else None
            staged.append(
                dist.stage_draft(
                    project_id=args.project,
                    campaign_id=camp["campaign_id"],
                    platform=plat,
                    draft={**citem, "image_paths": [s["path"] for s in card["slides"]], "image_path": card["path"]},
                    export_dir=exp_dir,
                )
            )
        _print_json({"campaign_id": camp["campaign_id"], "poster_qc": camp["poster_qc"], "staged": staged})
    elif args.cmd == "dist-list":
        _print_json(dist.list_publications(project_id=args.project))
    elif args.cmd == "dist-approve":
        _print_json(dist.approve(args.pub_id, approver=args.approver))
    elif args.cmd == "git-allocate":
        paths = [x.strip() for x in args.paths.split(",") if x.strip()]
        _print_json(git_c.allocate_worktree(repo_path=args.repo, agent_id=args.agent, task_id=args.task, claimed_paths=paths, intent_summary=args.intent))
    elif args.cmd == "git-integrate":
        _print_json(git_c.enqueue_and_integrate(args.lease_id, verify_cmd=args.verify_cmd))
    elif args.cmd == "git-heal":
        _print_json(git_c.auto_heal_rebase_conflict(args.lease_id, verify_cmd=args.verify_cmd))
    elif args.cmd == "mcp":
        WeFlowMCPServer(rag=rag, studio=studio, dist=dist, git_coord=git_c).serve_stdio()
    elif args.cmd == "serve":
        serve_harness_http(HarnessedAgentProxy(rag_store=rag, studio=studio, dist_hub=dist), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
