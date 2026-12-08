"""WeFlow-Harness v5.0 — OpenAI-Compatible Harness Gateway Proxy & HTTP Server (`weflow serve`).

Wraps any raw OpenAI-compatible LLM (`vLLM`, `llama.cpp`, `Strata`, `OpenAI`) with 5 virtual
harnessed model profiles on `/v1/models` and `/v1/chat/completions`:
  - `weflow-rag-client`    : 4-tier RBAC `client` Hybrid RAG + 0-token Hard Abstention + Fact Guardrails
  - `weflow-rag-welcoming` : `welcoming` (迎宾群) RAG showcase + cross-client price redaction
  - `weflow-rag-sales`     : `sales` (`public_client + private_company`) RAG + guardrails
  - `weflow-rag-dev`       : `dev` full cross-repo RAG
  - `weflow-agent-publisher`: Autonomous Multi-Turn Tool-Calling Multimodal & Multi-Platform Social Publisher
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import time
from typing import Any, Callable
import urllib.request

from weflow.distribution.connectors import SocialDistributionHub
from weflow.multimodal.studio import MultimodalStudio
from weflow.rag.engine import HybridRAGStore, validate_hard_guardrails

HARNESS_PROFILES: dict[str, dict[str, str]] = {
    "weflow-rag-client": {"mode": "rag", "role": "client", "description": "RBAC public_client Hybrid RAG + 0-token Abstention + Guardrails"},
    "weflow-rag-welcoming": {"mode": "rag", "role": "welcoming", "description": "Welcoming Showcase Hybrid RAG + Price Isolation"},
    "weflow-rag-sales": {"mode": "rag", "role": "sales", "description": "Sales Commercial Hybrid RAG + Guardrails"},
    "weflow-rag-dev": {"mode": "rag", "role": "dev", "description": "Full Cross-Repo Engineering & Research Hybrid RAG"},
    "weflow-agent-publisher": {"mode": "publisher", "role": "sales", "description": "Autonomous Tool-Calling Multimodal & Multi-Platform Social Publisher"},
}


class HarnessedAgentProxy:
    """Runnable OpenAI-compatible Harness Middleware empowering raw LLMs with RAG, Guardrails, Vision & Publishing."""

    def __init__(
        self,
        *,
        rag_store: HybridRAGStore | None = None,
        studio: MultimodalStudio | None = None,
        dist_hub: SocialDistributionHub | None = None,
        upstream_base_url: str | None = None,
        upstream_model: str = "qwen38-flash-next",
        upstream_api_key: str = "",
        upstream_chat_fn: Callable[[list[dict[str, Any]], list[dict[str, Any]] | None], dict[str, Any]] | None = None,
    ) -> None:
        self.rag = rag_store or HybridRAGStore()
        self.studio = studio or MultimodalStudio(rag_store=self.rag)
        self.dist = dist_hub or SocialDistributionHub()
        self.upstream_base_url = (upstream_base_url or os.environ.get("WEFLOW_LLM_BASE_URL") or "").rstrip("/")
        self.upstream_model = upstream_model or os.environ.get("WEFLOW_LLM_MODEL", "qwen38-flash-next")
        self.upstream_api_key = upstream_api_key or os.environ.get("WEFLOW_LLM_API_KEY", "")
        self.upstream_chat_fn = upstream_chat_fn

    def list_models(self) -> dict[str, Any]:
        ts = int(time.time())
        return {
            "object": "list",
            "data": [
                {"id": mid, "object": "model", "created": ts, "owned_by": "weflow-harness", "description": cfg["description"]}
                for mid, cfg in HARNESS_PROFILES.items()
            ],
        }

    def _call_upstream(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        if self.upstream_chat_fn is not None:
            return self.upstream_chat_fn(messages, tools)
        if not self.upstream_base_url:
            raise RuntimeError("Set `WEFLOW_LLM_BASE_URL` or pass `upstream_chat_fn` to call an upstream LLM")
        url = self.upstream_base_url if self.upstream_base_url.endswith("/chat/completions") else f"{self.upstream_base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.upstream_api_key:
            headers["Authorization"] = f"Bearer {self.upstream_api_key}"
        payload: dict[str, Any] = {"model": self.upstream_model, "messages": messages, "temperature": 0.2}
        if tools:
            payload["tools"] = tools
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=120.0) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def chat_completions(self, body: dict[str, Any]) -> dict[str, Any]:
        model_id = str(body.get("model") or "weflow-rag-client")
        prof = HARNESS_PROFILES.get(model_id, HARNESS_PROFILES["weflow-rag-client"])
        messages = list(body.get("messages") or [])
        user_text = next((str(m.get("content") or "") for m in reversed(messages) if m.get("role") == "user"), "")
        comp_id = f"chatcmpl-weflow-{int(time.time() * 1000)}"

        if prof["mode"] == "rag":
            llm_cb = (
                (lambda msgs: self._call_upstream(msgs)["choices"][0]["message"]["content"])
                if (self.upstream_chat_fn is not None or bool(self.upstream_base_url))
                else None
            )
            ans = self.rag.grounded_answer(
                user_text,
                caller_role=prof["role"],
                project_id=body.get("project_id"),
                llm_fn=llm_cb,
            )
            return {
                "id": comp_id,
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model_id,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": ans["answer"]}, "finish_reason": "stop"}],
                "x_weflow_harness": {
                    "mode": "rag",
                    "abstained": ans["abstained"],
                    "zero_llm_tokens_burned": ans["zero_llm_tokens_burned"],
                    "citations": ans["citations"],
                    "guardrail_audit": ans["guardrail_audit"],
                    "numeric_faithfulness": ans["numeric_faithfulness"],
                },
            }

        # Autonomous Tool-Calling Multimodal Publisher Mode
        tools_schema = [
            {
                "type": "function",
                "function": {
                    "name": "create_and_stage_campaign",
                    "description": "Produce multimodal posters + RAG-verified copy and stage REVIEW_REQUIRED drafts across social platforms.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "project_id": {"type": "string"},
                            "brief": {"type": "string"},
                            "platforms": {"type": "array", "items": {"type": "string"}},
                            "no_ai_allowed": {"type": "boolean"},
                        },
                        "required": ["project_id", "brief"],
                    },
                },
            }
        ]
        convo: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": "你是受事实与合规护栏保护的多模态创作与全平台分发智能体。需要创作并投递草稿时请调用 `create_and_stage_campaign`。",
            },
            *messages,
        ]
        tool_trace: list[dict[str, Any]] = []
        reply_text = ""

        for _ in range(3):
            res = self._call_upstream(convo, tools_schema)
            msg = res["choices"][0]["message"]
            tcalls = msg.get("tool_calls") or []
            if not tcalls:
                reply_text = str(msg.get("content") or "")
                break
            convo.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tcalls})
            for tc in tcalls:
                fn = tc.get("function") or {}
                args = json.loads(fn.get("arguments") or "{}") if isinstance(fn.get("arguments"), str) else dict(fn.get("arguments") or {})
                camp = self.studio.run_campaign(
                    project_id=str(args.get("project_id") or "default"),
                    brief=str(args.get("brief") or user_text),
                    platforms=args.get("platforms") or ["xiaohongshu", "wechat_oa", "linkedin"],
                    no_ai_allowed=bool(args.get("no_ai_allowed", False)),
                )
                staged = []
                for plat, citem in camp["copy"].items():
                    card = camp["cards"][plat]
                    draft_in = {**citem, "image_paths": [s["path"] for s in card["slides"]], "image_path": card["path"]}
                    st = self.dist.stage_draft(
                        project_id=camp["project_id"],
                        campaign_id=camp["campaign_id"],
                        platform=plat,
                        draft=draft_in,
                    )
                    staged.append({"platform": plat, "pub_id": st.get("pub_id"), "status": st.get("status")})
                out_obj = {"campaign_id": camp["campaign_id"], "poster_qc": camp["poster_qc"], "staged_drafts": staged}
                tool_trace.append({"tool": fn.get("name"), "result": out_obj})
                convo.append({"role": "tool", "tool_call_id": tc.get("id") or "call_1", "name": fn.get("name") or "create_and_stage_campaign", "content": json.dumps(out_obj, ensure_ascii=False)})

        guard = validate_hard_guardrails(reply_text, target_domain="public_client")
        return {
            "id": comp_id,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model_id,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": guard["sanitized_text"]}, "finish_reason": "stop"}],
            "x_weflow_harness": {"mode": "publisher", "tool_calls_executed": len(tool_trace), "tool_trace": tool_trace, "guardrail_audit": guard},
        }


def serve_harness_http(proxy: HarnessedAgentProxy, *, host: str = "127.0.0.1", port: int = 8790) -> None:
    """Run an OpenAI-compatible HTTP server exposing `/v1/models` and `/v1/chat/completions`."""

    class _Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, obj: dict[str, Any]) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            if self.path.startswith("/v1/models"):
                self._send(200, proxy.list_models())
            elif self.path.startswith("/health"):
                self._send(200, {"ok": True, "rag": proxy.rag.stats()})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path.startswith("/v1/chat/completions"):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n).decode("utf-8")) if n > 0 else {}
                self._send(200, proxy.chat_completions(body))
            else:
                self._send(404, {"error": "not found"})

        def log_message(self, fmt: str, *args: Any) -> None:
            return

    srv = ThreadingHTTPServer((host, port), _Handler)
    print(f"WeFlow-Harness v5.0 OpenAI Proxy listening on http://{host}:{port}/v1")
    srv.serve_forever()
