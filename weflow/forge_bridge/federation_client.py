"""WeFlow-Harness v5.13.0 — External Agent Federation, Thin-Edge Control & Autonomous RSI Bridge.

Bridges standalone OSS WeFlow-Harness with:
- Spartina Forge Phase J-T Super-Agent, Thin-Edge 3-Server Offload Fabric, Owner Intent Memory, 10-Field Org Intel & Universal GitHub Repo Proxy
- Colleague's AgentContinue v4.6.0 (cea641a) Smart Auto-Allow + Self-Hosted Cloudflare Workers Relay (`127.0.0.1:39140/mcp`, `/readyz`, 26 tools)
- ChatGPT / Dot, Google Gemini, Anthropic Claude, and DeepSeek / Kimi / GLM / MiniMax
"""
from __future__ import annotations

import gc
import hmac
import json
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..edge_heartbeat import (
    apply_windows_low_power_mode,
    collect_windows_edge_telemetry,
    trim_process_working_set,
)


@dataclass(frozen=True)
class BridgeCompatibilityProfile:
    """Protocol compatibility descriptor for AgentContinue / Dot / Gemini / Codex / Claude."""

    product: str
    protocol: str
    endpoint_hint: str
    capabilities: tuple[str, ...]
    auth_mode: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


AGENT_CONTINUE_PROFILES: tuple[BridgeCompatibilityProfile, ...] = (
    BridgeCompatibilityProfile(
        product="AgentContinue v4.5.0 (compat v4.4.0) Multi-Assistant Connector Hub & Cloudflare Workers Relay (Windows Companion)",
        protocol="MCP 2025-11-25 Streamable HTTP /readyz + OAuth 2.1 PKCE / Bearer + Permanent Cloudflare Workers WebSocket Relay",
        endpoint_hint="http://127.0.0.1:39140/mcp | https://<worker>.workers.dev/mcp",
        capabilities=("windows_powershell", "research_ssh", "desktop_ui_tree", "desktop_screenshot", "computer_use", "cloudflare_worker_relay"),
        auth_mode="OAuth 2.1 PKCE (Dot/Gemini/Claude), Permanent Cloudflare Worker Relay (Bearer RELAY_SECRET), or Bearer acb_...",
    ),
    BridgeCompatibilityProfile(
        product="ChatGPT / Dot & Google Gemini / Anthropic Claude Cloud Connectors",
        protocol="OpenAI Tunnel + Gemini/Claude Web MCP + Cloudflare Workers Relay / Tailscale HTTPS",
        endpoint_hint="SSH to the configured Forge host",
        capabilities=("social_browser", "computer_use", "research_rsi"),
        auth_mode="OAuth 2.1 PKCE / OpenAI Tunnel + Forge API Token",
    ),
    BridgeCompatibilityProfile(
        product="DeepSeek / Kimi / GLM / MiniMax / Codex / OpenCode MCP",
        protocol="Streamable-HTTP MCP :8030 (82 Forge tools) + stdio `weflow mcp` (30 tools)",
        endpoint_hint="http://127.0.0.1:8030/mcp",
        capabilities=("coding_pr", "research_rsi", "aigc_media_drop", "super_agent_orchestration", "ecosystem_observatory"),
        auth_mode="Bearer FORGE_MCP_TOKEN / stdio",
    ),
)


def probe_agent_continue_readyz(
    url: str = "http://127.0.0.1:39140/readyz",
    timeout_s: float = 2.0,
) -> dict[str, Any]:
    """Read-only probe for local AgentContinue v4.4.0 `/readyz` companion status."""
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return {"reachable": resp.status == 200, "url": url, "status": resp.status, "payload": payload}
    except Exception as exc:
        return {"reachable": False, "url": url, "error": type(exc).__name__}


class LocalFederationHub:
    """Self-contained SQLite capability-matched work claim & lease hub."""

    def __init__(self, db_path: str | Path = ".weflow/federation.db", *, clock=None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS fed_agents (
                    agent_id TEXT PRIMARY KEY,
                    agent_type TEXT NOT NULL,
                    capabilities_json TEXT NOT NULL,
                    last_seen_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS fed_work (
                    work_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    required_capabilities_json TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 50,
                    status TEXT NOT NULL DEFAULT 'queued',
                    claimed_by TEXT NOT NULL DEFAULT '',
                    lease_token TEXT NOT NULL DEFAULT '',
                    lease_ttl_s INTEGER NOT NULL DEFAULT 600,
                    lease_expires_at REAL NOT NULL DEFAULT 0.0,
                    summary TEXT NOT NULL DEFAULT '',
                    proof_urls_json TEXT NOT NULL DEFAULT '[]',
                    created_at REAL NOT NULL
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def register_agent(self, agent_id: str, agent_type: str = "external", capabilities: list[str] | None = None) -> dict[str, Any]:
        caps = sorted({str(c).strip() for c in (capabilities or []) if str(c).strip()})
        now = float(self._clock())
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO fed_agents VALUES (?,?,?,?)",
                (agent_id, agent_type, json.dumps(caps, ensure_ascii=False), now),
            )
            self._conn.commit()
        return {"agent_id": agent_id, "agent_type": agent_type, "capabilities": caps}

    def enqueue_work(
        self,
        title: str,
        *,
        kind: str = "general",
        required_capabilities: list[str] | None = None,
        priority: int = 50,
        lease_ttl_s: int = 600,
    ) -> dict[str, Any]:
        wid = f"fedw_{secrets.token_hex(6)}"
        caps = sorted({str(c).strip() for c in (required_capabilities or []) if str(c).strip()})
        now = float(self._clock())
        with self._lock:
            self._conn.execute(
                "INSERT INTO fed_work (work_id, title, kind, required_capabilities_json, priority, status, lease_ttl_s, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (wid, title, kind, json.dumps(caps, ensure_ascii=False), int(priority), "queued", max(30, int(lease_ttl_s)), now),
            )
            self._conn.commit()
        return {"work_id": wid, "title": title, "kind": kind, "required_capabilities": caps, "status": "queued"}

    def reclaim_expired(self) -> int:
        now = float(self._clock())
        with self._lock:
            cur = self._conn.execute(
                "UPDATE fed_work SET status='queued', claimed_by='', lease_token='', lease_expires_at=0.0 WHERE status='claimed' AND lease_expires_at > 0 AND lease_expires_at <= ?",
                (now,),
            )
            self._conn.commit()
            return int(cur.rowcount)

    def claim_work(self, agent_id: str, capabilities: list[str] | None = None) -> dict[str, Any] | None:
        self.reclaim_expired()
        now = float(self._clock())
        with self._lock:
            if capabilities is not None:
                caps = {str(c).strip() for c in capabilities}
            else:
                arow = self._conn.execute("SELECT capabilities_json FROM fed_agents WHERE agent_id=?", (agent_id,)).fetchone()
                caps = set(json.loads(arow["capabilities_json"] or "[]")) if arow else set()
            rows = self._conn.execute(
                "SELECT * FROM fed_work WHERE status='queued' ORDER BY priority DESC, rowid ASC"
            ).fetchall()
            for r in rows:
                req = set(json.loads(r["required_capabilities_json"] or "[]"))
                if req.issubset(caps):
                    tok = f"lease_{secrets.token_urlsafe(16)}"
                    exp = now + float(r["lease_ttl_s"])
                    self._conn.execute(
                        "UPDATE fed_work SET status='claimed', claimed_by=?, lease_token=?, lease_expires_at=? WHERE work_id=?",
                        (agent_id, tok, exp, r["work_id"]),
                    )
                    self._conn.commit()
                    return {
                        "work_id": r["work_id"],
                        "title": r["title"],
                        "kind": r["kind"],
                        "claimed_by": agent_id,
                        "lease_token": tok,
                        "lease_expires_at": exp,
                    }
        return None

    def complete_work(
        self,
        work_id: str,
        agent_id: str,
        lease_token: str,
        *,
        summary: str = "",
        proof_urls: list[str] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM fed_work WHERE work_id=?", (work_id,)).fetchone()
            if not row:
                raise KeyError("work not found")
            if row["claimed_by"] != agent_id or not hmac.compare_digest(row["lease_token"], lease_token):
                raise PermissionError("invalid lease")
            self._conn.execute(
                "UPDATE fed_work SET status='completed', lease_token='', lease_expires_at=0.0, summary=?, proof_urls_json=? WHERE work_id=?",
                (summary, json.dumps(proof_urls or [], ensure_ascii=False), work_id),
            )
            self._conn.commit()
        return {"ok": True, "work_id": work_id, "status": "completed", "summary": summary, "proof_urls": proof_urls or []}


class LocalRSIEngine:
    """Bounded 24/7 idle-exploration & proposal-brake engine."""

    def __init__(self, db_path: str | Path = ".weflow/rsi.db", *, max_open: int = 6) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_open = max(1, int(max_open))
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rsi_proposals (
                proposal_id TEXT PRIMARY KEY,
                dedupe_key TEXT NOT NULL,
                title TEXT NOT NULL,
                kind TEXT NOT NULL,
                target_executor TEXT NOT NULL,
                priority INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'proposed'
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def run_cycle(self, trigger: str = "idle_probe", max_new: int = 2) -> dict[str, Any]:
        candidates = [
            ("rsi_dot_cend_drop", "生成 C 端 6-SKU 推广包并派发 Dot 浏览器社媒发布", "social_computer_use", "dot_computer_use", 85),
            ("rsi_agentops_golden", "从 AgentOps 异常轨迹提取 Golden Regression Cases", "research_rsi", "forge_worker", 80),
            ("rsi_node_offload", "评估多节点算力池与 499 超时稳定性审计", "coding_pr", "gemini_mcp", 75),
        ]
        with self._lock:
            open_cnt = int(
                self._conn.execute("SELECT COUNT(*) FROM rsi_proposals WHERE status IN ('proposed', 'approved')").fetchone()[0]
            )
            if open_cnt >= self.max_open:
                return {"ok": True, "trigger": trigger, "brake_engaged": True, "open_proposals": open_cnt, "proposals_created": 0, "created": []}
            seen = {r[0] for r in self._conn.execute("SELECT dedupe_key FROM rsi_proposals WHERE status IN ('proposed','approved','dispatched')").fetchall()}
            budget = min(max(1, int(max_new)), self.max_open - open_cnt)
            created: list[dict[str, Any]] = []
            for key, title, kind, executor, prio in candidates:
                if len(created) >= budget:
                    break
                if key in seen:
                    continue
                pid = f"rsip_{secrets.token_hex(5)}"
                self._conn.execute(
                    "INSERT INTO rsi_proposals VALUES (?,?,?,?,?,?,?)",
                    (pid, key, title, kind, executor, prio, "proposed"),
                )
                seen.add(key)
                created.append({"proposal_id": pid, "title": title, "kind": kind, "target_executor": executor, "priority": prio})
            self._conn.commit()
            return {
                "ok": True,
                "trigger": trigger,
                "brake_engaged": False,
                "open_proposals": open_cnt + len(created),
                "proposals_created": len(created),
                "created": created,
            }


class AgentFederationClient:
    """Thin HTTP client connecting WeFlow agents to live Spartina Forge `/api/v1/federation/*` & `/api/v1/rsi/*`."""

    def __init__(self, base_url: str = "http://127.0.0.1:8767", token: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token.strip()

    def compatibility_matrix(self) -> list[dict[str, Any]]:
        return [p.to_dict() for p in AGENT_CONTINUE_PROFILES]

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["X-Forge-Token"] = self.token
            headers["Authorization"] = f"Bearer {self.token}"
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=12) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def register_agent(self, agent_id: str, agent_type: str, capabilities: list[str]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/federation/agents/register",
            {"agent_id": agent_id, "agent_type": agent_type, "capabilities": capabilities},
        )

    def claim_work(self, agent_id: str, capabilities: list[str] | None = None) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/federation/work/claim",
            {"agent_id": agent_id, "capabilities": capabilities},
        )

    def run_rsi_cycle(self, trigger: str = "weflow_client", max_new_proposals: int = 3) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/rsi/cycle",
            {"trigger": trigger, "max_new_proposals": max_new_proposals},
        )


class AgentContinueFederationBridge:
    """Bridges local Windows AgentContinue /readyz companion status into Spartina Forge Federation Hub."""

    def __init__(
        self,
        *,
        readyz_url: str = "http://127.0.0.1:39140/readyz",
        forge_register_url: str = "",
        agent_id: str = "agentcontinue-win-v45",
        bearer_token: str = "",
        timeout_s: float = 8.0,
    ) -> None:
        self.readyz_url = readyz_url.strip()
        self.forge_register_url = forge_register_url.strip()
        self.agent_id = agent_id.strip() or "agentcontinue-win-v45"
        self.bearer_token = bearer_token.strip()
        self.timeout_s = float(timeout_s)

    def _require_registration_url(self) -> None:
        if not self.forge_register_url.rstrip("/"):
            raise ValueError("Set forge_register_url before contacting Forge")

    def probe_and_register(
        self,
        *,
        dry_run: bool = False,
        edge_mode: str = "",
        heartbeat_ttl_s: int | None = None,
        host_telemetry: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Probe AgentContinue public /readyz metadata and register/heartbeat against Forge Federation."""
        if not dry_run:
            self._require_registration_url()
        readyz = probe_agent_continue_readyz(url=self.readyz_url, timeout_s=min(4.0, self.timeout_s))
        if not readyz.get("reachable"):
            return {"ok": False, "registered": False, "stage": "readyz_unreachable", "readyz": readyz}
        pl = readyz.get("payload") or {}
        if not (pl.get("ok") and pl.get("ready")):
            return {"ok": False, "registered": False, "stage": "readyz_not_ready", "readyz": readyz}

        meta: dict[str, Any] = {
            "tools": int(pl.get("tools", 26)),
            "tunnelMode": str(pl.get("tunnelMode") or "openai"),
            "paused": bool(pl.get("paused", False)),
            "relay_url": str(pl.get("mcpUrl") or ""),
        }
        if edge_mode.strip():
            meta["edge_mode"] = edge_mode.strip()
        if heartbeat_ttl_s is not None:
            meta["heartbeat_ttl_s"] = int(heartbeat_ttl_s)
        if isinstance(host_telemetry, dict):
            meta["host_telemetry"] = dict(host_telemetry)

        body = {
            "agent_id": self.agent_id,
            "agent_type": "agentcontinue",
            "display_name": "AgentContinue v4.5.0 Windows Companion (Cloudflare Workers Relay)",
            "capabilities": [
                "windows_powershell",
                "research_ssh",
                "desktop_ui_tree",
                "desktop_screenshot",
                "computer_use",
                "cloudflare_worker_relay",
                "social_browser",
            ],
            "transport": "cloudflare_worker_relay",
            "host_origin": str(pl.get("mcpUrl") or ""),
            "metadata": meta,
        }
        if dry_run:
            return {"ok": True, "registered": False, "dry_run": True, "readyz": pl, "payload": body}

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
            headers["X-Forge-Token"] = self.bearer_token
        req = urllib.request.Request(
            self.forge_register_url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            reg = json.loads(resp.read().decode("utf-8"))
        return {"ok": True, "registered": True, "readyz": pl, "forge_response": reg}

    def _heartbeat_url(self) -> str:
        base = self.forge_register_url.rstrip("/")
        if not base:
            return ""
        if base.endswith("/agents/register"):
            return f"{base[:-len('/agents/register')]}/agents/{self.agent_id}/heartbeat"
        return f"{base}/{self.agent_id}/heartbeat"

    def send_heartbeat(
        self,
        *,
        status: str = "online",
        current_work_id: str | None = None,
        dry_run: bool = False,
        host_telemetry: dict[str, Any] | None = None,
        edge_mode: str = "",
        heartbeat_ttl_s: int | None = None,
    ) -> dict[str, Any]:
        """Send keepalive heartbeat to Forge Federation Hub, re-registering transparently on 404."""
        if not dry_run:
            self._require_registration_url()
        readyz = probe_agent_continue_readyz(url=self.readyz_url, timeout_s=min(4.0, self.timeout_s))
        if not readyz.get("reachable"):
            return {"ok": False, "heartbeat": False, "stage": "readyz_unreachable", "readyz": readyz}
        pl = readyz.get("payload") or {}
        if not (pl.get("ok") and pl.get("ready")):
            return {"ok": False, "heartbeat": False, "stage": "readyz_not_ready", "readyz": readyz}

        effective_status = "paused" if pl.get("paused") else (status or "online")
        hb_body: dict[str, Any] = {"status": effective_status}
        if current_work_id is not None:
            hb_body["current_work_id"] = current_work_id
        if isinstance(host_telemetry, dict):
            hb_body["host_telemetry"] = dict(host_telemetry)
        if edge_mode.strip():
            hb_body["edge_mode"] = edge_mode.strip()
        if heartbeat_ttl_s is not None:
            hb_body["heartbeat_ttl_s"] = int(heartbeat_ttl_s)
        hb_url = self._heartbeat_url()
        if dry_run:
            return {"ok": True, "heartbeat": False, "dry_run": True, "url": hb_url, "payload": hb_body, "readyz": pl}

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
            headers["X-Forge-Token"] = self.bearer_token
        req = urllib.request.Request(
            hb_url,
            data=json.dumps(hb_body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                hb_res = json.loads(resp.read().decode("utf-8"))
            return {"ok": True, "heartbeat": True, "url": hb_url, "readyz": pl, "forge_response": hb_res}
        except urllib.error.HTTPError as exc:
            if int(exc.code) == 404:
                return self.probe_and_register(
                    dry_run=False,
                    edge_mode=edge_mode,
                    heartbeat_ttl_s=heartbeat_ttl_s,
                    host_telemetry=host_telemetry,
                )
            raise

    def run_heartbeat_loop(
        self,
        *,
        interval_s: float = 90.0,
        max_ticks: int | None = None,
        stop_event: threading.Event | None = None,
        on_tick: Callable[[dict[str, Any]], None] | None = None,
        log_file: str | Path | None = None,
        sleep_fn: Callable[[float], Any] | None = None,
        max_history: int | None = None,
        max_log_bytes: int = 65536,
        compact_log: bool = False,
        adaptive_interval: bool = False,
        edge_mode: str = "",
        heartbeat_ttl_s: int | None = None,
        include_host_telemetry: bool = False,
        trim_working_set: bool = False,
        lower_priority: bool = False,
    ) -> list[dict[str, Any]]:
        """Continuously register/heartbeat without memory/log bloat or crashes on VPN blips."""
        self._require_registration_url()
        if lower_priority:
            apply_windows_low_power_mode()
        if trim_working_set:
            gc.collect()
            trim_process_working_set()

        base_interval = max(1.0, float(interval_s))
        next_interval = base_interval
        hist_cap = max(1, int(max_history)) if max_history is not None else (32 if max_ticks is None else None)
        records: list[dict[str, Any]] = []
        registered_once = False
        log_path = Path(log_file) if log_file else None
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)

        tick = 0
        while max_ticks is None or tick < int(max_ticks):
            if stop_event is not None and stop_event.is_set():
                break
            tick += 1
            now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            telem = collect_windows_edge_telemetry() if include_host_telemetry else None
            try:
                if not registered_once:
                    res = self.probe_and_register(
                        dry_run=False,
                        edge_mode=edge_mode,
                        heartbeat_ttl_s=heartbeat_ttl_s,
                        host_telemetry=telem,
                    )
                    if res.get("registered"):
                        registered_once = True
                else:
                    res = self.send_heartbeat(
                        host_telemetry=telem,
                        edge_mode=edge_mode,
                        heartbeat_ttl_s=heartbeat_ttl_s,
                    )
                srv_next = (res.get("forge_response") or {}).get("recommended_interval_s") if isinstance(res.get("forge_response"), dict) else None
                if adaptive_interval and isinstance(srv_next, (int, float)) and not isinstance(srv_next, bool):
                    next_interval = max(15.0, min(600.0, float(srv_next)))
                else:
                    next_interval = base_interval
                entry = {"tick": tick, "ts": now_iso, **res}
            except Exception as exc:
                next_interval = base_interval
                entry = {"tick": tick, "ts": now_iso, "ok": False, "error": f"{type(exc).__name__}: {exc}"}

            records.append(entry)
            if hist_cap is not None and len(records) > hist_cap:
                del records[: len(records) - hist_cap]

            if log_path is not None:
                if max_log_bytes > 0 and log_path.exists() and log_path.stat().st_size >= max_log_bytes:
                    backup = log_path.with_name(f"{log_path.name}.1")
                    if backup.exists():
                        backup.unlink()
                    log_path.replace(backup)
                if compact_log:
                    f_resp = entry.get("forge_response") if isinstance(entry.get("forge_response"), dict) else {}
                    t_dict = telem if isinstance(telem, dict) else {}
                    log_row: dict[str, Any] = {
                        "tick": tick,
                        "ts": now_iso,
                        "ok": bool(entry.get("ok")),
                        "status": f_resp.get("status", entry.get("stage", "err" if not entry.get("ok") else "online")),
                        "age_s": f_resp.get("age_s", 0.0),
                        "next_s": int(round(next_interval)),
                    }
                    if t_dict:
                        log_row["ram_pct"] = t_dict.get("ram_used_pct")
                        log_row["ws_mb"] = t_dict.get("process_ws_mb")
                        log_row["priv_mb"] = t_dict.get("process_private_mb")
                    if not entry.get("ok") and entry.get("error"):
                        log_row["error"] = entry["error"]
                else:
                    log_row = entry
                with log_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(log_row, ensure_ascii=False) + "\n")

            if on_tick is not None:
                try:
                    on_tick(entry)
                except Exception:
                    pass

            if trim_working_set:
                gc.collect()
                trim_process_working_set()

            if max_ticks is not None and tick >= int(max_ticks):
                break
            if stop_event is not None:
                if stop_event.wait(next_interval):
                    break
            elif sleep_fn is not None:
                sleep_fn(next_interval)
            else:
                time.sleep(next_interval)
        return records


class ForgeZeroSecretGitHubProxy:
    """Read-only GitHub org activity client querying Forge without storing PATs on downstream agents."""

    def __init__(self, forge_base_url: str = "http://127.0.0.1:8767", token: str = "", *, timeout_s: float = 10.0) -> None:
        self.forge_base_url = forge_base_url.rstrip("/")
        self.token = token.strip()
        self.timeout_s = float(timeout_s)

    def fetch_org_activity(self, *, refresh: bool = False) -> dict[str, Any]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["X-Forge-Token"] = self.token
            headers["Authorization"] = f"Bearer {self.token}"
        suffix = "?refresh=true" if refresh else ""
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/ecosystem/github-activity{suffix}",
            headers=headers,
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def query_repo(
        self,
        repo: str,
        resource: str = "summary",
        *,
        state: str = "all",
        since: str = "",
        until: str = "",
        per_page: int = 30,
        refresh: bool = False,
    ) -> dict[str, Any]:
        """Query an allowlisted public or private GitHub repository via Forge zero-secret proxy."""
        params: dict[str, Any] = {
            "repo": repo,
            "resource": resource,
            "state": state,
            "per_page": max(1, min(100, int(per_page))),
        }
        if since:
            params["since"] = since
        if until:
            params["until"] = until
        if refresh:
            params["refresh"] = "true"
        headers = {"Accept": "application/json"}
        if self.token:
            headers["X-Forge-Token"] = self.token
            headers["Authorization"] = f"Bearer {self.token}"
        qs = urllib.parse.urlencode(params)
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/ecosystem/github-repo?{qs}",
            headers=headers,
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))


class ReplyDedupeGuard:
    """Bounded per-event_id LLM reply cache and 409 window_unavailable non-retryable classifier."""

    def __init__(self, max_entries: int = 128) -> None:
        self.max_entries = max(1, int(max_entries))
        self._cache: dict[str, dict[str, Any]] = {}

    @staticmethod
    def is_window_unavailable_409(error_text: str) -> bool:
        low = (error_text or "").lower()
        return "409" in low and ("window_unavailable" in low or "popout_window_required" in low)

    def get(self, event_id: str) -> dict[str, Any] | None:
        return self._cache.get(event_id)

    def put(self, event_id: str, result: dict[str, Any]) -> None:
        if len(self._cache) >= self.max_entries:
            self._cache.pop(next(iter(self._cache)))
        self._cache[event_id] = result

    def pop(self, event_id: str) -> dict[str, Any] | None:
        return self._cache.pop(event_id, None)


class OwnerIntentBriefClient:
    """Client for Forge Owner Intent Memory, TRAE-Replacement Brief Compiler & 10-Field Org Snapshots."""

    def __init__(self, forge_base_url: str = "http://127.0.0.1:8767", token: str = "", *, timeout_s: float = 10.0) -> None:
        self.forge_base_url = forge_base_url.rstrip("/")
        self.token = token.strip()
        self.timeout_s = float(timeout_s)

    def _headers(self, *, json_body: bool = False) -> dict[str, str]:
        h = {"Accept": "application/json"}
        if json_body:
            h["Content-Type"] = "application/json"
        if self.token:
            h["X-Forge-Token"] = self.token
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def fetch_overview(self) -> dict[str, Any]:
        req = urllib.request.Request(f"{self.forge_base_url}/api/v1/owner-memory/overview", headers=self._headers(), method="GET")
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def record_preference(
        self,
        key: str,
        category: str,
        title: str,
        rule_text: str,
        *,
        rationale: str = "",
        confidence: float = 0.95,
    ) -> dict[str, Any]:
        body = json.dumps({
            "key": key,
            "category": category,
            "title": title,
            "rule_text": rule_text,
            "rationale": rationale,
            "confidence": confidence,
        }, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/owner-memory/record",
            data=body,
            headers=self._headers(json_body=True),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def compile_brief(self, project_id: str, goal: str, *, mode: str = "standard") -> dict[str, Any]:
        body = json.dumps({"project_id": project_id, "goal": goal, "mode": mode}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/owner-memory/compile-brief",
            data=body,
            headers=self._headers(json_body=True),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def fetch_project_snapshots(self, *, probe_github: bool = False) -> dict[str, Any]:
        suffix = "?probe_github=true" if probe_github else ""
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/ecosystem/project-snapshots{suffix}",
            headers=self._headers(),
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def fetch_credential_hygiene(self) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/security/credential-hygiene",
            headers=self._headers(),
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def fetch_org_executive_brief(self, *, probe_github: bool = False, stale_days: float = 7.0) -> dict[str, Any]:
        qs = f"?probe_github={'true' if probe_github else 'false'}&stale_days={float(stale_days):g}"
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/ecosystem/org-executive-brief{qs}",
            headers=self._headers(),
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def dispatch_mission(
        self,
        project_id: str,
        goal: str,
        *,
        mode: str = "standard",
        auto_enqueue_federation: bool = True,
    ) -> dict[str, Any]:
        body = json.dumps(
            {
                "project_id": project_id,
                "goal": goal,
                "mode": mode,
                "auto_enqueue_federation": bool(auto_enqueue_federation),
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/owner-memory/dispatch-mission",
            data=body,
            headers=self._headers(json_body=True),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def record_outcome_feedback(
        self,
        brief_id: str,
        verdict: str,
        summary: str,
        *,
        project_id: str = "",
        learned_rule: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "brief_id": brief_id,
            "verdict": verdict,
            "summary": summary,
            "project_id": project_id,
        }
        if learned_rule is not None:
            payload["learned_rule"] = learned_rule
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{self.forge_base_url}/api/v1/owner-memory/feedback",
            data=body,
            headers=self._headers(json_body=True),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))
