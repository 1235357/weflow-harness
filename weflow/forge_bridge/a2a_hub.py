"""Google A2A AgentCard, HMAC-SHA256 Webhook Auth & Tech-to-Client Translator."""
from __future__ import annotations

import hashlib
import hmac
from typing import Any


def build_agent_card(name: str, base_url: str, *, version: str = "4.0.0") -> dict[str, Any]:
    base = base_url.rstrip("/")
    return {
        "name": name,
        "version": version,
        "url": base,
        "protocolVersion": "0.2.0",
        "capabilities": {
            "streaming": True,
            "pushNotifications": True,
            "stateTransitionHistory": True,
        },
        "endpoints": {
            "a2a_send": f"{base}/a2a/tasks/send",
            "a2a_webhook": f"{base}/a2a/webhook",
            "openai_proxy": f"{base}/v1/chat/completions",
        },
    }


def sign_payload(raw_body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_signature(raw_body: bytes, header: str, secret: str) -> bool:
    if not secret:
        return True
    if not (header or "").startswith("sha256="):
        return False
    return hmac.compare_digest(header, sign_payload(raw_body, secret))


def translate_for_client(payload: dict[str, Any], *, max_chars: int = 180) -> str:
    tid = str(payload.get("task_id") or "unknown")[:24]
    st = str(payload.get("forge_state") or payload.get("state") or "UNKNOWN").upper()
    summary = str(payload.get("final_summary") or payload.get("error_message") or "").replace("\n", " ").strip()
    if st in ("COMPLETED", "DONE"):
        msg = f"后台任务已完成（{tid}）：{summary or '已通过自动化验证，可查收交付物。'}"
    elif st == "REVIEW_REQUIRED":
        msg = f"后台任务待确认（{tid}）：{summary or '阶段产物已就绪，请审阅。'}"
    else:
        msg = f"后台任务状态更新（{tid}，{st}）：{summary or '已记录至审计台账。'}"
    return msg if len(msg) <= max_chars else msg[: max_chars - 1] + "…"
