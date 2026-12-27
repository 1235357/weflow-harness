"""Offline runnable contract for connecting a live chat adapter + scoped Forge worker endpoint.

Exercises Python 3.10+ stdlib modules only with zero external network calls:
  1. Chat transport adapter contract (policy, quote envelope, catch-up batch, bounds/keys, claim gate).
  2. Remote scoped Forge worker lifecycle (`presence -> inbox -> claim -> heartbeat -> result -> receipt`)
     against a local loopback / example endpoint contract (`http://127.0.0.1:8769` or `https://forge.example.test`).
  3. Dual transport-vs-payload latency ledger and deterministic RSI lesson key generation.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import urlsplit

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from weflow.agentops.dual_ledger import DualStageLatencyLedger, is_tool_result_ok
from weflow.egm.claim_gate import CapabilitySpec, verify_capability_claims
from weflow.rsi.lesson_keys import build_rsi_lesson_key_from_text
from weflow.wechat.catchup import CatchupCandidate, CatchupSeenStore, evaluate_catchup_batch
from weflow.wechat.quote_context import (
    assert_safe_desktop_keys,
    check_multiline_quote_preview_bounds,
    is_implicit_quote_to_assistant,
    split_quote_envelope,
)
from weflow.wechat.transport_adapter import WeComExternalGroupAdapter, validate_transport_policy

DEFAULT_LOCAL_ENDPOINT = "http://127.0.0.1:8769"
EXAMPLE_REMOTE_ENDPOINT = "https://forge.example.test"


def validate_worker_endpoint(endpoint_url: str) -> str:
    """Allow only loopback HTTP or explicit HTTPS endpoints; reject private LAN literals."""
    parsed = urlsplit(str(endpoint_url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid worker endpoint URL: {endpoint_url!r}")
    if parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("Plain HTTP is restricted to loopback; use HTTPS for remote endpoints")
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"


@dataclass
class _WorkItem:
    work_id: str
    scope: str
    room_id: str
    prompt: str
    status: str = "queued"
    claimed_by: str = ""
    lease_token: str = ""
    progress_pct: int = 0
    result_summary: str = ""
    artifact_sha256: str = ""
    receipt: dict[str, Any] | None = None


class SimulatedScopedForgeEndpoint:
    """In-process reference server enforcing the 6-step scoped Forge worker contract."""

    def __init__(self, endpoint_url: str = DEFAULT_LOCAL_ENDPOINT, *, allowed_scopes: set[str] | None = None) -> None:
        self.endpoint_url = validate_worker_endpoint(endpoint_url)
        self.allowed_scopes = set(allowed_scopes or {"project:demo:room-blue"})
        self.workers: dict[str, dict[str, Any]] = {}
        self.items: dict[str, _WorkItem] = {}

    def enqueue(self, work_id: str, *, scope: str, room_id: str, prompt: str) -> None:
        self.items[work_id] = _WorkItem(work_id=work_id, scope=scope, room_id=room_id, prompt=prompt)

    def post_presence(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        scope = str(payload.get("scope") or "").strip()
        worker_id = str(payload.get("worker_id") or "").strip()
        caps = list(payload.get("capabilities") or [])
        if not worker_id or scope not in self.allowed_scopes or not caps:
            return 403, {"ok": False, "status": "denied", "error": "scope_or_capability_denied"}
        self.workers[worker_id] = {"worker_id": worker_id, "scope": scope, "capabilities": caps}
        return 200, {
            "ok": True,
            "status": "online",
            "endpoint": self.endpoint_url,
            "worker_id": worker_id,
            "scope": scope,
            "heartbeat_interval_s": 30,
        }

    def get_inbox(self, *, worker_id: str, scope: str, limit: int = 10) -> tuple[int, dict[str, Any]]:
        worker = self.workers.get(worker_id)
        if not worker or worker["scope"] != scope:
            return 403, {"ok": False, "status": "denied", "error": "worker_scope_mismatch"}
        queued = [
            {"work_id": item.work_id, "scope": item.scope, "room_id": item.room_id, "prompt": item.prompt}
            for item in self.items.values()
            if item.scope == scope and item.status == "queued"
        ][: max(1, int(limit))]
        return 200, {"ok": True, "status": "ok", "items": queued}

    def post_claim(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        worker_id = str(payload.get("worker_id") or "").strip()
        work_id = str(payload.get("work_id") or "").strip()
        item = self.items.get(work_id)
        worker = self.workers.get(worker_id)
        if not item or not worker or item.scope != worker["scope"]:
            return 403, {"ok": False, "status": "denied", "error": "claim_scope_denied"}
        if item.status != "queued":
            return 409, {"ok": False, "status": "denied", "error": "already_claimed"}
        item.status = "claimed"
        item.claimed_by = worker_id
        item.lease_token = f"lease_{secrets.token_hex(8)}"
        return 200, {
            "ok": True,
            "status": "claimed",
            "work_id": work_id,
            "lease_token": item.lease_token,
            "lease_ttl_s": int(payload.get("lease_ttl_s", 120)),
        }

    def post_heartbeat(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        item = self.items.get(str(payload.get("work_id") or ""))
        if not item or item.claimed_by != payload.get("worker_id") or item.lease_token != payload.get("lease_token"):
            return 409, {"ok": False, "status": "denied", "error": "invalid_lease"}
        item.progress_pct = max(0, min(100, int(payload.get("progress_pct", 0))))
        return 200, {"ok": True, "status": "alive", "work_id": item.work_id, "progress_pct": item.progress_pct}

    def post_result(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        item = self.items.get(str(payload.get("work_id") or ""))
        if not item or item.claimed_by != payload.get("worker_id") or item.lease_token != payload.get("lease_token"):
            return 200, {"ok": False, "status": "denied", "error": "lease_mismatch_inside_http_200"}
        item.status = "completed"
        item.result_summary = str(payload.get("summary") or "").strip()
        item.artifact_sha256 = str(payload.get("artifact_sha256") or "").strip()
        return 200, {
            "ok": True,
            "status": "accepted",
            "work_id": item.work_id,
            "artifact_sha256": item.artifact_sha256,
        }

    def post_receipt(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        item = self.items.get(str(payload.get("work_id") or ""))
        if not item or item.status != "completed":
            return 409, {"ok": False, "status": "failed", "error": "result_not_recorded"}
        if payload.get("room_id") != item.room_id:
            return 200, {"ok": False, "status": "denied", "error": "wrong_room_receipt"}
        item.receipt = dict(payload)
        item.status = "receipt_recorded"
        return 200, {
            "ok": True,
            "status": "receipt_recorded",
            "work_id": item.work_id,
            "request_id": payload.get("request_id"),
        }


def run_contract(
    *,
    local_endpoint: str = DEFAULT_LOCAL_ENDPOINT,
    remote_endpoint_example: str = EXAMPLE_REMOTE_ENDPOINT,
) -> dict[str, Any]:
    """Execute the full offline chat-adapter + scoped Forge worker contract."""
    validated_local = validate_worker_endpoint(local_endpoint)
    validated_remote = validate_worker_endpoint(remote_endpoint_example)

    # 1. Chat transport normalization & policy
    adapter = WeComExternalGroupAdapter(corp_id="demo-corp", agent_id="demo-agent", configured=True)
    validate_transport_policy(adapter.name)
    forbidden_blocked = False
    try:
        validate_transport_policy("native_dll_hook")
    except ValueError:
        forbidden_blocked = True

    inbound = adapter.normalize_inbound(
        {
            "ChatId": "room-blue",
            "ExternalUserID": "reviewer-1",
            "MsgType": "text",
            "Content": "(Quote Assistant's message: Cut v2 is reviewed.) Please include the review date.",
        }
    )
    body, quoted_sender, quoted_text = split_quote_envelope(inbound.text)
    implicit_quote = is_implicit_quote_to_assistant(inbound.text, ["Assistant", "WeFlow"])

    # 2. Desktop key safety & multiline preview bounds
    safe_keys = assert_safe_desktop_keys(["Ctrl+V", "Return"])
    escape_blocked = False
    try:
        assert_safe_desktop_keys(["Escape"])
    except ValueError:
        escape_blocked = True
    bounds_ok = check_multiline_quote_preview_bounds(620, 580, (120, 584, 520, 620), min_visible_px=12)
    bounds_clipped = check_multiline_quote_preview_bounds(620, 580, (120, 574, 520, 590), min_visible_px=12)

    # 3. Restart catch-up batching (1800s freshness + overlap + max-1 reply)
    now = 1_750_000_000.0
    with TemporaryDirectory() as tmp:
        seen_store = CatchupSeenStore(Path(tmp) / "catchup.sqlite3")
        batch = evaluate_catchup_batch(
            [
                CatchupCandidate("evt-stale", "room-blue", "u1", "Check the old draft from last week.", now - 2400),
                CatchupCandidate("evt-echo", "room-blue", "Assistant", "Cut v2 is ready.", now - 120),
                CatchupCandidate("evt-ack", "room-blue", "u2", "收到", now - 90),
                CatchupCandidate(
                    "evt-digest",
                    "room-blue",
                    "u3",
                    "Please publish the Thursday pickup schedule update for depot A.",
                    now - 60,
                ),
                CatchupCandidate("evt-live-1", "room-blue", "reviewer-1", body, now - 30, addressed_to_assistant=True),
                CatchupCandidate(
                    "evt-live-2",
                    "room-blue",
                    "reviewer-2",
                    "Also verify the SHA-256 checksum for cut v2 before sharing.",
                    now - 10,
                ),
            ],
            room_id="room-blue",
            now=now,
            seen_store=seen_store,
            daily_digest_texts=["Daily digest: Please publish the Thursday pickup schedule update for depot A."],
            assistant_names=["Assistant"],
            mark_seen=True,
        )
        replay_batch = evaluate_catchup_batch(
            [CatchupCandidate("evt-live-1", "room-blue", "reviewer-1", body, now - 30)],
            room_id="room-blue",
            now=now + 5,
            seen_store=seen_store,
        )

        # 4. Claim-vs-Code honesty gate
        capabilities = [
            CapabilitySpec("receipt_verification", "live", ("receipt verification", "回执核验")),
            CapabilitySpec("auto_video_render", "planned", ("auto video render", "自动渲染")),
        ]
        blocked_claim = verify_capability_claims("目前已经上线自动渲染功能。", capabilities)
        honest_claim = verify_capability_claims(
            "Receipt verification is already live, while auto video render is planned.",
            capabilities,
        )

        # 5. Scoped Forge worker lifecycle (presence -> inbox -> claim -> heartbeat -> result -> receipt)
        endpoint = SimulatedScopedForgeEndpoint(validated_local, allowed_scopes={"project:demo:room-blue"})
        endpoint.enqueue("work-101", scope="project:demo:room-blue", room_id="room-blue", prompt=batch.aggregated_prompt)
        ledger = DualStageLatencyLedger(Path(tmp) / "dual_ledger.sqlite3")

        p_status, p_body = endpoint.post_presence(
            {"worker_id": "worker-linux-1", "scope": "project:demo:room-blue", "capabilities": ["review_lookup"]}
        )
        i_status, i_body = endpoint.get_inbox(worker_id="worker-linux-1", scope="project:demo:room-blue")
        c_status, c_body = endpoint.post_claim(
            {"worker_id": "worker-linux-1", "work_id": "work-101", "idempotency_key": "idem-101", "lease_ttl_s": 120}
        )
        compete_status, compete_body = endpoint.post_claim(
            {"worker_id": "worker-linux-1", "work_id": "work-101", "idempotency_key": "idem-102", "lease_ttl_s": 120}
        )
        h_status, h_body = endpoint.post_heartbeat(
            {"worker_id": "worker-linux-1", "work_id": "work-101", "lease_token": c_body["lease_token"], "progress_pct": 60}
        )
        # Demonstrate dual-ledger catching an HTTP 200 whose inner payload is denied
        bad_r_status, bad_r_body = endpoint.post_result(
            {"worker_id": "worker-linux-1", "work_id": "work-101", "lease_token": "stale-token", "summary": "bad"}
        )
        ledger.record(
            trace_id="tr-bad-lease",
            tool_name="forge_post_result",
            transport_status=bad_r_status,
            payload=bad_r_body,
            poll_ms=12.0,
            queue_wait_ms=4.0,
            context_read_ms=18.5,
            llm_ms=0.0,
            quote_ms=0.0,
            send_ms=6.0,
            room_id="room-blue",
        )

        reply_text = "Verified cut v2 (review date recorded); SHA-256 matches manifest."
        artifact_hash = hashlib.sha256(b"verified-cut-v2-manifest").hexdigest()
        r_status, r_body = endpoint.post_result(
            {
                "worker_id": "worker-linux-1",
                "work_id": "work-101",
                "lease_token": c_body["lease_token"],
                "summary": reply_text,
                "artifact_sha256": artifact_hash,
            }
        )
        rc_status, rc_body = endpoint.post_receipt(
            {
                "work_id": "work-101",
                "request_id": "req-101",
                "room_id": "room-blue",
                "body_sha256": hashlib.sha256(reply_text.encode("utf-8")).hexdigest(),
                "delivery_status": "sent",
            }
        )
        ledger.record(
            trace_id="tr-work-101",
            tool_name="forge_post_receipt",
            transport_status=rc_status,
            payload=rc_body,
            poll_ms=11.0,
            queue_wait_ms=5.0,
            context_read_ms=24.0,
            llm_ms=410.0,
            quote_ms=32.0,
            send_ms=48.0,
            room_id="room-blue",
        )
        ledger_summary = ledger.summary(room_id="room-blue")

    lesson_key = build_rsi_lesson_key_from_text(
        "Desktop Safety",
        "Never send Escape during quote preview verification; hold on unexpected modal windows.",
    )

    checks = {
        "forbidden_protocol_blocked": forbidden_blocked,
        "quote_envelope_parsed": (body == "Please include the review date." and quoted_sender == "Assistant"),
        "implicit_quote_detected": implicit_quote,
        "escape_key_blocked": escape_blocked and safe_keys == ("Ctrl+V", "Return"),
        "multiline_preview_bounds_checked": bounds_ok.ok and (not bounds_clipped.ok),
        "catchup_single_reply_enforced": batch.should_reply and batch.max_replies == 1 and len(batch.selected) == 2,
        "catchup_reopen_deduped": (not replay_batch.should_reply) and replay_batch.suppressed[0].reason == "already_seen",
        "claim_gate_enforced": (not blocked_claim.ok) and honest_claim.ok,
        "lifecycle_complete": (
            p_status == 200
            and i_status == 200
            and len(i_body["items"]) == 1
            and c_status == 200
            and compete_status == 409
            and h_status == 200
            and r_status == 200
            and rc_status == 200
            and rc_body["status"] == "receipt_recorded"
        ),
        "dual_ledger_caught_http200_denial": (
            bad_r_status == 200
            and (not is_tool_result_ok(bad_r_body))
            and ledger_summary["silent_failure_count"] == 1
            and ledger_summary["effective_ok_count"] == 1
        ),
        "rsi_lesson_key_deterministic": lesson_key.startswith("rsi_lesson:desktop_safety:"),
    }

    return {
        "endpoints": {
            "local_loopback": validated_local,
            "remote_example": validated_remote,
        },
        "lifecycle": ["presence", "inbox", "claim", "heartbeat", "result", "receipt"],
        "quote_context": {
            "body": body,
            "quoted_sender": quoted_sender,
            "quoted_text": quoted_text,
            "implicit_quote_to_assistant": implicit_quote,
        },
        "catchup": {
            "selected_event_ids": [c.event_id for c in batch.selected],
            "suppressed_reasons": {d.event_id: d.reason for d in batch.suppressed},
            "max_replies": batch.max_replies,
        },
        "dual_ledger_summary": ledger_summary,
        "rsi_lesson_key": lesson_key,
        "checks": checks,
        "all_checks_passed": all(checks.values()),
    }


if __name__ == "__main__":
    report = run_contract()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report["all_checks_passed"]:
        sys.exit(1)
