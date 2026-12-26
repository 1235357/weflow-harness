---
title: Why a running service can miss a message
slug: 01-decoupled-harness-topology
chapter: 01
diagram: 01-spartina-org-architecture
panel_slug: ch01
archify: figures/weflow-architecture.archify.html
---

# Why a running service can miss a message

The desktop reports that WeFlow is running. A teammate asks for an update, and the chat stays quiet. The health check can see a Windows process. Answering the question also takes a working connection to a model.

Even a healthy model can have an empty answer. Switch between two chats in the sample below. The assistant can only use the notes that belong to the conversation it receives.

[Switch chats →](lab/index.html?stage=chats#stage-switcher)

{{FIGURE:ch01}}

## What loads at startup? {#what-does-a-cold-import-load}

The package exposes modules lazily through PEP 562. In a fresh process, `tests/test_site_build_and_contracts.py` checks that importing `weflow` loads zero `weflow.*` submodules and that the entire interpreter has fewer than 85 module entries. A host that preloads packages can change that second count.

The Windows heartbeat can request a working-set trim. A module count cannot predict its memory use. Measure the process working set and private bytes separately.

## When does a second model take over? {#what-happens-when-the-first-model-fails}

In `weflow/forge_bridge/llm_failover.py`, the router skips a candidate if the prompt exceeds its context window or its circuit breaker is open. If a call raises an exception, the router records the failure and tries the next eligible candidate. If none succeeds, it raises `RuntimeError`.

For example, a 400,000-token prompt exceeds a 262,144-token window. A second candidate with a 1,048,576-token window can accept it. Change only the second window to 32,768 tokens and both candidates are skipped. The routing tests in `tests/test_weflow_v4_e2e.py` use injected callers. Live availability, latency and message delivery require separate measurements.

{{NOTES_BRIDGE}}
