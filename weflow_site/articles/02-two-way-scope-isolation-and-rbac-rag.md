---
title: Scope before score in RBAC hybrid recall
slug: 02-two-way-scope-isolation-and-rbac-rag
chapter: 02
diagram: 02-grass-forge-powercontext-dataflow
panel_slug: ch02
---

# Scope before score in RBAC hybrid recall

A client asks a question that matches an internal price sheet and a public guide. A retrieval system must exclude the price sheet. It can still miss the public answer if the search engine limits the match list too early.

{{FIGURE:ch02}}

## Where the two retrieval paths apply access rules

`HybridRAGStore.retrieve()` in `weflow/rag/engine.py` rejects unknown roles. It builds a set of IDs by role and optional project, then computes vector similarity only for those rows. A separate FTS5 query takes up to 40 matches across the entire index. Only matches in the authorized set enter the lexical ranking. The score combines SQLite BM25 with a token-overlap bonus.

In a local lexical-only example, 39 internal rows and one public row shared one search term. The client received the public row. With 40 internal rows inserted before that row, the client received `no_authorized_chunks_matched`. The FTS query has no explicit ordering, so the exact rows can vary. The example shows how an allowed result can disappear without exposing a private record.

`WeFlowRBACHybridRAG.retrieve()` in `weflow/rag/rbac_hybrid_rag.py` instead applies the domain condition in the FTS query before its limit. An unknown role defaults to `public_client`. Both paths are distinct from the isolated workspace checks in `PowerContextEngine._resolve_scopes`.

The browser lab filters sample rows and approximates lexical scores with token overlap. Use the Python implementation to investigate SQLite ranking or the 40-match limit.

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

The gate checks the best score for each signal across eligible candidates. Here the best cosine is 0.72 and the best lexical score is 5.20. With vectors active, the gate abstains when both fall below the defaults of 0.64 and 4.5. With vectors disabled the lexical floor is 0.35. An empty candidate set also triggers abstention.

## Guardrail checks and provenance locking (`DEFAULT_RULES`)

Even after retrieval selects eligible chunks, `validate_output` (`weflow/rag/rbac_hybrid_rag.py`) applies zero-token post-checks on `public_client` outputs:
- Infrastructure strings such as `127.0.0.1:8080`, `/etc/secrets/token`, or credentials like `sk-test1234567890ab` trigger `REDACT` (`[REDACTED]`).
- Exaggerated marketing claims trigger `BLOCK`.
- Numeric currency strings are compared against cited evidence chunks (`HC_UNGROUNDED_NUMBER`).

And during ingestion, `fact_key` enforces monotonic provenance: attempting to overwrite a `user_fact` (`rank = 3`) with an `ai_candidate` (`rank = 1`) returns `{"inserted": 0, "rejected_provenance": True}`.

{{NOTES_BRIDGE}}

## Honest evidence and verification boundary

| Aspect | Verified Local Check | Unverified Boundary |
| :--- | :--- | :--- |
| RBAC role isolation & provenance lock | `tests/test_weflow_v44_phase_f.py` + `tests/test_v600_power_context.py` | Adversarial SQL/prompt injection inside uploaded binary PDFs |
| RRF + `0.64`/`4.5` vs `0.35` abstention | `HybridRAGStore.retrieve` (`weflow/rag/engine.py`) + Node engine tests | Retrieval recall/MRR on unseen external financial corpora |

[<- Previous: Chapter 01](01-decoupled-harness-topology.html) · [Try the cost sheet search →](lab/index.html?stage=search#stage-switcher) · [Continue to Chapter 03 ->](03-lossless-context-ledger-and-compaction.html)
