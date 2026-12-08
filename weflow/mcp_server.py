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
from weflow.distribution.connectors import SocialDistributionHub
from weflow.git_pool.coordinator import ConcurrentGitCoordinator
from weflow.multimodal.studio import MultimodalStudio
from weflow.rag.engine import HybridRAGStore, validate_hard_guardrails


class WeFlowMCPServer:
    """Runnable JSON-RPC 2.0 MCP Server with full `initialize`, `tools/list`, and `tools/call`."""

    def __init__(
        self,
        *,
        rag: HybridRAGStore | None = None,
        studio: MultimodalStudio | None = None,
        dist: SocialDistributionHub | None = None,
        git_coord: ConcurrentGitCoordinator | None = None,
    ) -> None:
        self.rag = rag or HybridRAGStore()
        self.studio = studio or MultimodalStudio(rag_store=self.rag)
        self.dist = dist or SocialDistributionHub()
        self.git_coord = git_coord or ConcurrentGitCoordinator()
        self._tools: dict[str, tuple[dict[str, Any], Callable[[dict[str, Any]], Any]]] = {}
        self._register_tools()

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
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": [s for s, _ in self._tools.values()]}}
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
