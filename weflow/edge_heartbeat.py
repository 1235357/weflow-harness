"""WeFlow-Harness v5.13.0 — Standalone Zero-Dependency Thin-Edge Heartbeat Micro-Daemon.

Designed exclusively from Python stdlib modules (no imports from `weflow.*`, `sqlite3`,
`ast`, or third-party packages) so it can execute directly under `python -S` on
resource-constrained Windows laptops with minimal Working Set and Private Commit.
"""
from __future__ import annotations

import argparse
from collections import deque
import ctypes
from ctypes import wintypes
import gc
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from typing import Any

_IDLE_PRIORITY_CLASS = 0x00000040


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def collect_windows_edge_telemetry() -> dict[str, Any]:
    """Return lightweight host RAM + current-process WS/Private telemetry (pure Win32 ctypes)."""
    if sys.platform != "win32":
        return {
            "platform": sys.platform,
            "ram_total_gb": 0.0,
            "ram_avail_gb": 0.0,
            "ram_used_pct": 0.0,
            "process_ws_mb": 0.0,
            "process_private_mb": 0.0,
        }
    k32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi

    mem = _MemoryStatusEx()
    mem.dwLength = ctypes.sizeof(mem)
    k32.GlobalMemoryStatusEx(ctypes.byref(mem))

    k32.GetCurrentProcess.restype = wintypes.HANDLE
    proc = k32.GetCurrentProcess()
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessMemoryCounters), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    pmc = _ProcessMemoryCounters()
    pmc.cb = ctypes.sizeof(pmc)
    psapi.GetProcessMemoryInfo(proc, ctypes.byref(pmc), pmc.cb)

    total_gb = round(mem.ullTotalPhys / 1073741824.0, 2)
    avail_gb = round(mem.ullAvailPhys / 1073741824.0, 2)
    return {
        "platform": "win32",
        "ram_total_gb": total_gb,
        "ram_avail_gb": avail_gb,
        "ram_used_pct": float(mem.dwMemoryLoad),
        "process_ws_mb": round(pmc.WorkingSetSize / 1048576.0, 2),
        "process_private_mb": round(pmc.PagefileUsage / 1048576.0, 2),
    }


def apply_windows_low_power_mode() -> bool:
    """Lower current process scheduling priority to IDLE_PRIORITY_CLASS on Windows."""
    if sys.platform != "win32":
        return False
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k32.SetPriorityClass.restype = wintypes.BOOL
        return bool(k32.SetPriorityClass(k32.GetCurrentProcess(), _IDLE_PRIORITY_CLASS))
    except Exception:
        return False


def trim_process_working_set() -> bool:
    """Ask Windows VM manager to trim unused working-set pages between idle intervals."""
    if sys.platform != "win32":
        return False
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.SetProcessWorkingSetSize.argtypes = [wintypes.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
        k32.SetProcessWorkingSetSize.restype = wintypes.BOOL
        return bool(k32.SetProcessWorkingSetSize(k32.GetCurrentProcess(), ctypes.c_size_t(-1), ctypes.c_size_t(-1)))
    except Exception:
        return False


def _http_json(url: str, *, method: str = "GET", body: dict[str, Any] | None = None, token: str = "", timeout_s: float = 8.0) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-Forge-Token"] = token
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _rotate_and_append_log(log_path: Path, entry: dict[str, Any], max_log_bytes: int) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if max_log_bytes > 0 and log_path.exists() and log_path.stat().st_size >= max_log_bytes:
        backup = log_path.with_name(f"{log_path.name}.1")
        if backup.exists():
            backup.unlink()
        log_path.replace(backup)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def run_thin_edge_heartbeat(
    *,
    forge_url: str = "http://192.168.51.18:3001/api/forge/api/v1/federation/agents/register",
    readyz_url: str = "http://127.0.0.1:39140/readyz",
    agent_id: str = "agentcontinue-win-v45",
    bearer_token: str = "",
    edge_mode: str = "thin",
    heartbeat_ttl_s: int = 600,
    interval_s: float = 240.0,
    adaptive: bool = True,
    max_ticks: int | None = None,
    log_file: str | Path | None = None,
    max_log_bytes: int = 65536,
    compact_log: bool = True,
    quiet: bool = True,
    low_power: bool = True,
    trim_ws: bool = True,
    sleep_fn: Any = None,
) -> list[dict[str, Any]]:
    """Run bounded-memory, zero-bloat thin-edge heartbeat daemon."""
    if low_power:
        apply_windows_low_power_mode()
    if trim_ws:
        gc.collect()
        trim_process_working_set()

    reg_url = forge_url.strip().rstrip("/")
    if reg_url.endswith("/agents/register"):
        hb_url = f"{reg_url[:-len('/agents/register')]}/agents/{agent_id}/heartbeat"
    else:
        hb_url = f"{reg_url}/{agent_id}/heartbeat"

    log_path = Path(log_file) if log_file else None
    hist: deque[dict[str, Any]] = deque(maxlen=max_ticks if max_ticks is not None else 16)
    registered_once = False
    base_interval = max(15.0, float(interval_s))
    next_interval = base_interval
    tick = 0

    while max_ticks is None or tick < int(max_ticks):
        tick += 1
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        telem = collect_windows_edge_telemetry()
        entry: dict[str, Any]

        try:
            pl = _http_json(readyz_url, method="GET", timeout_s=3.0)
            if not (pl.get("ok") and pl.get("ready")):
                entry = {"tick": tick, "ts": now_iso, "ok": False, "stage": "readyz_not_ready"}
            else:
                if not registered_once:
                    reg_body = {
                        "agent_id": agent_id,
                        "agent_type": "agentcontinue",
                        "display_name": "AgentContinue v4.5.0 Windows Companion (Thin Edge)",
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
                        "metadata": {
                            "tools": int(pl.get("tools", 26)),
                            "tunnelMode": str(pl.get("tunnelMode") or "openai"),
                            "paused": bool(pl.get("paused", False)),
                            "relay_url": str(pl.get("mcpUrl") or ""),
                            "edge_mode": edge_mode,
                            "heartbeat_ttl_s": int(heartbeat_ttl_s),
                            "host_telemetry": telem,
                        },
                    }
                    _http_json(reg_url, method="POST", body=reg_body, token=bearer_token, timeout_s=8.0)
                    registered_once = True

                hb_body = {
                    "status": "paused" if pl.get("paused") else "online",
                    "edge_mode": edge_mode,
                    "heartbeat_ttl_s": int(heartbeat_ttl_s),
                    "host_telemetry": telem,
                }
                try:
                    f_resp = _http_json(hb_url, method="POST", body=hb_body, token=bearer_token, timeout_s=8.0)
                except urllib.error.HTTPError as exc:
                    if int(exc.code) == 404:
                        reg_body_retry = {
                            "agent_id": agent_id,
                            "agent_type": "agentcontinue",
                            "display_name": "AgentContinue v4.5.0 Windows Companion (Thin Edge)",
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
                            "metadata": {
                                "tools": int(pl.get("tools", 26)),
                                "tunnelMode": str(pl.get("tunnelMode") or "openai"),
                                "paused": bool(pl.get("paused", False)),
                                "relay_url": str(pl.get("mcpUrl") or ""),
                                "edge_mode": edge_mode,
                                "heartbeat_ttl_s": int(heartbeat_ttl_s),
                                "host_telemetry": telem,
                            },
                        }
                        f_resp = _http_json(reg_url, method="POST", body=reg_body_retry, token=bearer_token, timeout_s=8.0)
                        registered_once = True
                    else:
                        raise

                srv_next = f_resp.get("recommended_interval_s") if isinstance(f_resp, dict) else None
                if adaptive and isinstance(srv_next, (int, float)) and not isinstance(srv_next, bool):
                    next_interval = max(15.0, min(600.0, float(srv_next)))
                else:
                    next_interval = base_interval

                if compact_log:
                    entry = {
                        "tick": tick,
                        "ts": now_iso,
                        "ok": True,
                        "status": str(f_resp.get("status", "online")),
                        "age_s": f_resp.get("age_s", 0.0),
                        "next_s": int(round(next_interval)),
                        "ram_pct": telem.get("ram_used_pct"),
                        "ws_mb": telem.get("process_ws_mb"),
                        "priv_mb": telem.get("process_private_mb"),
                    }
                else:
                    entry = {
                        "tick": tick,
                        "ts": now_iso,
                        "ok": True,
                        "heartbeat": True,
                        "readyz": pl,
                        "host_telemetry": telem,
                        "forge_response": f_resp,
                    }
        except Exception as exc:
            entry = {"tick": tick, "ts": now_iso, "ok": False, "error": f"{type(exc).__name__}: {exc}"}
            next_interval = min(120.0, base_interval)

        hist.append(entry)
        if log_path is not None:
            _rotate_and_append_log(log_path, entry, max_log_bytes)
        if not quiet and sys.stdout is not None:
            try:
                sys.stdout.write(json.dumps(entry, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            except OSError:
                pass

        if trim_ws:
            gc.collect()
            trim_process_working_set()

        if max_ticks is not None and tick >= int(max_ticks):
            break
        if sleep_fn is not None:
            sleep_fn(next_interval)
        else:
            time.sleep(next_interval)

    return list(hist)


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="edge_heartbeat", description="WeFlow-Harness Zero-Dependency Thin-Edge Heartbeat")
    p.add_argument("--forge-url", default="http://192.168.51.18:3001/api/forge/api/v1/federation/agents/register")
    p.add_argument("--readyz-url", default="http://127.0.0.1:39140/readyz")
    p.add_argument("--agent-id", default="agentcontinue-win-v45")
    p.add_argument("--token", default=os.environ.get("FORGE_API_TOKEN", ""))
    p.add_argument("--edge-mode", default="thin")
    p.add_argument("--heartbeat-ttl", type=int, default=600)
    p.add_argument("--interval", type=float, default=240.0)
    p.add_argument("--no-adaptive", action="store_true")
    p.add_argument("--watch", action="store_true")
    p.add_argument("--once", action="store_true")
    p.add_argument("--max-ticks", type=int, default=0)
    p.add_argument("--log-file", default="")
    p.add_argument("--max-log-bytes", type=int, default=65536)
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--no-low-power", action="store_true")
    p.add_argument("--no-trim-ws", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    if args.once or not args.watch:
        max_ticks: int | None = 1
        quiet = False
    else:
        max_ticks = int(args.max_ticks) if int(args.max_ticks) > 0 else None
        quiet = not bool(args.verbose)

    ticks = run_thin_edge_heartbeat(
        forge_url=args.forge_url,
        readyz_url=args.readyz_url,
        agent_id=args.agent_id,
        bearer_token=args.token,
        edge_mode=args.edge_mode,
        heartbeat_ttl_s=int(args.heartbeat_ttl),
        interval_s=float(args.interval),
        adaptive=not bool(args.no_adaptive),
        max_ticks=max_ticks,
        log_file=args.log_file.strip() or None,
        max_log_bytes=int(args.max_log_bytes),
        compact_log=True,
        quiet=quiet,
        low_power=not bool(args.no_low_power),
        trim_ws=not bool(args.no_trim_ws),
    )
    return 0 if any(t.get("ok") for t in ticks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
