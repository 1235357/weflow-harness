---
title: Dispatch is not delivery in growth automation
slug: 05-atomic-quotas-killswitch-and-honest-telemetry
chapter: 05
diagram: 06-spartina-ecosystem-and-growth-engine-v630
panel_slug: ch05
archify: figures/growth-dispatch.archify.html
---

# Dispatch is not delivery in growth automation

Under concurrent worker threads, a naive read-then-increment quota check lets three threads read `used = 1 < 2` together and publish twice over a daily safety limit. Meanwhile, retrying a timed-out HTTP request when the remote platform actually created the post spawns duplicate public broadcasts, and reporting missing impression counts as `0` hides dead telemetry behind plausible-looking zeros.

**Learning goal.** *Discrimination model:* separate `GrowthDistributionRegistry`'s three independent layers — per-`(project, platform)` readiness states (`DOCUMENTED`..`PRODUCTION_READY`), pre-dispatch guards (`EMERGENCY_STOP`, `approved`, `BEGIN IMMEDIATE` quota), and per-job states (`SCHEDULED`, `PUBLISHED`, `AMBIGUOUS_MANUAL_CHECK`). *Connection model:* predict concurrent race serialization outcomes (`5` workers vs `limit=2`) and timeout state transitions with empty vs populated remote post IDs.

{{FIGURE:ch05}}

## Why three state layers cannot be collapsed into one linear chain

Conflating platform readiness, kill-switch gates, and job execution hides bugs:
1. **Capability Readiness FSM (`growth_platform_readiness`)**: Tracks (`DOCUMENTED -> AUTHORIZED -> TESTED -> PUBLIC_VERIFIED -> PRODUCTION_READY`) across `16` default platforms (`DEFAULT_GROWTH_PLATFORMS` in `weflow/distribution/growth_registry.py`). Staging a platform in `DOCUMENTED` or `TESTED` fails closed (`PermissionError`) inside `schedule_or_fail_closed()`.
2. **Pre-Dispatch Guards (`growth_control_flags` + `growth_daily_quotas`)**: Checks global `EMERGENCY_STOP` flag, explicit `approved=True`, and `BEGIN IMMEDIATE` atomic SQLite daily quota reservation.
3. **Job Outcome Lifecycle (`growth_jobs`)**: Tracks (`PENDING_APPROVAL -> SCHEDULED -> PUBLISHED | AMBIGUOUS_MANUAL_CHECK | FAILED | DEAD_LETTER`) plus pure read-only reporting (`generate_daily_report()`).

## Worked concurrent race calculation (`BEGIN IMMEDIATE`)

Suppose `5` parallel workers invoke `reserve_daily_quota("acc1", "33", day, limit=2)` simultaneously (`ThreadPoolExecutor(max_workers=5)` verified in `tests/test_v630`):

```text
Naive READ-then-UPDATE : Workers 1..5 read used=0 < 2 -> all 5 write used=1..5 (OVERSUBSCRIBED!)
SQLite BEGIN IMMEDIATE : Exclusive write lock acquired serially:
                         Worker A commits used=1 (True) -> Worker B commits used=2 (True)
                         Workers C, D, E read used=2 >= limit=2 -> ROLLBACK -> return False
```

And look at timeout recovery in `reconcile_ambiguous_timeout(project_id, job_id, remote_post_id)`:
- If `remote_post_id` is non-empty, `status` promotes cleanly to `"PUBLISHED"`.
- If `remote_post_id == ""` (HTTP timeout before receiving a post ID), the post *may* have already been accepted remotely — transitioning to `"AMBIGUOUS_MANUAL_CHECK"` forbids blind automatic retry until a human operator confirms.

## Contrastive pair (`学习观` Ch.32–33): unavailable metrics vs zero metrics

- **Honest Null Aggregation (`generate_daily_report` with `impressions=None`):** `vals = [j[col] for j in jobs if j.get(col) is not None]`. Because `vals` is empty, `metrics["impressions"]` returns literal `"N/A"`.
- **Dishonest Zero Coercion (Counterexample):** Coercing `None` to `0` misleads reviewers into diagnosing `"zero audience reach"` when the platform read API actually timed out or lacked analytics scope.

## Coursework synthesis: MSCS transactions and idempotency

*Author engineering synthesis (course materials do not implement `WeFlow-Harness`):*

- **CS 310 (`Scalable Software Architectures`):** Write-ahead serializable transactions (`BEGIN IMMEDIATE`) eliminate check-then-act TOCTOU races without distributed consensus overhead on single-node state stores; flagging ambiguous remote timeouts mirrors payment/publish idempotency best practices where blind retries create duplicate external side effects.

<details class="exercise-check">
<summary>Predict before opening feedback: Platform TESTED while EMERGENCY_STOP is disabled</summary>

<p><strong>Scenario (unseen boundary):</strong> Platform <code>"38"</code> is promoted to <code>TESTED</code> for <code>project="proj-a"</code>, global <code>EMERGENCY_STOP = False</code>, daily quota has <code>0 / 5</code> used, and the caller passes <code>approved=True</code>.</p>

<p><strong>Before opening this feedback, predict:</strong> Does <code>schedule_or_fail_closed</code> reserve quota slot <code>1 / 5</code>, or reject before touching quotas? Verify in the <a href="lab/index.html#notebook-growth">Lab Growth Simulator</a> before opening.</p>

<div class="exercise-answer">
<p><strong>Expected outcome:</strong> It rejects with <code>PermissionError</code> requiring <code>PRODUCTION_READY</code> <strong>before</strong> reserving daily quota (slot remains <code>0 / 5</code>). Checking <code>EMERGENCY_STOP</code> and <code>PRODUCTION_READY</code> before calling <code>reserve_daily_quota</code> prevents failed preflight calls from burning real daily send budgets.</p>
</div>

</details>

## Honest evidence and verification boundary

| Aspect | Verified Local Check | Unverified Boundary |
| :--- | :--- | :--- |
| 5-thread `BEGIN IMMEDIATE` quota atomicity & `"N/A"` report | `test_growth_registry_atomic_quota_kill_switch_and_honest_na` (`tests/test_v630`) | Multi-host distributed DB lock contention beyond single SQLite WAL file |
| Readiness FSM + Kill-Switch + Ambiguous Reconciliation | Verified Python unit tests + interactive [growth-dispatch.archify.html](figures/growth-dispatch.archify.html) | Live OAuth rate limits across external social platform APIs |

[<- Previous: Chapter 04](04-mcp-readonly-and-pre-prune-gates.html) · [Simulate Quotas in Lab ->](lab/index.html#notebook-growth) · [Continue to Chapter 06 ->](06-zero-token-gates-egm-and-ci-verification.html)
