"""Agent-driven scheduled report dispatcher, relative delay parser & CRM honesty helper (stdlib-only)."""
from __future__ import annotations

import math
import re
import time
from datetime import datetime
from typing import Any, Callable
from zoneinfo import ZoneInfo

_PUNCT_SPACE_RE = re.compile(r"[\s，。！？；：、,.!?;:\"'“”‘’（）()【】\[\]\-]+")
_MOCK_ACCOUNT_RE = re.compile(r"^(demo-)|(-demo)$", re.IGNORECASE)
_URL_RE = re.compile(r"https?://[^\s\"']+", re.IGNORECASE)
_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE)


def compute_relative_run_at(
    delay_minutes: float | int | None = None,
    delay_seconds: float | int | None = None,
    *,
    tz_name: str = "Asia/Shanghai",
    now_epoch: float | None = None,
    max_delay_seconds: int = 30 * 86400,
) -> str:
    """Deterministically convert finite relative delays into timezone-aware ISO-8601 run_at."""
    if delay_minutes is None and delay_seconds is None:
        raise ValueError("either delay_minutes or delay_seconds must be supplied")

    total_s = 0.0
    for raw, mult in ((delay_minutes, 60.0), (delay_seconds, 1.0)):
        if raw is None:
            continue
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError("delay must be a finite numeric value")
        val = float(raw)
        if math.isnan(val) or math.isinf(val) or val < 0:
            raise ValueError("delay must be finite and non-negative")
        total_s += val * mult

    if total_s < 1.0 or total_s > float(max_delay_seconds):
        raise ValueError(f"total delay must be within [1, {max_delay_seconds}] seconds")

    base_epoch = time.time() if now_epoch is None else float(now_epoch)
    target_dt = datetime.fromtimestamp(base_epoch + total_s, ZoneInfo(tz_name))
    return target_dt.isoformat(timespec="seconds")


def _normalize_for_echo(text: str) -> str:
    return _PUNCT_SPACE_RE.sub("", (text or "").strip()).lower()


def is_verbatim_echo(directive: str, reply: str) -> bool:
    """Detect empty outputs, exact copies, or thin polite wrappers around short directives."""
    norm_r = _normalize_for_echo(reply)
    if not norm_r:
        return True
    norm_d = _normalize_for_echo(directive)
    if not norm_d:
        return False
    if norm_r == norm_d:
        return True
    if len(norm_d) >= 8 and norm_d in norm_r and (len(norm_r) - len(norm_d)) < 12:
        return True
    return False


class AgentReportDispatcher:
    """Fail-closed dispatcher: ACL gate -> read-only Agent synthesis -> anti-echo -> delivery."""

    def __init__(
        self,
        synthesizer: Callable[..., dict[str, Any]],
        sender: Callable[..., dict[str, Any]],
        acl_checker: Callable[[str], bool] | None = None,
    ) -> None:
        self._synthesizer = synthesizer
        self._sender = sender
        self._acl_checker = acl_checker

    def dispatch(
        self,
        *,
        chat_id: str,
        directive: str,
        schedule_id: str = "",
        scheduled_for: float = 0.0,
        title: str = "",
    ) -> dict[str, Any]:
        req_id = f"sched-{schedule_id}-{int(scheduled_for)}" if schedule_id else f"report-{int(time.time() * 1000)}"
        clean_chat = (chat_id or "").strip()
        clean_dir = (directive or "").strip()
        if not clean_chat or not clean_dir:
            return {
                "delivered": False,
                "permanent_failure": True,
                "synthesized_by_agent": False,
                "reason": "missing_chat_or_directive",
                "request_id": req_id,
            }

        if self._acl_checker is not None:
            try:
                allowed = bool(self._acl_checker(clean_chat))
            except Exception as exc:
                return {
                    "delivered": False,
                    "permanent_failure": True,
                    "synthesized_by_agent": False,
                    "reason": f"acl_denied: {exc}",
                    "request_id": req_id,
                }
            if not allowed:
                return {
                    "delivered": False,
                    "permanent_failure": True,
                    "synthesized_by_agent": False,
                    "reason": "acl_denied",
                    "request_id": req_id,
                }

        synth = self._synthesizer(target_chat=clean_chat, title=title, directive=clean_dir)
        if not isinstance(synth, dict) or not synth.get("ok"):
            return {
                "delivered": False,
                "permanent_failure": True,
                "synthesized_by_agent": False,
                "reason": str((synth or {}).get("reason") or "synthesis_failed"),
                "request_id": req_id,
            }

        body = str(synth.get("body") or synth.get("reply") or "").strip()
        if is_verbatim_echo(clean_dir, body):
            return {
                "delivered": False,
                "permanent_failure": True,
                "synthesized_by_agent": False,
                "reason": "verbatim_echo_rejected",
                "request_id": req_id,
            }

        final_text = f"【{title.strip()}】\n{body}" if title.strip() and not body.startswith(f"【{title.strip()}】") else body
        send_res = self._sender(chat=clean_chat, text=final_text, client_request_id=req_id)
        delivered = bool((send_res or {}).get("status") in ("sent", "queued") or (send_res or {}).get("sent"))
        return {
            "delivered": delivered,
            "permanent_failure": False,
            "synthesized_by_agent": True,
            "reason": "ok" if delivered else str((send_res or {}).get("error") or "delivery_failed"),
            "request_id": req_id,
            "text": final_text,
        }


def _sanitize_reason(raw: str) -> str:
    clean = _BEARER_RE.sub("Bearer [redacted]", _URL_RE.sub("[url]", raw or ""))
    return clean.strip()[:120]


def classify_crm_telemetry(summary: dict[str, Any]) -> dict[str, Any]:
    """Classify CRM telemetry honestly so mock/demo or blocked endpoints never masquerade as live metrics."""
    metrics = (summary or {}).get("metrics") or {}
    accounts = list((metrics.get("accounts") or {}).get("value") or [])
    mock_accounts: list[str] = []
    for acct in accounts:
        aid = str((acct or {}).get("account_id") or "").strip()
        pid = str((acct or {}).get("project_id") or "").strip()
        if _MOCK_ACCOUNT_RE.search(aid) or _MOCK_ACCOUNT_RE.search(pid):
            mock_accounts.append(aid or pid)

    all_mock = len(accounts) > 0 and len(mock_accounts) == len(accounts)
    some_mock = len(mock_accounts) > 0

    blocked_fields: list[dict[str, str]] = []
    for key in ("crm_companies", "crm_eligible_contacts", "crm_replies", "crm_send_quota"):
        entry = metrics.get(key) or {}
        if isinstance(entry, dict) and entry.get("blocked"):
            blocked_fields.append({"field": key, "reason": _sanitize_reason(str(entry["blocked"]))})

    if all_mock or blocked_fields:
        badge = "演示引擎 / 生产凭据待授权" if all_mock else "生产接口部分受限"
    elif some_mock:
        badge = "含混合演示账号"
    elif not accounts:
        badge = "未接入激活账号"
    else:
        badge = "真实生产遥测在线"

    return {
        "production_verified": bool(accounts) and not some_mock and not blocked_fields,
        "all_mock_accounts": all_mock,
        "mixed_mock_accounts": some_mock and not all_mock,
        "mock_accounts": mock_accounts,
        "blocked_fields": blocked_fields,
        "status_badge": badge,
    }
