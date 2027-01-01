---
title: Who can find the cost sheet?
slug: 02-two-way-scope-isolation-and-rbac-rag
chapter: 02
diagram: 02-grass-forge-powercontext-dataflow
panel_slug: ch02
---

# Who can find the cost sheet?

A client and a salesperson type the same three words into the same search box. Only the salesperson finds the cost sheet. The client can read the product guide, but the company keeps its costs private.

Now imagine the client can open that guide directly and still gets an empty search result. We need to find out which records the search saw before it decided what to show.

[Try the cost sheet search →](lab/index.html?stage=search#stage-switcher)

{{FIGURE:ch02}}

## Which records enter the search? {#where-the-two-retrieval-paths-apply-access-rules}

In the Python search, a record has an ID. Think of two lists of IDs. The first contains the records a client can read in this project. The second contains the matches for the words they typed. A record has to appear on both lists to get a keyword score.

In `weflow/rag/engine.py`, `HybridRAGStore.retrieve` rejects unknown roles. Both searches use the same permitted domains and optional project. SQLite sorts eligible keyword matches by BM25, breaks ties by chunk ID and keeps up to 40. The engine adds a word overlap score to those candidates before it combines the two rankings.

At revision `a69aff7`, 40 private memos could fill the entire keyword batch before the access check. A customer then missed a public notice that contained the exact search word. That query left the order unspecified. Run `python3 -I -B -S examples/notice_cutoff.py` on the revised branch. In the last example, both public records should appear. A check for any result would miss the loss of one of them.

The index still counts word frequencies across projects. The new query can examine more matches before it picks 40. Measure latency on your own collection.

Compare `WeFlowRBACHybridRAG.retrieve` in `weflow/rag/rbac_hybrid_rag.py`. It puts the domain condition inside the database query, before the limit. An unknown role gets the public client view. To reproduce a report, record which of these two functions ran.

The browser lab filters sample rows and approximates lexical scores with token overlap. Use the Python implementation to investigate SQLite ranking or the 40-match limit.

## How two rankings become one {#worked-hybrid-scoring-and-dual-floor-calculation}

One passage uses the exact words in the question. Another uses different words to express the same idea. A keyword search can put the first passage ahead while a vector search prefers the second. Reciprocal rank fusion (RRF) gives each passage credit for its position in each list. WeFlow then gives more weight to facts that came from the user.

```text
rrf(chunk)   = 1 / (60 + rank_bm25) + 1 / (60 + rank_vec)
final_score  = rrf(chunk) * (1 + 0.04 * provenance_rank)
```

Here the two passages trade first and second place. Their base scores tie. The source of each passage breaks the tie.

| Quantity | Chunk A (`user_fact`, rank 3) | Chunk B (`ai_candidate`, rank 1) |
| :--- | :--- | :--- |
| BM25 rank (`rank_bm25`) / score | Rank `2` (`bm25 = 5.10`) | Rank `1` (`bm25 = 5.20`) |
| Dense cosine rank (`rank_vec`) / `cos` | Rank `1` (`cos = 0.72`) | Rank `2` (`cos = 0.59`) |
| Base RRF (`1/(60+r1) + 1/(60+r2)`) | `1/62 + 1/61 = 0.01613 + 0.01639 = 0.03252` | `1/61 + 1/62 = 0.01639 + 0.01613 = 0.03252` |
| Provenance multiplier (`1 + 0.04*rank`) | `1 + 0.12 = 1.12` | `1 + 0.04 = 1.04` |
| Weighted RRF score | `0.03642` (Wins Rank 1) | `0.03382` |

The gate checks the best score for each signal across eligible candidates. Here the best cosine is 0.72 and the best lexical score is 5.20. With vectors active, the gate abstains when both fall below the defaults of 0.64 and 4.5. With vectors disabled the lexical floor is 0.35. An empty candidate set also triggers abstention.

## What happens to a claim without a source? {#guardrail-checks-and-provenance-locking-default-rules}

The fact that a customer may read a passage leaves another question. Does the passage support the price in the answer? The output checks in `weflow/rag/rbac_hybrid_rag.py` look for the following problems before a reply goes out.
- Infrastructure strings such as `127.0.0.1:8080`, `/etc/secrets/token`, or credentials like `sk-test1234567890ab` trigger `REDACT` (`[REDACTED]`).
- Exaggerated marketing claims trigger `BLOCK`.
- Numeric currency strings are compared against cited evidence chunks (`HC_UNGROUNDED_NUMBER`).

A similar check protects a stored fact. Suppose a user supplied the delivery date and a model later guessed a different one. For the same `fact_key`, the user’s record has rank 3 and the suggestion has rank 1. The lower rank prevents the suggestion from overwriting the date.

{{NOTES_BRIDGE}}

## What the tests cover {#honest-evidence-and-verification-boundary}

| Aspect | Where to look | What remains open |
| :--- | :--- | :--- |
| RBAC role isolation & provenance lock | `tests/test_weflow_v44_phase_f.py` + `tests/test_v600_power_context.py` | Adversarial SQL/prompt injection inside uploaded binary PDFs |
| RRF + `0.64`/`4.5` vs `0.35` abstention | `HybridRAGStore.retrieve` (`weflow/rag/engine.py`) + Node engine tests | Retrieval recall/MRR on unseen external financial corpora |
