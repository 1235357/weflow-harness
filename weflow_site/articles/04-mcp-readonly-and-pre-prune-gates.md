---
title: Annotations are not enforcement in MCP governance
slug: 04-mcp-readonly-and-pre-prune-gates
chapter: 04
diagram: 05-agent-first-mcp-readonly-and-scheduler
panel_slug: ch04
---

# Annotations are not enforcement in MCP governance

Attaching `"readOnlyHint": true` to a JSON-RPC `tools/list` schema advises well-behaved clients, yet an agent loop with write tools left in its active tool pool can still schedule messages or mutate state during a read-only synthesis pass. Worse, a real early-return defect occurs whenever a pruner returns the entire small pool (`len <= 20`) or dumps inventory on keyword queries **before** stripping mutating tools.

**Learning goal.** *Discrimination model:* classify every tool in `WeFlowMCPServer`'s `34`-tool catalog (`11` `WEFLOW_PURE_READ_TOOLS` vs `23` outside the allowlist) and detect mocked/401 CRM telemetry (`demo-*`) via `classify_crm_telemetry`. *Connection model:* predict how moving read-only allowlist filtering ahead of `len <= threshold` and inventory early returns eliminates write leakage across small and full pools alike.

{{FIGURE:ch04}}

## Pre-early-return tool pruning and fail-closed `annotations`

The JSON-RPC server dispatches a direct `tools/call` independently of the pruner. A host that needs read-only execution must also restrict dispatch. Two mechanisms govern tool visibility across `weflow/forge_bridge/mcp_readonly_registry.py` and `weflow/orchestration/context_cache.py`:

1. **`MCPReadOnlyAnnotationRegistry`**: Maintains an audited frozen allowlist (`WEFLOW_PURE_READ_TOOLS`, `11` tools on `WeFlowMCPServer`). `annotate_schema(name, raw)` returns a shallow copy carrying `{"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}` for audited tools and fails closed to `{"readOnlyHint": False}` for all other `23` tools without mutating raw input dictionaries.
2. **Pre-Early-Return Ordering in `RoleToolPruner.prune()`**:

```text
Step A (FIRST): If read_only_tools_only:
                  if read_only_tools is None -> return [] (fail closed!)
                  pool = [t for t in pool if is_read_only(t)]
Step B (AFTER): If len(pool) <= threshold (20): return pool
Step C (AFTER): If inventory keyword ("list tools", "available tools"): return pool
Step D (MATCH): Select CORE + matching ROLES prefixes; fallback pool[:threshold]
```

## Worked pruning trace: the 4-tool trap vs the 34-tool catalog

Consider a scheduled read-only briefing prompt `"list tools available for morning status"` run across `small_pool = ["weflow_status", "weflow_context_ledger_search", "weflow_trace_record", "weflow_wechat_send"]` (`len = 4 <= 20`, where `WEFLOW_PURE_READ_TOOLS` includes `weflow_status` and `weflow_context_ledger_search`):

| Order Variant | Pool Tested | Result Returned | Write Leak? |
| :--- | :--- | :--- | :--- |
| Old (early return before RO filter) | `small_pool` (`4 <= 20`) | All `4` tools (`weflow_trace_record`, `weflow_wechat_send` leaked!) | **Yes — critical** |
| Fixed (`RoleToolPruner` v6.2.0) | `small_pool` (`4 <= 20`) | `["weflow_status", "weflow_context_ledger_search"]` | **No — fail-closed** |
| Fixed (`read_only_tools=None`) | Any pool | `[]` (refuses unknown allowlist) | **No — fail-closed** |
| Fixed on `WeFlowMCPServer` (`34` tools) | `mcp_tools` (`read_only_tools_only=True`) | Strictly `11` `WEFLOW_PURE_READ_TOOLS` (`<= 20` -> returns all `11`) | **No — 23 excluded** |

Notice one subtle consequence across the full `34`-tool `WeFlowMCPServer` catalog when `read_only_tools_only=False`: `RoleToolPruner.ROLES` checks prefixes (`forge_`, `schedule_`, `opencode_`, `task_`), which match fewer than half of `weflow_*` names; on broad prompts that hit zero role keywords, `RoleToolPruner` safely caps the fallback to `pool[:threshold]` (`20` tools), whereas with `read_only_tools_only=True`, Step A reduces the `34`-tool catalog to `11` pure read-only tools immediately.

## `AgentReportDispatcher` and CRM telemetry honesty

`weflow/orchestration/agent_report_dispatcher.py` guards outbound scheduled synthesis through three non-skippable barriers:
1. **`acl_checker(chat_id)` before synthesis**: Denied chats return `permanent_failure: True` without waking the Agent model or retrying.
2. **`is_verbatim_echo(directive, reply)`**: Normalizes punctuation/whitespace and rejects empty replies or polite thin copies around the prompt directive so no echo reaches clients.
3. **`classify_crm_telemetry(summary)`**: Detects `demo-*` / `-demo` account IDs and `blocked` endpoints (`401 UNAUTHORIZED`), scrubbing raw URLs and `Bearer` tokens while returning `production_verified: False`.

## Contrastive pair: finite relative delay vs invalid/bool delay

- **Valid Delay (`compute_relative_run_at(delay_minutes=5, now_epoch=1765000000)`):** Computes timezone-aware ISO-8601 timestamp `+300s` in `Asia/Shanghai`.
- **Rejected Counterexamples (`delay_minutes=True`, `NaN`, `inf`, or `0.5s < 1s`):** Even though `isinstance(True, int)` is `True` in Python, explicit `isinstance(raw, bool)` and finite bounds reject booleans and sub-second durations with `ValueError`.

## Coursework synthesis: MSCS fail-closed contracts & agent safety

*Author engineering synthesis (course materials do not implement `WeFlow-Harness`):*

- **CS 381 (`Software Design Principles and Practices`):** Early-return optimizations (`if len(pool) <= threshold: return pool`) silently violate loop/filter preconditions if security filtering runs afterward. Placing authorization invariants as mandatory pre-conditions before fast paths eliminates this class of bug.
- **CS 496-9 (`Special Topics in Agent AI`):** Metadata schemas (`readOnlyHint`) inform planners, but defense-in-depth requires server/dispatcher enforcement (stripping unavailable tools, checking chat ACLs pre-synthesis, and rejecting empty/echo LLM outputs).

{{NOTES_BRIDGE}}

## Honest evidence and verification boundary

| Aspect | Verified Local Check | Unverified Boundary |
| :--- | :--- | :--- |
| `34` MCP tools (`11` RO / `23` other) & input immutability | `tests/test_v620_agent_first_mcp_scheduler.py` & `test_v630` | External closed-source LLM clients respecting `readOnlyHint` hints unassisted |
| Pre-early-return pruner & `is_verbatim_echo` + CRM scrubber | Unit tests in `test_v620_agent_first_mcp_scheduler.py` | Live third-party webhook retries on external enterprise CRM servers |

[<- Previous: Chapter 03](03-lossless-context-ledger-and-compaction.html) · [Change the approved tools →](lab/index.html?stage=tools#stage-switcher) · [Continue to Chapter 05 ->](05-atomic-quotas-killswitch-and-honest-telemetry.html)
