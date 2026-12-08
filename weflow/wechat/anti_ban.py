"""Anti-ban pacing, financial redline firewall, whitelist enforcement, and single-use approval tokens."""
from __future__ import annotations

import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Callable

from .models import (
    ActionRisk,
    FORBIDDEN_FINANCIAL_ACTIONS,
    GatewayMode,
    WECHAT_CAPABILITY_MATRIX,
    WeChatError,
    WeChatPolicyViolation,
)

_CHAT_SCOPED_ACTIONS = frozenset(
    {
        "send_text",
        "send_image",
        "send_file",
        "send_mention",
        "quote_reply",
        "forward_message",
        "recall_message",
        "open_popout_window",
        "close_popout_window",
        "pin_chat",
        "mute_chat",
        "mark_read",
        "invite_to_group",
        "remove_from_group",
        "rename_group",
        "set_group_announcement",
        "leave_group",
    }
)


@dataclass
class SafetyPolicy:
    mode: GatewayMode = GatewayMode.BACKGROUND_ONLY
    allow_send: bool = True
    allow_all_chats: bool = False
    chat_whitelist: tuple[str, ...] = ()
    per_chat_limit: int = 12
    per_chat_window_s: float = 60.0
    global_limit: int = 60
    global_window_s: float = 60.0
    jitter_range_s: tuple[float, float] = (0.0, 0.0)
    approval_ttl_s: float = 300.0


class WeChatSafetyShield:
    """Fail-closed safety governor sitting in front of all WeChat UIA/Win32 drivers."""

    def __init__(
        self,
        policy: SafetyPolicy | None = None,
        *,
        clock: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        self.policy = policy or SafetyPolicy()
        self._clock = clock or time.monotonic
        self._sleeper = sleeper or time.sleep
        self._lock = threading.RLock()
        self._global_ts: deque[float] = deque()
        self._chat_ts: dict[str, deque[float]] = defaultdict(deque)
        self._tokens: dict[str, dict[str, Any]] = {}
        self._audit: deque[dict[str, Any]] = deque(maxlen=500)

    def _record_audit(self, action: str, target: str, allowed: bool, code: str, detail: str = "") -> None:
        self._audit.append(
            {
                "ts": time.time(),
                "action": action,
                "target": target,
                "allowed": allowed,
                "code": code,
                "detail": detail[:240],
            }
        )

    def audit_log(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._audit)
            return items[-max(1, limit) :]

    def issue_approval_token(self, action: str, target: str, approver: str) -> dict[str, Any]:
        """Issue a single-use, target-bound, time-bounded owner approval token for risky actions."""
        if action in FORBIDDEN_FINANCIAL_ACTIONS:
            with self._lock:
                self._record_audit(action, target, False, "forbidden_financial", "approval issuance denied")
            raise WeChatPolicyViolation(
                f"Action {action!r} is permanently forbidden by WeFlow financial redline",
                status_code=403,
                code="forbidden_financial",
            )
        if not approver.strip():
            raise WeChatPolicyViolation("Approver identity is required", status_code=403, code="invalid_approver")
        token = f"wfa_{secrets.token_urlsafe(18)}"
        expires_at = self._clock() + max(1.0, float(self.policy.approval_ttl_s))
        with self._lock:
            self._tokens[token] = {
                "token": token,
                "action": action,
                "target": target,
                "approver": approver.strip(),
                "expires_at": expires_at,
                "used": False,
            }
            self._record_audit("issue_approval_token", f"{action}:{target}", True, "ok", f"by {approver.strip()}")
        return {"token": token, "action": action, "target": target, "approver": approver.strip(), "ttl_s": self.policy.approval_ttl_s}

    def check_and_consume(
        self,
        action: str,
        *,
        target: str = "",
        approval_token: str | None = None,
        dry_run: bool = False,
        authorize_chat_check: bool = True,
    ) -> dict[str, Any]:
        """Enforce redlines, mode gates, chat whitelist, approval tokens, and rate limits."""
        spec = WECHAT_CAPABILITY_MATRIX.get(action)
        if action in FORBIDDEN_FINANCIAL_ACTIONS or (spec and spec.risk == ActionRisk.FORBIDDEN_FINANCIAL):
            with self._lock:
                self._record_audit(action, target, False, "forbidden_financial", "hard blocked")
            raise WeChatPolicyViolation(
                f"Financial action {action!r} is unconditionally blocked by WeFlow policy",
                status_code=403,
                code="forbidden_financial",
            )

        risk = spec.risk if spec else ActionRisk.HIGH_RISK_APPROVAL
        if risk == ActionRisk.READ_ONLY:
            with self._lock:
                self._record_audit(action, target, True, "ok")
            return {"allowed": True, "risk": risk.value, "dry_run": dry_run}

        with self._lock:
            if self.policy.mode == GatewayMode.PAUSED and not dry_run:
                self._record_audit(action, target, False, "gateway_paused", "PAUSED mode rejects writes")
                raise WeChatError("Gateway is PAUSED: no mutating UI operations permitted", status_code=409, code="gateway_paused")

            if not self.policy.allow_send and action in {
                "send_text",
                "send_image",
                "send_file",
                "send_mention",
                "quote_reply",
                "forward_message",
            }:
                self._record_audit(action, target, False, "sending_disabled", "allow_send is false")
                raise WeChatPolicyViolation("Sending disabled by SafetyPolicy.allow_send=False", status_code=403, code="sending_disabled")

            if authorize_chat_check and action in _CHAT_SCOPED_ACTIONS and not self.policy.allow_all_chats:
                wl = set(self.policy.chat_whitelist)
                if not wl:
                    self._record_audit(action, target, False, "no_chats_authorized", "empty whitelist")
                    raise WeChatPolicyViolation(
                        "No chats authorized: set chat_whitelist or allow_all_chats=True",
                        status_code=403,
                        code="no_chats_authorized",
                    )
                if target not in wl:
                    self._record_audit(action, target, False, "chat_not_authorized", f"{target!r} not in whitelist")
                    raise WeChatPolicyViolation(
                        f"Chat not authorized: {target!r}",
                        status_code=403,
                        code="chat_not_authorized",
                    )

            if risk == ActionRisk.HIGH_RISK_APPROVAL and not dry_run:
                tok = self._tokens.get(approval_token or "")
                now = self._clock()
                if tok is None or tok["used"] or now > tok["expires_at"] or tok["action"] != action or tok["target"] != target:
                    self._record_audit(action, target, False, "approval_required", "missing, invalid, expired, reused, or target-mismatched token")
                    raise WeChatPolicyViolation(
                        f"High-risk action {action!r} targeting {target!r} requires a valid single-use owner approval token",
                        status_code=403,
                        code="approval_required",
                    )
                tok["used"] = True

            if dry_run:
                self._record_audit(action, target, True, "dry_run")
                return {"allowed": True, "risk": risk.value, "dry_run": True}

            now = self._clock()
            self._prune_window(self._global_ts, now, self.policy.global_window_s)
            if len(self._global_ts) >= self.policy.global_limit:
                self._record_audit(action, target, False, "rate_limited", "global rate limit exceeded")
                raise WeChatError("Global WeChat write rate limit exceeded", status_code=429, code="rate_limited")

            chat_key = target or "__global__"
            cq = self._chat_ts[chat_key]
            self._prune_window(cq, now, self.policy.per_chat_window_s)
            if len(cq) >= self.policy.per_chat_limit:
                self._record_audit(action, target, False, "rate_limited", "per-chat rate limit exceeded")
                raise WeChatError(f"Per-chat rate limit exceeded for {target!r}", status_code=429, code="rate_limited")

            self._global_ts.append(now)
            cq.append(now)
            self._record_audit(action, target, True, "ok")

        lo, hi = self.policy.jitter_range_s
        if hi > 0 and hi >= lo:
            delay = lo + (secrets.randbelow(1000) / 1000.0) * (hi - lo)
            if delay > 0:
                self._sleeper(delay)
        return {"allowed": True, "risk": risk.value, "dry_run": False}

    @staticmethod
    def _prune_window(dq: deque[float], now: float, window_s: float) -> None:
        cutoff = now - max(0.1, window_s)
        while dq and dq[0] < cutoff:
            dq.popleft()
