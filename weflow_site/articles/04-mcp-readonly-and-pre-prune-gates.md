---
title: When can a reader send a message?
slug: 04-mcp-readonly-and-pre-prune-gates
chapter: 04
diagram: 05-agent-first-mcp-readonly-and-scheduler
panel_slug: ch04
---

# When can a reader send a message?

Imagine asking for a morning briefing. The assistant needs to read last night’s updates. If its menu also offers a Send button, a mistake in the next step could turn a private draft into a message to a client.

A tool can carry a label that says it only reads data. The label helps a planner choose. The service still decides which tools to offer and which calls it will accept.

[Change the approved tools →](lab/index.html?stage=tools#stage-switcher)

{{FIGURE:ch04}}

## Which tools appear in a briefing? {#pre-early-return-tool-pruning-and-fail-closed-annotations}

The briefing needs two actions, reading the current status and searching past messages. In this version, `WEFLOW_PURE_READ_TOOLS` lists 11 of the 34 tools as read-only. The service adds a hint to their descriptions. The planner filters its menu using the approved list.

Order matters in `RoleToolPruner.prune`. A short menu usually needs no further trimming. If the function returns at that point before checking permissions, it also hands back any tools that can write. The safe order is easy to see by following a four-item menu.
```text
Step A (FIRST): If read_only_tools_only:
                  if read_only_tools is None -> return [] (fail closed!)
                  pool = [t for t in pool if is_read_only(t)]
Step B (AFTER): If len(pool) <= threshold (20): return pool
Step C (AFTER): If inventory keyword ("list tools", "available tools"): return pool
Step D (MATCH): Select CORE + matching ROLES prefixes; fallback pool[:threshold]
```

## What happens with just four tools? {#worked-pruning-trace-the-4-tool-trap-vs-the-34-tool-catalog}

Start with status, history search, trace recording and message sending. The last two can change something. Asking for a list of all tools should still give a reader only the first two.

| Order Variant | Pool Tested | Result Returned | Can the menu offer a write? |
| :--- | :--- | :--- | :--- |
| If the early return ran first | `small_pool` (`4 <= 20`) | All `4` tools (`weflow_trace_record`, `weflow_wechat_send` included) | Yes |
| Fixed (`RoleToolPruner` v6.2.0) | `small_pool` (`4 <= 20`) | `["weflow_status", "weflow_context_ledger_search"]` | No |
| Fixed (`read_only_tools=None`) | Any pool | `[]` (refuses unknown allowlist) | No |
| Fixed on `WeFlowMCPServer` (`34` tools) | `mcp_tools` (`read_only_tools_only=True`) | Strictly `11` `WEFLOW_PURE_READ_TOOLS` (`<= 20` -> returns all `11`) | No, 23 excluded |

In the full catalog, filtering first leaves 11 tools. All 11 fit under the limit of 20. When the approved list is missing, the reader gets an empty menu. Guessing which tools are safe by their names could offer a write action.

## Can the report go to this chat? {#agentreportdispatcher-and-crm-telemetry-honesty}

A scheduled report still has to reach the right conversation. The dispatcher in `weflow/orchestration/agent_report_dispatcher.py` checks the recipient before asking for a draft, then checks the reply and the origin of its data.
1. **`acl_checker(chat_id)` before synthesis**: Denied chats return `permanent_failure: True` without waking the Agent model or retrying.
2. **`is_verbatim_echo(directive, reply)`**: Normalizes punctuation/whitespace and rejects empty replies or polite thin copies around the prompt directive so no echo reaches clients.
3. **`classify_crm_telemetry(summary)`**: Detects `demo-*` / `-demo` account IDs and `blocked` endpoints (`401 UNAUTHORIZED`), scrubbing raw URLs and `Bearer` tokens while returning `production_verified: False`.

## How long should the job wait? {#contrastive-pair-finite-relative-delay-vs-invalid-bool-delay}

A five-minute delay adds 300 seconds. Python also treats `True` as a kind of integer, so accepting every positive number could turn a checkbox into a schedule. `compute_relative_run_at` rejects booleans explicitly. It also rejects nonfinite values and waits shorter than one second.

## Where the service checks permission {#coursework-synthesis-mscs-fail-closed-contracts-agent-safety}

The menu tells us what the assistant can choose. A caller could also send a `tools/call` request directly to the server. The server must check that request separately. A test of the menu alone cannot establish what a direct caller may execute.

{{NOTES_BRIDGE}}

## What the tests cover {#honest-evidence-and-verification-boundary}

| Aspect | Where to look | What remains open |
| :--- | :--- | :--- |
| `34` MCP tools (`11` RO / `23` other) & input immutability | `tests/test_v620_agent_first_mcp_scheduler.py` & `test_v630` | External closed-source LLM clients respecting `readOnlyHint` hints unassisted |
| Pre-early-return pruner & `is_verbatim_echo` + CRM scrubber | Unit tests in `test_v620_agent_first_mcp_scheduler.py` | Live third-party webhook retries on external enterprise CRM servers |
