"""Gateway-only send identity; neither a WeChat nor a recipient receipt."""

from __future__ import annotations

import hashlib
import json
import socket

POPOUT_ABSENT = frozenset({"no_popout_window", "worker_missing"})
IDENTITY_BLOCKED = frozenset({
    "identity_mismatch", "bound_popout_unavailable", "ambiguous_popout_identity", "binding_unverified",
})
MAIN_PREFLIGHT_BLOCKED = frozenset({"chat_mismatch", "window_unavailable", "chat_input_not_found"})


def operation_fingerprint(kind: str, payload: dict) -> str:
    canonical = json.dumps([kind, payload], sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def reply_binding(request_id: str, scope_hash: str) -> str:
    return operation_fingerprint("reply", {"id": request_id, "scope": scope_hash})


def plain_text_binding(request_id: str, chat: str, text: str, at=None) -> str:
    return reply_binding(request_id, operation_fingerprint("text", {
        "chat": chat, "text": text, "at": at or [], "dry_run": False,
        "allow_foreground": False, "queue": False,
    }))


def report_binding(request_id: str, chat: str) -> str:
    """Correlation only, not a credential. Keep chat names out of access logs."""
    return hashlib.sha256(f"{request_id}\0{chat}".encode("utf-8")).hexdigest()


def current_dispatcher() -> str:
    # Linux boot and process start together distinguish PID reuse. Non-Linux
    # runtimes support reservation but leave crash recovery to an operator.
    import os
    import uuid
    return json.dumps([socket.gethostname(), os.getpid(), _marker(os.getpid()) or uuid.uuid4().hex])


def _marker(pid: int):
    from pathlib import Path
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        ticks = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()[19]
        return f"{boot}@{int(ticks)}"
    except (OSError, IndexError, ValueError):
        return None


def dispatcher_gone(identity: str) -> bool:
    import os
    import sys
    import re
    if not sys.platform.startswith("linux"):
        return False
    try:
        host, pid, marker = json.loads(identity)
        if (host != socket.gethostname() or type(pid) is not int or pid <= 0
                or not isinstance(marker, str)
                or not re.fullmatch(r"[a-f0-9-]{36}@[0-9]+", marker)):
            return False
        os.kill(pid, 0)
        observed = _marker(pid)
        return observed is not None and observed != marker
    except ProcessLookupError:
        return True
    except (OSError, TypeError, ValueError, OverflowError):
        return False
