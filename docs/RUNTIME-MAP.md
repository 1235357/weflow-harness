# What runs on your server?

[Home](../README.md) · [中文](GRASS-FORGE.zh-CN.md) · [Runbook](../DEPLOY.md) · [Trade-offs](TRADEOFFS.md) · [Live adapters](LIVE-ADAPTERS.md) · [Trace viewer](https://1235357.github.io/weflow-harness/team.html)

In a project chat, every person can see one conversation. Behind it, the gateway, agent, worker and sender can restart independently. Someone has to keep the same assignment identifiable across all four. The public distribution uses local databases to reproduce those decisions on one host.

```mermaid
sequenceDiagram
    participant C as Chat
    participant G as Grass
    participant F as Forge
    participant W as Worker
    C->>G: Message M1 · find the reviewed cut
    G->>G: Scope, policy, approval
    G->>F: Dispatch D1
    F->>W: Store task T1
    F--xG: Acknowledgement lost
    G->>F: Lookup D1
    F-->>G: T1 and its current attempt
    W-->>G: Result for T1
    G->>G: Review the result
    G->>C: Reply R1
    C-->>G: Match R1, room and text
    C->>G: Message M2 · include the date
    G->>G: Child of M1, new approval
```

The sequence shows logical roles. The default worker stores a job in SQLite. No remote renderer or chat service is contacted. A direct read-only lookup in a connected system can skip a work order. The sample deliberately takes the longer path to show the failure between admission and acknowledgement.

## Operate the local ledger

<a id="operate"></a>
```sh
printf '%s\n' '{"action":"receive","room":"internal","message_id":"demo-1","text":"Find the reviewed cut."}' | python3 -I deploy/host.py team
printf '%s\n' '{"action":"list"}' | python3 -I deploy/host.py team
```

Try the first command twice. Both responses carry the same `case_id` and the list contains one case for this message. Change just the text under that ID and the service rejects the conflict. Change the room to `external` and it returns `withheld` before creating work. Use sample text. These records persist.

The owner CLI reads the token on the host. It calls `POST /v1/team` with one JSON object. Use each returned ID verbatim. Evaluate `state` before continuing. The server returns HTTP 400 for invalid combinations. The following are example commands for the same object field, `action`.

| Action | Fields besides action | What changes |
| --- | --- | --- |
| receive | room, message_id, text | Accepted event creates a pending case |
| [catch_up](RECONNECT.md#follow-a-real-local-transaction) | room, batch_id, messages, optional answers | Save one decision per message in an ordered batch of 1–30. Open at most one case. Retry with the original envelope. |
| approve / reject | case_id, also reason on rejection | Record a decision |
| dispatch | case_id, optional blocked=true | The test worker persists the brief. With blocked set, its acknowledgement disappears |
| verify | case_id, found=true | Look up the original persisted worker task |
| complete | case_id, task_id, summary | Attach a caller-supplied result for review |
| review | case_id | Prepare a reply for the original room |
| receipt | case_id, request_id, room, body, status | Compare the supplied observation to the queued reply |
| follow_up | case_id, message_id, text | New case with a reference to the original |
| get / list | case_id for get, no fields for list | Read saved state |

`GET /v1/team/check` runs synthetic controls in temporary storage. The unauthenticated `/team` viewer always contains a separate sample. Neither endpoint renders your stored cases. The [tests](../tests/test_team_service.py) insert private-looking text and check the HTML for leaks. The local user, token and process share one trust boundary. One operator simulates the different roles. For a real integration inject trusted identity and a current grant lookup via [TeamWorkflow](TEAM-RUNTIME.md). Never forward untrusted chat JSON to this operator endpoint.

The service stores messages in `team-events.db` and cases in `team-cases.db` under the existing owner-only data directory. Acknowledgement clears the pending body in the first database. The case ledger still retains text and event history. Back up both with the service stopped. There is no automatic retention limit. The two commits can fail independently. Redeliver the identical envelope after interruption. The case layer rechecks message identity before acknowledging the intake.

## Source correspondence

The source reference is **Grass R25**, inspected on 2026-12-27 UTC. The table distinguishes code shared with the deployment, rules adapted for a single operator and services that require a separate connection. A private comparison checks **20 mapped private paths** (plus 2 extra function checks) spanning three complete files, selected functions in adapted R24 modules, and four R25 AST-matched helper functions. The open repository builds without the private checkout.

| Source responsibility | Public implementation | Relationship and default use |
| --- | --- | --- |
| Visible window overlap | [message_anchor.py](../weflow/wechat/message_anchor.py) | Same source. Fingerprint helper for an adapter. Structured intake uses stable IDs. |
| Fast rule and burst aggregation | [debounce.py](../weflow/wechat/debounce.py) | Same source. The probe calls the gate. The optional debouncer needs an event producer. |
| Terminal manifest vs worker status | [delivery_proof.py](../weflow/forge_bridge/delivery_proof.py) | Same source. Used in the probe and [offline inspector](INSPECT-DELIVERY.md). |
| Inbound ledger and outbound reservations | [event_store.py](../weflow/wechat/event_store.py), [outbound.py](../weflow/wechat/outbound.py) | Adapted. Stable sender checks travel with the store. Local Linux process identity uses boot ID and start ticks. The probe exercises reservation. |
| Reviewed export | [video_evidence.py](../weflow/forge_bridge/video_evidence.py) | Adapted. The caller must supply a project. A legacy preview alone cannot bind an exact revision. |
| Delivery and retry | [outbox.py](../weflow/orchestration/outbox.py) | Adapted. No preset recipients. The [optional sender](OUTBOX.md) requires your transport. The sample case queue is separate. |
| Linux observation, address and quote rules | [ingress.py](../weflow/wechat/ingress.py), [reply_policy.py](../weflow/wechat/reply_policy.py) | Portable policy. Ingress runs on operator intake. Classification and editor checks are callable library paths. A desktop login or authenticated event adapter is external. |
| Conversation recovery and echoes | [reconnect.py](../weflow/wechat/reconnect.py), [echo.py](../weflow/wechat/echo.py) | Adapted. The service compares stored outbound fragments and groups pending messages. The public operator supplies explicit reply IDs. Production can also use conversation history. |
| Desktop observations and turn boundaries | [linux_snapshot.py](../weflow/wechat/linux_snapshot.py), [conversation.py](../weflow/wechat/conversation.py) | Selected functions for comparing headers, search overlays, quote previews and conversational cues. They accept observed data. A channel adapter collects it. |
| Quote envelope parsing & desktop key safety (R25) | [quote_context.py](../weflow/wechat/quote_context.py) (`split_quote_envelope`) | R25 AST-identical function match to Grass `agent/quote_envelope.py`. Adds implicit assistant quote detection, multiline preview bounds (`>=12px`), and `FORBIDDEN_DESKTOP_KEYS` (`Escape`). |
| Restart catch-up overlap & batching (R25) | [catchup.py](../weflow/wechat/catchup.py) (`has_meaningful_digest_overlap`) | R25 AST-identical function match to Grass `agent/catchup_overlap.py`. Adds `1800s` freshness gate, SQLite `catchup_seen_events`, echo/chitchat/notice silence, and max-1 aggregated reply per batch. |
| Dual transport-vs-payload truth & stage latency (R25) | [dual_ledger.py](../weflow/agentops/dual_ledger.py) (`is_tool_result_ok`) | R25 AST-identical function match to Grass `agent/tool_status.py`. Adds `DualStageLatencyLedger` separating transport status from inner payload status across 6 latency stages. |
| Deterministic RSI lesson memory keys (R25) | [lesson_keys.py](../weflow/rsi/lesson_keys.py) (`build_rsi_lesson_memory_key`) | R25 AST-identical function match to Grass `reporting/rsi_lessons.py`. Keys sanitized operational lessons by category and content hash. |
| Claim-vs-Code honesty gate | [claim_gate.py](../weflow/egm/claim_gate.py) | Portable zero-LLM policy. Blocks present-tense live claims on `planned` or `disabled` capabilities before sending drafts. |
| Admission, dispatch, review and follow-up | [team_service.py](../weflow/orchestration/team_service.py), [team_workflow.py](../weflow/orchestration/team_workflow.py) | Local workflow. Forge's remote scheduler, signed approval service and private connectors remain separate. |
| Memory and improvements | [memory](../weflow/memory), [RSI](../weflow/rsi), [tool selection](../weflow/orchestration/context_cache.py) | Library components. A suggestion requires a separate review before it can change policy. The sample never promotes it. |

Read [Engineering Trade-Offs and Production Postmortems](TRADEOFFS.md) for the incidents behind these guards (including the 418px scrollback gap, desktop `Escape` hazard, Claim-vs-Code gate, and `<50ms` SQLite vs `10.89s` live UI read path). Read [Live Adapters](LIVE-ADAPTERS.md) and run [live_adapter_contract.py](../examples/live_adapter_contract.py) for the offline transport + scoped Forge worker contract.

## What changed after the first capture?

The health image below the README's walkthrough predates these changes. In the later deployment, the gateway also has to tell a new question from a copy of its own answer. Otherwise two agents can keep each other busy after the team has stopped talking.

```mermaid
flowchart TD
  A[Read a group message] --> B{Recent send in this room?}
  B -->|Body matches before the quoted tail| C[Hold as a possible echo]
  B -->|New words| D{Allowed sender and addressee?}
  D -->|No| E[No work]
  D -->|Yes| F[Record an incoming case]
  F --> G[Review and match the reply receipt]
  G --> H[Record the outbound signature]
  H -. next observation .-> B
```

The [echo gate](ECHO.md) runs in the local team service after matched sends. In one test we feed the reply back under a new ID with a trailing quote. No second case appears. An exact human repetition or a shared long prefix can also trigger the hold. Inspect the original source before deciding. A crash between the receipt and signature writes can leave this guard incomplete. Repeat the matching receipt to repair the index.

The [Linux desktop checks](../weflow/wechat/desktop_checks.py) consume recorded observations. They compare numeric X11 window IDs, detect a possible modal from seven- or eight-column listings, reacquire a unique target and require at least 12 visible pixels. Verify the selected quote again after the layout shifts. A different window, changed draft or unknown observation means hold. No mouse event is generated. [Negative tests](../tests/test_desktop_checks.py) include a target reduced to 11 pixels.

An optional [MCP response reader](MCP-EVENTS.md) reassembles a finite UTF-8 event stream before parsing JSON. It checks the response ID even when the transport succeeds. The desktop checks and stream reader are separate adapter interfaces, not calls to production services.

## Reading the two screens

The [Linux screenshot](figures/linux-team.jpg) was captured from an isolated process running the team viewer with sample records. The [Grass excerpt](figures/grass-health.jpg) used aggregate counters and booleans from two read-only status endpoints. The original cards were rendered separately with an added date and privacy caption. Missing fields and unrelated static labels were omitted. The two reads were not atomic. They establish neither per-job outcomes nor an uptime measurement.

### Keep the edges explicit

A deployment that uses a live account needs authenticated sender IDs, a room-to-project registry, a reviewed work issuer, a worker status source, trusted artifact storage, an exact destination check and a receipt lookup. Keep each integration disabled until its owner has tested it against a sandbox. The Linux bundle performs no desktop control and grants no remote execution capability.
