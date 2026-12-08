"""WeFlow-Harness v5.0 — Unified Command-Line Interface (`weflow` / `python -m weflow.cli`)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from weflow import __version__
from weflow.distribution.connectors import SocialDistributionHub
from weflow.git_pool.coordinator import ConcurrentGitCoordinator
from weflow.harness_proxy import HarnessedAgentProxy, serve_harness_http
from weflow.mcp_server import WeFlowMCPServer
from weflow.multimodal.studio import MultimodalStudio
from weflow.rag.engine import HybridRAGStore, validate_hard_guardrails


def _print_json(data: object) -> None:
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="weflow",
        description=f"WeFlow-Harness v{__version__} — Super-Agent Harness CLI, OpenAI Proxy & MCP Server",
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

    sub.add_parser("mcp", help="Run JSON-RPC 2.0 Stdio MCP Server (10 tools)")

    p_sv = sub.add_parser("serve", help="Run OpenAI-compatible Harness Proxy HTTP Server (/v1/chat/completions)")
    p_sv.add_argument("--host", default="127.0.0.1")
    p_sv.add_argument("--port", type=int, default=8790)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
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
