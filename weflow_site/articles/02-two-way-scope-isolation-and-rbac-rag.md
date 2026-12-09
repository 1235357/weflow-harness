---
title: Scope before score in RBAC hybrid recall
slug: 02-two-way-scope-isolation-and-rbac-rag
chapter: 02
diagram: 02-grass-forge-powercontext-dataflow
panel_slug: ch02
---

# Scope before score in RBAC hybrid recall

A cosine similarity score of `0.81` between a customer query and an internal pricing note proves geometric closeness, not authorization or factual support. When `WeFlowRBACHybridRAG` indexes both public catalogs and internal cost tiers in one SQLite store, running `MATCH` or dense vector comparison across the full table risks leaking restricted rows whenever a high-scoring private chunk slips through.

**Learning goal.** *Discrimination model:* given a `(caller_role, scope_id, provenance, query)` request, determine which domains are permitted, whether lower provenance overwrites are rejected (`user_fact > verified_system > ai_candidate`), and whether top retrieval scores trigger abstention. *Connection model:* predict how shifting between vector-active and lexical-only modes or swapping a caller role changes candidate eligibility before ranking ever starts.

{{FIGURE:ch02}}

## Two-way scope isolation vs RBAC role domain filtering

`WeFlow-Harness` separates two distinct authorization layers that beginners frequently confuse:

1. **`WeFlowRBACHybridRAG` (`weflow/rag/rbac_hybrid_rag.py`) & `HybridRAGStore` (`weflow/rag/engine.py`)**: Map normalized caller roles (`client`, `welcoming`, `sales`, `dev`) onto allowed storage domains (`public_client`, `welcoming_showcase`, `private_company`, `internal_dev`). Filtering happens in the SQL `WHERE domain IN (...)` clause **before** `bm25(chunks_fts)` ranking runs. Any unrecognized caller role fails closed in `HybridRAGStore.retrieve()`.
2. **`PowerContextEngine._resolve_scopes` (`weflow/power_context/engine.py`)**: Enforces symmetric two-way isolation on named scopes registered with `enterprise_access: false, isolated: true`. Enterprise callers with omitted or `org:*` scope strip isolated personal scopes fail-closed; conversely, an isolated personal caller scope strips enterprise scopes so private notes cannot pollute organizational briefings.

Crucially, [Anyscale's RAG pipeline documentation](https://docs.anyscale.com/rag) emphasizes separating retrieval ranking from application-level correctness guarantees: filtering candidate scope precedes score ordering.

## Worked hybrid scoring and dual-floor calculation

In `HybridRAGStore.retrieve()` (`weflow/rag/engine.py`), eligible chunks are scored across two signals and merged via **Reciprocal Rank Fusion (RRF)** (`k = 60`), then weighted by Toonflow provenance rank (`ai_candidate=1`, `verified_system=2`, `user_fact=3`):

```text
rrf(chunk)   = 1 / (60 + rank_bm25) + 1 / (60 + rank_vec)
final_score  = rrf(chunk) * (1 + 0.04 * provenance_rank)
```

Work an explicit synthetic comparison on two eligible `public_client` chunks for query `"cold chain SLA"`:

| Quantity | Chunk A (`user_fact`, rank 3) | Chunk B (`ai_candidate`, rank 1) |
| :--- | :--- | :--- |
| BM25 rank (`rank_bm25`) / score | Rank `2` (`bm25 = 5.10`) | Rank `1` (`bm25 = 5.20`) |
| Dense cosine rank (`rank_vec`) / `cos` | Rank `1` (`cos = 0.72`) | Rank `2` (`cos = 0.59`) |
| Base RRF (`1/(60+r1) + 1/(60+r2)`) | `1/62 + 1/61 = 0.01613 + 0.01639 = 0.03252` | `1/61 + 1/62 = 0.01639 + 0.01613 = 0.03252` |
| Provenance multiplier (`1 + 0.04*rank`) | `1 + 0.12 = 1.12` | `1 + 0.04 = 1.04` |
| Weighted RRF score | `0.03642` (Wins Rank 1) | `0.03382` |

Both chunks beat the vector-active abstention threshold (`topVec = 0.72 >= 0.64`, `topBm25 = 5.20 >= 4.5`). Now contrast what happens if both drop below BOTH floors (`topVec = 0.51 < 0.64` **AND** `topBm25 = 3.10 < 4.5`): `HybridRAGStore.grounded_answer()` refuses to answer at `0` LLM tokens (`ABSTAIN`), and in lexical-only mode (`vectors off`), it abstains whenever `topBm25 < 0.35`.

## Guardrail checks and provenance locking (`DEFAULT_RULES`)

Even after retrieval selects eligible chunks, `validate_output` (`weflow/rag/rbac_hybrid_rag.py`) applies zero-token post-checks on `public_client` outputs:
- Infrastructure strings such as `127.0.0.1:8080`, `/etc/secrets/token`, or credentials like `sk-test1234567890ab` trigger `REDACT` (`[REDACTED]`).
- Exaggerated marketing claims trigger `BLOCK`.
- Numeric currency strings are compared against cited evidence chunks (`HC_UNGROUNDED_NUMBER`).

And during ingestion, `fact_key` enforces monotonic provenance: attempting to overwrite a `user_fact` (`rank = 3`) with an `ai_candidate` (`rank = 1`) returns `{"inserted": 0, "rejected_provenance": True}`.

## Contrastive pair: client role vs unknown role with an isolated scope

- **Positive Case (`caller_role="sales"`, `scope="project:showcase"`):** Permits `("public_client", "welcoming_showcase", "private_company")`; excludes `internal_dev` and any `isolated=True` personal scopes.
- **Negative Counterexample (`caller_role="guest"`, unknown role in `HybridRAGStore`):** Instead of guessing `"client"`, `HybridRAGStore.retrieve()` fails closed and raises `PermissionError` rather than silently downgrading permissions.

## Coursework synthesis: MSCS retrieval geometry and database isolation

*Author engineering synthesis (course materials do not implement `WeFlow-Harness`):*

- **CS 461 (`Large Language Models`):** L2-normalized vector dot products equal cosine similarity on unit hyperspheres, which measures directional alignment rather than calibrated truth probability; applying softmax or RRF cannot rescue missing evidence, necessitating an explicit calibrated abstention gate (`0.64` / `4.5`).
- **CS 310 (`Scalable Software Architectures`):** Enforcing `domain IN (...)` inside SQLite FTS5 SQL joins uses index predicates as an authorization perimeter before ranking computation begins.

<details class="exercise-check">
<summary>Predict before opening feedback: Vector index offline plus weak lexical overlap</summary>

<p><strong>Scenario (unseen boundary):</strong> Suppose dense vector lookup is unavailable (<code>vec_active = False</code>) on an out-of-domain client query whose best eligible chunk scores <code>top_bm25 = 0.28</code> with provenance <code>user_fact</code>.</p>

<p><strong>Before opening this feedback, predict:</strong> Does the <code>1.12</code> provenance multiplier override the lexical floor and return a grounded answer? Test your prediction interactively in the <a href="lab/index.html">WeFlow Harness Lab</a> (<code>#notebook-retrieval</code>) before revealing.</p>

<div class="exercise-answer">
<p><strong>Expected outcome:</strong> No. Provenance multiplies eligible chunk ordering inside ranking, whereas abstention inspects raw floor satisfaction (<code>top_bm25 &lt; 0.35</code> when <code>vec_active = False</code>). Because <code>0.28 &lt; 0.35</code>, the engine abstains at <code>0</code> LLM tokens and returns zero grounded claims.</p>
<p><strong>Key check:</strong> Ranking modifiers never bypass fail-closed floor gates.</p>
</div>

</details>

## Honest evidence and verification boundary

| Aspect | Verified Local Check | Unverified Boundary |
| :--- | :--- | :--- |
| RBAC role isolation & provenance lock | `tests/test_weflow_v44_phase_f.py` + `tests/test_v600_power_context.py` | Adversarial SQL/prompt injection inside uploaded binary PDFs |
| RRF + `0.64`/`4.5` vs `0.35` abstention | `HybridRAGStore.retrieve` (`weflow/rag/engine.py`) + Node engine tests | Retrieval recall/MRR on unseen external financial corpora |

[<- Previous: Chapter 01](01-decoupled-harness-topology.html) · [Try Retrieval in the Lab ->](lab/index.html#notebook-retrieval) · [Continue to Chapter 03 ->](03-lossless-context-ledger-and-compaction.html)
