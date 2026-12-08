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
from weflow.egm import run_egm_packet, run_egm_verify
from weflow.git_pool.coordinator import ConcurrentGitCoordinator
from weflow.multimodal.studio import MultimodalStudio
from weflow.rag.engine import HybridRAGStore, validate_hard_guardrails
from weflow.wechat import WeChatSuperDriver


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
    ) -> None:
        self.rag = rag or HybridRAGStore()
        self.studio = studio or MultimodalStudio(rag_store=self.rag)
        self.dist = dist or SocialDistributionHub()
        self.git_coord = git_coord or ConcurrentGitCoordinator()
        self._wechat_driver = wechat_driver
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
