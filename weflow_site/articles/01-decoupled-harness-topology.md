---
title: Decouple the harness before scaling the agents
slug: 01-decoupled-harness-topology
chapter: 01
diagram: 01-spartina-org-architecture
panel_slug: ch01
archify: figures/weflow-architecture.archify.html
---

# Decouple the harness before scaling the agents

A Windows heartbeat can keep reporting process health while a model request fails. The two operations have different dependencies. The heartbeat polls the host, the hub stores context and the router selects an inference endpoint. Keeping them separate lets us test each failure in isolation.

{{FIGURE:ch01}}

## What does a cold import load?

The package exposes modules lazily through PEP 562. In a fresh process, `tests/test_site_build_and_contracts.py` checks that importing `weflow` loads zero `weflow.*` submodules and that the entire interpreter has fewer than 85 module entries. A host that preloads packages can change that second count.

The Windows heartbeat can request a working-set trim. A module count cannot predict its memory use. Measure the process working set and private bytes separately.

## What happens when the first model fails?

In `weflow/forge_bridge/llm_failover.py`, the router skips a candidate if the prompt exceeds its context window or its circuit breaker is open. If a call raises an exception, the router records the failure and tries the next eligible candidate. If none succeeds, it raises `RuntimeError`.

For example, a 400,000-token prompt exceeds a 262,144-token window. A second candidate with a 1,048,576-token window can accept it. Change only the second window to 32,768 tokens and both candidates are skipped. The routing tests in `tests/test_weflow_v4_e2e.py` use injected callers. Live availability, latency and message delivery require separate measurements.

{{NOTES_BRIDGE}}

[Switch chats →](lab/index.html?stage=chats#stage-switcher) · [Continue to Chapter 02 ->](02-two-way-scope-isolation-and-rbac-rag.html)
