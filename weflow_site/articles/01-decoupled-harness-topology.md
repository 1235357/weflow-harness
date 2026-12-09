---
title: Decouple the harness before scaling the agents
slug: 01-decoupled-harness-topology
chapter: 01
diagram: 01-spartina-org-architecture
panel_slug: ch01
archify: figures/weflow-architecture.archify.html
---

# Decouple the harness before scaling the agents

When a single desktop UI process owns messaging hooks, retrieval indexes, agent prompts, and remote LLM sockets at once, a 5-second GPU stall freezes client message capture and pulls hundreds of transitive megabytes into cold startup. `WeFlow-Harness` (`v6.3.0`, organizing `20` subpackages and `6` non-`__init__` top-level modules across `16` architectural pillars) solves this by separating a sub-megabyte Edge Client, an isolated `PowerContext` Hub, and a fail-closed MCP Control Plane.

**Learning goal.** *Discrimination model:* given an agent component, classify whether its failure domain belongs to Edge capture, stateful Hub storage, or Control-Plane governance. *Connection model:* given a cold import (`import weflow`) or primary inference stall, predict why PEP 562 lazy loading keeps startup at `0` eager submodules (`< 85` `sys.modules`) and why timeout reroutes to a hot standby without losing active session memory.

{{FIGURE:ch01}}

## Actual need, problem, and architectural response

Multi-agent assistants in real deployments fail most often at coupling seams, not inside raw transformer weights. Tightly coupling chat drivers to orchestrator state creates three compounding failures:

| Coupling Failure | Root Mechanism | Decoupled Fix in `WeFlow-Harness` |
| :--- | :--- | :--- |
| Heavy cold-start memory | Eager `__init__.py` imports pull SQLite, Pillow, and network clients at module load | PEP 562 `__getattr__` in `weflow/__init__.py` (`0` submodules imported eagerly; `< 85` total `sys.modules`) |
| UI thread stalls on inference | Synchronous model HTTP calls share the message-capture loop | Dedicated thin daemon `weflow/edge_heartbeat.py` trimmed via `SetProcessWorkingSetSize(-1, -1, -1)` |
| Single-node GPU blockage | Hardcoded single endpoint blocks all agent turns on congestion | Dual-tier gateway failover routing timeouts onto hot standby without restarting workers |

Notice the reading order borrowed from [Anyscale's scalable RAG pipelines guide](https://www.anyscale.com/blog/rag-pipelines-how-to): inspect the system boundary first before reading implementation details. In `weflow/`, the boundary between the three tiers stays narrow and explicit so swapping an upstream messaging transport (`weflow/wechat/transport_adapter.py`) never alters downstream `GrowthDistributionRegistry` persistence (`weflow/distribution/growth_registry.py`).

## Worked startup calculation: eager imports vs PEP 562

Consider a thin edge monitor (`python -S weflow/edge_heartbeat.py`) polling system health every 30 seconds:

```text
Eager package import   -> imports 20 subpackages + stdlib + PIL/sqlite3 -> ~180+ sys.modules, higher RSS
PEP 562 lazy import    -> resolves __version__ / __all__ on demand      ->  < 85 sys.modules, 0 weflow.* submodules
```

Two baseline pytest assertions (`test_v610`, `test_v620`, `test_v630`) verify this exact invariant in fresh Python subprocesses: importing `weflow` loads `0` `weflow.*` submodules and stays strictly below `85` total entries in `sys.modules`.

## Contrastive pair: stateless gateway hop vs coupled monolith

To see why tier placement is not merely organizational taste, contrast two placements of the circuit breaker (`weflow/forge_bridge/llm_failover.py`):

- **Decoupled Control Plane (Positive Design):** The Control Plane detects a primary timeout and routes to Standby `262K` while leaving Edge capture and `PowerContext` WAL storage untouched. In-flight group messages keep queuing losslessly.
- **Edge-Coupled Failover (Negative Counterexample):** Embedding primary retry loops directly inside the desktop Win32 listener blocks UI event polling during every retry backoff window, dropping user events before persistence even starts.

## Coursework synthesis: MSCS systems design foundations

*Author engineering synthesis (neither course syllabus implements `WeFlow-Harness`):*

- **CS 310 (`Scalable Software Architectures`):** Separating short-lived Edge stateless ingestion from stateful storage (`PowerContextEngine` + SQLite WAL) and GPU compute mirrors multi-tier horizontal scaling, ensuring compute backpressure never drops stateless edge heartbeats.
- **CS 381 (`Software Design Principles and Practices`):** Depending on explicit interfaces (`TransportAdapter`, `WeFlowMCPServer`) rather than concrete vendor SDKs exemplifies Dependency Inversion: higher-level orchestration policies remain stable even when transport or LLM providers rotate.

<details class="exercise-check">
<summary>Predict before opening feedback: Adding a new video MCP module at package root</summary>

<p><strong>Scenario (unseen boundary):</strong> Suppose a contributor adds <code>from weflow.multimodal.studio import MultimodalStudio</code> directly at top level inside <code>weflow/__init__.py</code> to save two lines in an example script.</p>

<p><strong>Before opening this feedback, predict:</strong> Which baseline invariant breaks immediately in a fresh subprocess running <code>import sys, weflow</code>? Open only after forming your answer; merely reading the explanation below does not establish operational mastery—verify predictions against <code>python -m pytest -q tests/test_v630_context_ledger_and_growth_engine.py</code> or inside the <a href="lab/index.html">WeFlow Harness Lab</a>.</p>

<div class="exercise-answer">
<p><strong>Expected outcome:</strong> <code>test_v610_version_and_lazy_import_footprint</code>, <code>test_v620_version_and_pep562_lazy_footprint</code>, and <code>test_v630_version_and_pep562_lazy_footprint</code> fail immediately because <code>[m for m in sys.modules if m.startswith('weflow.')]</code> increases from <code>0</code> to <code>&gt;= 2</code> (<code>weflow.multimodal</code>, <code>weflow.multimodal.studio</code>), exceeding the <code>0</code> eager submodule contract even if total <code>sys.modules</code> happened to stay near the threshold.</p>
<p><strong>Correction rule:</strong> Register new public symbols in <code>_LAZY_EXPORTS</code> inside <code>weflow/__init__.py</code> and defer module loading to <code>__getattr__</code>.</p>
</div>

</details>

## Honest evidence and verification boundary

| Claim Scope | Verified Evidence in Repository | Unverified / Out-of-Scope Boundary |
| :--- | :--- | :--- |
| Lazy import footprint (`< 85` modules, `0` `weflow.*` submodules) | Automated subprocess test in `tests/test_v630_context_ledger_and_growth_engine.py` | Third-party host Python environments with pre-loaded site-customize hooks |
| Decoupled Control Plane MCP registration (`34` tools) | `WeFlowMCPServer` unit & JSON-RPC schema tests (`11` RO / `23` RW) | Live multi-node LAN throughput under saturated 10-GPU contention |
| Explorable architecture source map | Archify `validate`/`deliver`/`check`/`browser-check` against `HEAD` (`weflow-architecture.archify.html`) | Physical mobile touchscreen gestures on the Archify canvas |

[Try this in the interactive Lab ->](lab/index.html) · [Continue to Chapter 02 ->](02-two-way-scope-isolation-and-rbac-rag.html)
