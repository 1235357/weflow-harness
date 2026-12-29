# Connecting Live Chat Adapters and Scoped Forge Workers

[Home](../README.md) · [Trade-offs](TRADEOFFS.md) · [Source map](RUNTIME-MAP.md) · [Deploy on Linux](../DEPLOY.md)

The default `weflow-harness` installation runs completely offline on `127.0.0.1:8790` with synthetic identities and local SQLite databases. This guide shows the exact contract for wiring two external integrations without violating scope isolation or safety invariants:

1. A **real chat transport adapter** (official WeCom callback or audited desktop observer).
2. A **remote scoped Forge worker endpoint** implementing the 6-step work lifecycle (`presence -> inbox -> claim -> heartbeat -> result -> receipt`).

Run the self-contained offline contract first (Python 3.10+ stdlib only, zero network calls):

```sh
python3 -I -B -S examples/live_adapter_contract.py
```

---

## 1. Chat Transport Adapter Contract

Your transport adapter sits at the trust boundary between a messaging channel and WeFlow's deterministic runtime modules. Keep all credentials, webhook signature verification, and OS window handles inside the adapter—never inside the LLM prompt.

```mermaid
flowchart LR
    A[External Channel / Observer] --> B[validate_transport_policy]
    B --> C[split_quote_envelope + Ingress]
    C --> D[evaluate_catchup_batch]
    D --> E[verify_capability_claims]
    E --> F[assert_safe_desktop_keys + Bounds Check]
    F --> G[Outbox + Receipt Verification]
```

### Mandatory Adapter Checklist

| Stage | Public Module | Contract Enforced |
| --- | --- | --- |
| Protocol policy | [transport_adapter.py](../weflow/wechat/transport_adapter.py) | Reject `native_dll_hook`, `unofficial_ipad_protocol`, and `sqlcipher_db_decrypt` via `validate_transport_policy`. |
| Quote parsing | [quote_context.py](../weflow/wechat/quote_context.py) | Extract `(body, quoted_sender, quoted_text)` via `split_quote_envelope`; detect implicit assistant replies via `is_implicit_quote_to_assistant`. |
| Restart catch-up | [catchup.py](../weflow/wechat/catchup.py) | Enforce `1800s` freshness, SQLite `CatchupSeenStore`, echo/chitchat/notice silence, `has_meaningful_digest_overlap`, and max-1 aggregated reply per batch. |
| Desktop send safety | [quote_context.py](../weflow/wechat/quote_context.py), [desktop_checks.py](../weflow/wechat/desktop_checks.py) | Validate `check_multiline_quote_preview_bounds(..., min_visible_px=12)` and `assert_safe_desktop_keys(...)` (forbidding `Escape`). |
| Honesty pre-send gate | [claim_gate.py](../weflow/egm/claim_gate.py) | Block draft text asserting `planned` or `disabled` capabilities are already live via `verify_capability_claims`. |
| Dual-ledger telemetry | [dual_ledger.py](../weflow/agentops/dual_ledger.py) | Record transport status separately from `is_tool_result_ok(payload)` alongside 6-stage latencies (`poll_ms` .. `send_ms`). |

Never synthesize stable `message_id` values from pixel coordinates or truncated snippets. When using a desktop observer, fall back to bounded scrollback ([EchoIngress.catch_up](../weflow/wechat/echo.py)) and pause on ambiguous modals ([modal_guard](../weflow/wechat/desktop_checks.py)).

---

## 2. Remote Scoped Forge Worker Lifecycle

A remote worker never receives global credentials or unrestricted room access. Instead, it authenticates with a **project- and room-scoped bearer token** against a loopback bridge (`http://127.0.0.1:8769`) or an operator-configured HTTPS endpoint (`https://forge.example.test`) and executes six explicit steps:

```text
presence -> inbox -> claim -> heartbeat -> result -> receipt
```

| Step | Method & Path | Required Fields | Fail-Closed Rule |
| --- | --- | --- | --- |
| 1. `presence` | `POST /v1/workers/presence` | `worker_id`, `scope`, `capabilities`, `version` | Reject unregistered scopes or empty capabilities (`403`). |
| 2. `inbox` | `GET /v1/workers/inbox` | `worker_id`, `scope`, `limit` | Return only queued items matching the worker's authorized `scope`. |
| 3. `claim` | `POST /v1/workers/claim` | `worker_id`, `work_id`, `idempotency_key`, `lease_ttl_s` | Atomic single-winner claim; a competing worker gets `409 conflict`. |
| 4. `heartbeat` | `POST /v1/workers/heartbeat` | `worker_id`, `work_id`, `lease_token`, `progress_pct` | Reject expired or mismatched `lease_token` (`409`). |
| 5. `result` | `POST /v1/workers/result` | `worker_id`, `work_id`, `lease_token`, `summary`, `artifact_sha256` | Check `is_tool_result_ok(body)` even when HTTP status is `200`. |
| 6. `receipt` | `POST /v1/workers/receipt` | `work_id`, `request_id`, `room_id`, `body_sha256`, `delivery_status` | Record delivery evidence separately from task completion; keep unresolved sends open. |

### Endpoint Configuration Rules

- **Loopback development:** bind local test bridges strictly to `http://127.0.0.1:8769` (never a wildcard or public interface).
- **Remote production:** require `https://forge.example.test` with verified TLS certificates (`ssl.CERT_REQUIRED`, hostname checks enabled) and per-worker scoped bearer tokens passed via environment or 0600 file—never hardcoded in source or committed to Git.
- **Dual-ledger logging:** every worker RPC call must log both HTTP status and `is_tool_result_ok(payload)` to [DualStageLatencyLedger](../weflow/agentops/dual_ledger.py). When an incident yields a reusable operational lesson, key it deterministically with `build_rsi_lesson_memory_key(category, content_sha256)` ([lesson_keys.py](../weflow/rsi/lesson_keys.py)).

Inspect [examples/live_adapter_contract.py](../examples/live_adapter_contract.py) for the complete runnable reference implementation of both contracts.

---

## 3. Clean-ECS Agent Install Prompt

Copy this prompt to a coding agent operating on a fresh Ubuntu 22.04/24.04 cloud VM (clean ECS) over SSH:

> Install https://github.com/1235357/weflow-harness at tag `self-host-v1.3.9` on this Ubuntu VM using the existing non-root SSH user. Read `AGENTS.md`, `DEPLOY.md`, and `docs/LIVE-ADAPTERS.md` first. Inspect running services and open ports before changing anything, and leave existing services, firewall rules, and private accounts untouched. Deploy the loopback user service on `127.0.0.1:8790` via `bash deploy/linux.sh`, then run the one-command verification suite below. Confirm `unauthenticated: 401`, document scope isolation (`pickup: Thursday`, `wholesale: withheld`, `other_project: withheld`), `team-check`, and `examples/live_adapter_contract.py` (`all_checks_passed: true`). Keep the generated token strictly on the host (never paste it into chat), leave live chat accounts disconnected, and report the installed commit SHA, service PID, linger status, and local SSH tunnel command.

---

## 4. One-Command Verification

From the checked-out `self-host-v1.3.9` directory on Linux (after running `bash deploy/linux.sh`):

```sh
python3 -I -B -S examples/live_adapter_contract.py && python3 -I -B -S examples/team_workflow.py && python3 -I -B -S examples/reconnect.py && python3 -I deploy/host.py verify && python3 -I deploy/host.py team-check
```

All five commands run strictly locally (loopback + temporary SQLite), require zero third-party packages or API keys, and exit `0` only when every contract check passes.
