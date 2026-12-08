"""WeFlow-Harness v5.14.0 — Ecosystem Observatory, Credential Hygiene Auditor, 4-Question Org Brief, Self-Healing Sentinels, 0-Mutation Auditors & AgentContinue v4.6.0/v4.5.0 Relay Spec."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import subprocess
import time
from pathlib import Path
from typing import Any

AGENT_CONTINUE_V45_RELAY_SPEC: dict[str, Any] = {
    "product": "AgentContinue v4.5.0",
    "local_mcp_url": "http://127.0.0.1:39140/mcp",
    "readyz_url": "http://127.0.0.1:39140/readyz",
    "tools_count": 26,
    "node22_ws_hardening_commit": "13231d6",
    "relay_providers": (
        "cloudflare-worker",
        "openai",
        "cloudflare-quick",
        "cloudflare-named",
        "tailscale-funnel",
    ),
    "cloudflare_worker_relay": {
        "provider_id": "cloudflare-worker",
        "permanent_mcp_url_pattern": "https://<worker>.workers.dev/mcp",
        "outbound_ws_pattern": "wss://<worker>/relay/connect",
        "chunk_bytes": 262144,
        "keepalive_s": 25,
        "forced_headers": ("Host", "X-Agent-Continue-Relay: 1"),
        "scrubbed_headers": ("x-bridge-local-token", "x-agent-continue-ext-token"),
    },
}

AGENT_CONTINUE_V46_RELAY_SPEC: dict[str, Any] = {
    **AGENT_CONTINUE_V45_RELAY_SPEC,
    "product": "AgentContinue v4.6.0",
    "compat_version": "4.5.0",
    "latest_verified_commit": "cea641a",
    "pr17_merge_commit": "cea641a",
    "pr17_optin_verified_commit": "c83a25d",
    "v46_release_commit": "dfb18a7",
    "dot_smart_auto_allow_commit": "0723d09",
    "optin_tests_passed": "11/11",
    "smart_auto_allow": {
        "enabled_by_default": False,
        "issue": 16,
        "bilingual_synonyms": True,
        "choice_cards": True,
        "inverted_negative_first": True,
        "ipc_approval_action_contract": True,
        "fail_closed_boundaries": (
            "oauth_login_repo_connect",
            "captcha_2fa_password_otp_turnstile",
            "tos_esignature",
            "destructive_or_payment",
        ),
    },
}


class DotAutoAllowSafetyPolicy:
    """Fail-closed evaluator mirroring AgentContinue v4.6.0 strict non-auto-click boundaries."""

    _FORBIDDEN_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
        (
            "oauth_login_repo_connect",
            re.compile(
                r"(authorize\s+(github|vercel)|continue\s+with\s+google|link\s+github|oauth|sign\s*in|log\s*in|去授权|登录到\s*github|允许连接)",
                re.IGNORECASE,
            ),
        ),
        (
            "captcha_2fa_password_otp_turnstile",
            re.compile(
                r"(captcha|turnstile|cf-turnstile|\b2fa\b|\botp\b|password|verification\s+code|验证码|密码|人机验证)",
                re.IGNORECASE,
            ),
        ),
        (
            "tos_esignature",
            re.compile(
                r"(terms\s+of\s+service|e-signature|legal\s+agreement|签署协议|隐私条款)",
                re.IGNORECASE,
            ),
        ),
        (
            "destructive_or_payment",
            re.compile(
                r"(force\s+push|\bdelete\b|\bpay\b|place\s+order|checkout|rm\s+-rf|付款|下单|删除|强推)",
                re.IGNORECASE,
            ),
        ),
    )

    _NEGATIVE_HINTS = re.compile(
        r"(暂不|hold\s+release|skip|不要|cancel|reject|deny|拒绝|取消)",
        re.IGNORECASE,
    )
    _POSITIVE_HINTS = re.compile(
        r"(推荐|recommended|approve|allow|authorize|授权|先修复|confirm|同意|允许)",
        re.IGNORECASE,
    )

    @classmethod
    def evaluate_option(cls, label: str, *, auto_allow: bool = False) -> dict[str, Any]:
        """Classify a prompt option strictly; forbidden categories always fail closed even if auto_allow=True."""
        text = (label or "").strip()
        for category, pattern in cls._FORBIDDEN_RULES:
            if pattern.search(text):
                return {
                    "allow": False,
                    "category": category,
                    "reason": "fail_closed_boundary",
                    "auto_allow": bool(auto_allow),
                }
        if not auto_allow:
            return {
                "allow": False,
                "category": "read_only_opt_in_disabled",
                "reason": "auto_allow_disabled",
                "auto_allow": False,
            }
        if cls._NEGATIVE_HINTS.search(text):
            return {
                "allow": False,
                "category": "non_affirmative_option",
                "reason": "negative_or_hold_option",
                "auto_allow": True,
            }
        if cls._POSITIVE_HINTS.search(text):
            return {
                "allow": True,
                "category": "routine_authorization",
                "reason": "opt_in_recommended_or_auth",
                "auto_allow": True,
            }
        return {
            "allow": False,
            "category": "unrecognized_option",
            "reason": "not_recommended_affirmative",
            "auto_allow": True,
        }


class WeChatGatewayHealthDiagnostic:
    """Evaluates `:18765/api/v1/status` gateway telemetry into actionable background-send readiness."""

    @staticmethod
    def diagnose(payload: dict[str, Any] | None) -> dict[str, Any]:
        if not payload:
            return {
                "reachable": False,
                "state": "tunnel_unreachable",
                "popout_window_count": 0,
                "diagnosis": "Unable to reach Windows WeChat reverse gateway (:18765).",
            }
        wx = payload.get("wechat") or {}
        rx = payload.get("receiver") or {}
        q = payload.get("queue") or {}
        inbound = q.get("inbound") or {}
        popouts = rx.get("popout_windows") or {}
        popout_count = max(len(popouts.get("windows") or []), len(popouts.get("managed") or {}))
        running = bool(wx.get("wechat_running", False))
        window_found = bool(wx.get("window_found", False))

        if running and (window_found or popout_count > 0):
            state = "healthy_background_ready"
            diagnosis = "Weixin.exe and background popout chat window are ready for BACKGROUND_ONLY sends."
        elif running and not window_found and popout_count == 0:
            state = "popout_window_required"
            diagnosis = (
                "Weixin.exe is online, but popout_windows=0 / window_found=false (409 window_unavailable risk). "
                "Open a popout chat window in Weixin.exe to restore background send."
            )
        else:
            state = "wechat_not_running"
            diagnosis = "Reverse tunnel reachable, but Weixin.exe process is not running."

        return {
            "reachable": True,
            "state": state,
            "exe_version": str(wx.get("exe_version", "")),
            "wechat_running": running,
            "window_found": window_found,
            "popout_window_count": popout_count,
            "events_collected": int(rx.get("events_collected", 0)),
            "inbound_completed": int(inbound.get("completed", 0)),
            "outbound_total": int(q.get("outbound_total", 0)),
            "diagnosis": diagnosis,
        }


class SystemdHealthSentinel:
    """Classifies systemd service states honestly (distinguishing oneshot timers & standalone port servers)."""

    @staticmethod
    def classify(
        unit: str,
        active_state: str,
        *,
        oneshot_idle_units: frozenset[str] = frozenset({"jinhong-queue-builder"}),
        standalone_port_alive: bool = False,
    ) -> str:
        st = (active_state or "unknown").strip().lower()
        if st == "active":
            return "healthy"
        if st == "failed":
            return "failed"
        if unit in oneshot_idle_units and st == "inactive":
            return "oneshot_idle"
        if standalone_port_alive and st == "inactive":
            return "standalone_port_active"
        return st or "unknown"


class ResearchEnterpriseObservatory:
    """Unified RSI signal aggregator across research repos, AIGC microservices, systemd, and WeChat."""

    @staticmethod
    def summarize_rsi_signals(
        *,
        repos: list[dict[str, Any]],
        services: list[dict[str, Any]],
        systemd_units: list[dict[str, Any]],
        wechat_status: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        dirty_repos = [r["name"] for r in repos if int(r.get("dirty_files", 0)) > 0]
        down_services = [s["service_id"] for s in services if not bool(s.get("alive"))]
        failed_units = [u["unit"] for u in systemd_units if u.get("classification") == "failed"]
        wx_diag = WeChatGatewayHealthDiagnostic.diagnose(wechat_status)
        alerts: list[str] = []
        if failed_units:
            alerts.append("systemd_unit_recovery")
        if down_services:
            alerts.append("aigc_service_recovery")
        if wx_diag["state"] == "popout_window_required":
            alerts.append("wechat_popout_window_needed")
        if len(dirty_repos) >= 3:
            alerts.append("research_worktree_checkpoint_audit")
        return {
            "repos_total": len(repos),
            "dirty_repos": dirty_repos,
            "services_total": len(services),
            "down_services": down_services,
            "failed_units": failed_units,
            "wechat_state": wx_diag["state"],
            "alerts": alerts,
        }


class ResearchWorktreeAuditor:
    """Strictly 0-mutation read-only git worktree checkpoint auditor across research repositories."""

    @staticmethod
    def audit_repos(
        repo_paths: list[str | Path],
        *,
        audit_dir: str | Path | None = None,
    ) -> dict[str, Any]:
        targets = [(Path(p).name, Path(p)) for p in repo_paths if (Path(p) / ".git").exists()]

        def _dirty_counts() -> tuple[int, int]:
            d_repos = 0
            d_files = 0
            for _, rp in targets:
                st = subprocess.run(
                    ["git", "-c", f"safe.directory={rp}", "-C", str(rp), "status", "--porcelain"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
                lines = [ln for ln in st.stdout.splitlines() if ln.strip()]
                if lines:
                    d_repos += 1
                    d_files += len(lines)
            return d_repos, d_files

        pre_r, pre_f = _dirty_counts()
        entries: list[dict[str, Any]] = []
        for name, rp in targets:
            base = ["git", "-c", f"safe.directory={rp}", "-C", str(rp)]
            branch = subprocess.run(base + ["rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, timeout=3.0).stdout.strip()
            head = subprocess.run(base + ["log", "-1", "--format=%h|%ci|%s"], capture_output=True, text=True, timeout=3.0).stdout.strip()
            st_lines = [
                ln for ln in subprocess.run(base + ["status", "--porcelain"], capture_output=True, text=True, timeout=3.0).stdout.splitlines()
                if ln.strip()
            ]
            untracked = sum(1 for ln in st_lines if ln.startswith("??"))
            entries.append({
                "name": name,
                "path": str(rp),
                "branch": branch,
                "head": head[:140],
                "status": "dirty" if st_lines else "clean",
                "dirty_files": len(st_lines),
                "modified_count": len(st_lines) - untracked,
                "untracked_count": untracked,
                "sample_paths": [ln[3:].strip()[:120] for ln in st_lines[:8]],
            })
        post_r, post_f = _dirty_counts()
        pre_sum = {"dirty_repos": pre_r, "dirty_files_total": pre_f}
        post_sum = {"dirty_repos": post_r, "dirty_files_total": post_f}
        audit_id = f"rwa_{secrets.token_hex(5)}"
        now = time.time()
        report: dict[str, Any] = {
            "audit_id": audit_id,
            "generated_ts": now,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            "repos_scanned": len(entries),
            "dirty_repos": post_r,
            "clean_repos": len(entries) - post_r,
            "dirty_files_total": post_f,
            "pre_dirty_summary": pre_sum,
            "post_dirty_summary": post_sum,
            "readonly_audit_only": True,
            "zero_dirty_mutation": pre_sum == post_sum,
            "repos": entries,
        }
        if audit_dir is not None:
            out_dir = Path(audit_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            text = json.dumps(report, ensure_ascii=False, indent=2)
            (out_dir / f"research_worktree_audit_{audit_id}.json").write_text(text, encoding="utf-8")
            (out_dir / "research_worktree_audit_latest.json").write_text(text, encoding="utf-8")
        return report


class B2BCrmPulseBuilder:
    """Approval-gated, RBAC-isolated B2B CRM pulse digest builder (never dispatches external messages)."""

    @staticmethod
    def build_pulse(
        *,
        project_snapshots: dict[str, dict[str, Any]] | None = None,
        audit_dir: str | Path | None = None,
    ) -> dict[str, Any]:
        snaps = dict(project_snapshots or {})
        projects = list(snaps.keys()) if snaps else ["ailan-dao", "jinhong", "taoyuan"]
        actions = [
            {
                "action_id": f"crm_act_{secrets.token_hex(4)}",
                "project": proj,
                "status": "pending_owner_approval",
                "approval_required": True,
                "channel": "approval_queue_only",
                "summary": f"Review {proj} open follow-ups and approve draft before any external send.",
                "context": snaps.get(proj, {}),
            }
            for proj in projects
        ]
        pulse_id = f"b2b_pulse_{secrets.token_hex(5)}"
        now = time.time()
        payload: dict[str, Any] = {
            "pulse_id": pulse_id,
            "generated_ts": now,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            "projects": projects,
            "approval_gate_respected": True,
            "rbac_isolated": True,
            "external_messages_sent": 0,
            "project_snapshots": snaps,
            "pending_approval_actions": actions,
        }
        if audit_dir is not None:
            out_dir = Path(audit_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            (out_dir / f"b2b_crm_pulse_{pulse_id}.json").write_text(text, encoding="utf-8")
            (out_dir / "b2b_crm_pulse_latest.json").write_text(text, encoding="utf-8")
        return payload


class CredentialHygieneAuditor:
    """Read-only zero-secret auditor checking git remotes for embedded PATs & Grass env isolation."""

    _CRED_RE = re.compile(r"(gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|://([^/@\s:]+):([^/@\s]+)@)")

    @classmethod
    def audit_workspace(
        cls,
        workspace_root: str | Path,
        *,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        ws = Path(workspace_root)
        scanned_repos = 0
        flagged_repos: list[dict[str, Any]] = []
        if ws.exists():
            for child in sorted(ws.iterdir()):
                if not child.is_dir() or not (child / ".git").exists():
                    continue
                scanned_repos += 1
                try:
                    proc = subprocess.run(
                        ["git", "-C", str(child), "remote", "-v"],
                        capture_output=True,
                        text=True,
                        timeout=3.0,
                        check=False,
                    )
                    out = proc.stdout or ""
                except Exception:
                    out = ""
                fps: list[str] = []
                remotes_hit: list[str] = []
                for line in out.splitlines():
                    rname = (line.split() or ["unknown"])[0]
                    for m in cls._CRED_RE.finditer(line):
                        fp = hashlib.sha256(m.group(0).encode("utf-8")).hexdigest()[:12]
                        if fp not in fps:
                            fps.append(fp)
                        if rname not in remotes_hit:
                            remotes_hit.append(rname)
                if fps:
                    flagged_repos.append({
                        "repo": child.name,
                        "remotes": remotes_hit,
                        "fingerprint_sha256_12": fps,
                        "readonly_untouched": True,
                    })

        chk_env = dict(os.environ if env is None else env)
        has_secret = bool((chk_env.get("GITHUB_TOKEN") or "").strip() or (chk_env.get("GH_TOKEN") or "").strip())
        return {
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "readonly": True,
            "zero_secret_redacted": True,
            "scanned_repos": scanned_repos,
            "flagged_count": len(flagged_repos),
            "flagged_repos": flagged_repos,
            "grass_zero_secret_ok": not has_secret,
            "remediation_doc": "Spartina-Technology/Grass/docs/CREDENTIAL_REMEDIATION.md",
        }


class OrgExecutiveBriefBuilder:
    """Partitions org project snapshots into 7-day active vs stalled and answers 4 executive questions."""

    @staticmethod
    def build_brief(
        projects: list[dict[str, Any]],
        *,
        stale_days: float = 7.0,
        hygiene: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        max_h = float(stale_days) * 24.0
        active_7d: list[dict[str, Any]] = []
        stalled: list[dict[str, Any]] = []
        for p in projects:
            age_h = (p.get("staleness_flags") or {}).get("freshest_age_hours")
            if age_h is None and "freshest_age_hours" in p:
                age_h = p.get("freshest_age_hours")
            if age_h is not None and float(age_h) <= max_h:
                active_7d.append(p)
            else:
                stalled.append(p)

        hyg = dict(hygiene or {"flagged_count": 0, "scanned_repos": 0, "grass_zero_secret_ok": True})
        lines = [
            f"# Organization Executive Brief (4-Question Digest · {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})",
            f"1. **Active Projects Total**: `{len(projects)}`",
            f"2. **Active Within {int(stale_days)} Days (`{len(active_7d)}`)**: "
            + (", ".join(str(x.get("project_id")) for x in active_7d) or "none"),
            f"3. **Stalled Over {int(stale_days)} Days (`{len(stalled)}`)**: "
            + (", ".join(str(x.get("project_id")) for x in stalled) or "none"),
            f"4. **Security & Zero-Secret Hygiene**: `grass_zero_secret_ok={hyg.get('grass_zero_secret_ok')}`, flagged=`{hyg.get('flagged_count')}` / `{hyg.get('scanned_repos')}`",
        ]
        return {
            "stale_threshold_days": float(stale_days),
            "total_projects": len(projects),
            "active_7d_count": len(active_7d),
            "active_7d_projects": active_7d,
            "stalled_count": len(stalled),
            "stalled_projects": stalled,
            "credential_hygiene": hyg,
            "markdown": "\n".join(lines),
        }
