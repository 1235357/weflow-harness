---
title: Did the post go through?
slug: 05-atomic-quotas-killswitch-and-honest-telemetry
chapter: 05
diagram: 06-spartina-ecosystem-and-growth-engine-v630
panel_slug: ch05
archify: figures/growth-dispatch.archify.html
---

# Did the post go through?

A teammate schedules a post. The request goes out, the clock runs down and no receipt comes back. Perhaps the platform never saw the request. Perhaps it published the post and the reply got lost.

A second attempt could publish the same announcement twice. Before anyone tries again, the team needs to know what the local scheduler recorded and what the destination can confirm.

[Try a post with no receipt →](lab/index.html?stage=send#stage-switcher)

{{FIGURE:ch05}}

## What did the scheduler record? {#why-three-state-layers-cannot-be-collapsed-into-one-linear-chain}

Follow one announcement from approval to the record a teammate sees.
1. The registry stores a readiness label for each project and platform. It has 16 default platform records. The setter accepts any recognized state, so the five labels describe a suggested progression.
2. Scheduling checks the emergency flag, requires `PRODUCTION_READY` and `approved=True`, then reserves quota. The flag blocks new scheduling attempts that observe it.
3. A successful call inserts a local `SCHEDULED` row. Reconciliation stores a caller-supplied ID as `PUBLISHED` or marks a missing ID as `AMBIGUOUS_MANUAL_CHECK`. The registry makes no remote publishing or verification request.

## Five workers compete for two slots {#worked-concurrent-race-calculation-begin-immediate}

Suppose five workers try to reserve the last two slots for an account. If every worker reads the same counter before any of them changes it, all five could decide to go ahead.

The registry uses SQLite’s `BEGIN IMMEDIATE` to take turns writing to the same database. The first worker reads zero and reserves a slot. The second reads one and reserves the other. Each remaining worker reads two and stops. Which two win can vary.

| Step | Reservations in the database | What the team knows |
| --- | --- | --- |
| Before the first worker | 0 | Two slots are free. |
| After two successful reservations | 2 | The daily limit is full. |
| After a request times out | 2 in this example | The counter alone cannot tell us what appeared on the platform. |

After a timeout, a teammate can check the destination for the post. If they pass its ID to `reconcile_ambiguous_timeout`, the registry records `PUBLISHED`. With no ID it records `AMBIGUOUS_MANUAL_CHECK`. The registry accepts the supplied information. It never contacts the platform to confirm the ID itself.

## How many people saw the post? {#contrastive-pair-unavailable-metrics-vs-zero-metrics}

A zero tells a colleague that the measurement came back and nobody saw the post. If the platform never returned a count, `generate_daily_report` shows `N/A` when all values are missing. The next call should go to the person who can check the data connection before the team rewrites the announcement.

## Which decision can the database protect? {#coursework-synthesis-mscs-transactions-and-idempotency}

A database transaction can decide which worker gets the last slot. The platform decides whether a post appears. If the reply disappears, the team needs evidence from that second system before it can decide whether to try again.

{{NOTES_BRIDGE}}

## What the tests cover {#honest-evidence-and-verification-boundary}

| Aspect | Where to look | What remains open |
| :--- | :--- | :--- |
| 5-thread `BEGIN IMMEDIATE` quota atomicity & `"N/A"` report | `test_growth_registry_atomic_quota_kill_switch_and_honest_na` (`tests/test_v630`) | Multi-host distributed DB lock contention beyond single SQLite WAL file |
| Readiness FSM + Kill-Switch + Ambiguous Reconciliation | Verified Python unit tests + interactive [growth-dispatch.archify.html](figures/growth-dispatch.archify.html) | Live OAuth rate limits across external social platform APIs |
