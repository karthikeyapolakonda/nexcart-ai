# Hybrid RAG Evaluation Report

## 1. Datasets Preserved (Fair Historical Comparison)
1. **Legacy dataset (`ecommfastapi/evals/golden_dataset.json`, `n=23`)** — preserved unmodified for historical traceability:
   - Earlier `README.md` run (20-product catalog): Keyword `Recall@5 = 60.0%`, Dense `100.0%`, Hybrid `100.0%`, local single-CTE `1555.8 ms` vs multi-query baseline `2015.9 ms` (`-22.8%`).
   - Latest Neon `ai_eval_runs` row (`5b105c46-c6b3-4913-af65-b7f7de40e01c`, `"Admin Console Live Eval"`): Keyword `Recall@5 = 93.33%` (`10.1 ms` DB), Dense `100.0%` (`11.6 ms`), Hybrid `100.0%` (`11.5 ms`), Tool Accuracy `100%` (`4/4`), Guardrail Block Rate `100%` (`4/4`), Deterministic Grounding `0.9313`.
2. **Expanded v2 dataset (`ecommfastapi/evals/golden_dataset_v2.json`, `n=134`)** — independently hand-validated against the live 66-product catalog snapshot (`evals/_catalog_snapshot.json`) and `POLICY_DOCUMENTS` (zero retriever-generated labels; every slug, price bound, stock constraint, category, and `doc_key` asserted programmatically):
   - `product_cases`: **110** (`exact_name=10`, `attribute=12`, `semantic=14`, `synonym=10`, `typo=12`, `partial_name=8`, `identifier_spec=8`, `brand_series=6`, `price_budget=10`, `multi_constraint=8`, `natural_language=8`, `ambiguous=4`)
   - `policy_cases`: **14** (`policy_qa=13`, `policy_typo=1`)
   - `dual_cases`: **4** (evaluated separately on product slug and policy `doc_key` labels)
   - `no_result_cases`: **6** (out-of-catalog items: PS5 controller, Nintendo Switch, Fender guitar, baby stroller, cat food, motor oil)
   - *Schema note:* `products` has no dedicated `sku` column; `identifier_spec` tests slugs and numeric model/spec tokens (`100W`, `256GB`, `128GB`, `100ml`, `S8 Plus`, `S4`, `8.3`, `F19 Pro+ 5G`).

## 2. Test Conditions
- **Artifact:** `ecommfastapi/evals/results/rag_benchmark_baseline.json` (`2026-12-24T13:14:44Z`)
- **Database:** Neon Serverless PostgreSQL `18.7` (`us-east-2` Ohio pooler) queried remotely from local Windows 11 ARM64 (`Python 3.12.10`, concurrency `1`, `3` warm-up queries)
- **Embeddings:** `gemini-embedding-001` (`768`-dim, L2-normalized; verified `norm_min = 1.0`, `norm_max = 1.0` across all `134` queries; single-query embed latency mean `468.39 ms`, `p50 = 453.16 ms`, `p95 = 545.96 ms`)
- **Retrieval config:** `RRF_K = 60`, `w_dense = 0.62`, `w_sparse = 0.38`, `pgvector` HNSW cosine (`m=16, ef_construction=64`), GIN `TSVECTOR` + `pg_trgm`.
- **Recall definition:** `Recall@K = |pred[:K] ∩ expected| / min(|expected|, K)` (item-level, deduplicated). `Hit@K` is binary (at least 1 expected item in top-K).

## 3. Product Retrieval Comparison (`n=110`, DB-only warmed)

| Mode | R@1 | R@3 | R@5 | Hit@5 | P@5 | MRR@5 | nDCG@5 | Zero-Result | Failure | DB p50 (ms) | DB p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Keyword (FTS + `pg_trgm`) | 71.82% | 70.76% | 70.53% | 74.55% | 0.176 | 0.732 | 0.704 | 20.91% | 0.00% | 1752.07 | 1864.67 |
| Dense (`pgvector` HNSW) | **99.09%** | **99.39%** | **100.00%** | **100.00%** | **0.278** | **0.996** | **0.996** | 0.00% | 0.00% | 1740.95 | **1850.26** |
| Hybrid RRF (Single-CTE) | 95.45% | **99.39%** | **100.00%** | **100.00%** | **0.278** | 0.976 | 0.982 | 0.00% | 0.00% | **1664.39** | 1857.22 |

### Percentage-Point Deltas (Product, `n=110`)
- **Hybrid minus Keyword:** `R@1 +23.63 pp`, `R@3 +28.63 pp`, **`R@5 +29.47 pp`**, `Hit@5 +25.45 pp`, `P@5 +10.18 pp`, `MRR +24.40 pp`, `nDCG@5 +27.75 pp`.
- **Hybrid minus Dense:** **`R@1 -3.64 pp`**, `R@3 0.00 pp`, `R@5 0.00 pp`, `Hit@5 0.00 pp`, `MRR -1.97 pp`, `nDCG@5 -1.39 pp`.

> **Honest result:** On this 66-product catalog, **Dense slightly beat Hybrid on rank-1 precision (`4` cases)**. Why? Noisy sparse/trigram matches received `w_sparse = 0.38` RRF weight and pushed a secondary item above the exact semantic top-1 hit:
> - `SE12` (`"cozy flicker-free bedside reading glow at night"`): Hybrid MRR `0.500` vs Dense `1.000`
> - `SY01` (`"noise cancelling headset for remote work"`): Hybrid MRR `0.500` vs Dense `1.000`
> - `TY07` (`"bascetbal size 7 court"`): Hybrid MRR `0.500` vs Dense `1.000`
> - `NL04` (`"looking for a sleek smart home speaker with cyan light ring"`): Hybrid MRR `0.333` vs Dense `1.000`

### Per-Category Product Breakdown (`R@5` / `MRR@5` / Keyword Zero%)

| Query Category | n | Keyword R@5 / MRR (zero%) | Dense R@5 / MRR | Hybrid R@5 / MRR |
| :--- | :---: | :---: | :---: | :---: |
| `exact_name` | 10 | 100.00% / 1.000 (0%) | 100.00% / 1.000 | 100.00% / 1.000 |
| `partial_name` | 8 | 100.00% / 1.000 (0%) | 100.00% / 1.000 | 100.00% / 1.000 |
| `brand_series` | 6 | 100.00% / 1.000 (0%) | 100.00% / 1.000 | 100.00% / 1.000 |
| `identifier_spec` | 8 | 100.00% / 0.938 (0%) | 100.00% / 1.000 | 100.00% / 1.000 |
| `attribute` | 12 | 100.00% / 0.958 (0%) | 100.00% / 1.000 | 100.00% / 1.000 |
| `price_budget` | 10 | 85.00% / 0.900 (10%) | 100.00% / 1.000 | 100.00% / 1.000 |
| `typo` | 12 | 79.17% / 0.833 (8%) | 100.00% / 1.000 | 100.00% / 0.958 |
| `ambiguous` | 4 | 68.75% / 1.000 (0%) | 100.00% / 1.000 | 100.00% / 1.000 |
| `multi_constraint` | 8 | 62.50% / 0.750 (25%) | 100.00% / 1.000 | 100.00% / 1.000 |
| `synonym` | 10 | 43.33% / 0.500 (40%) | 100.00% / 0.950 | 100.00% / 0.900 |
| `natural_language` | 8 | 31.25% / 0.312 (38%) | 100.00% / 1.000 | 100.00% / 0.917 |
| `semantic` | 14 | **7.14% / 0.071 (86%)** | 100.00% / 1.000 | 100.00% / 0.964 |

## 4. Policy RAG (`n=14`) & Dual Queries (`n=4`)

| Corpus & Mode | R@1 | R@5 | MRR@5 | nDCG@5 | Zero-Result | DB p50 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Policy Keyword | 64.29% | 60.71% | 0.643 | 0.615 | 28.57% | 1164.56 |
| Policy Dense | **100.00%** | **100.00%** | **1.000** | **1.000** | 0.00% | **1080.09** |
| Policy Hybrid *(baseline, 3 SQL queries)* | 92.86% | **100.00%** | 0.964 | 0.968 | 0.00% | 1732.44 |

- **Dual Product + Policy (`n=4`, `both_hit_5`):** Keyword `50.0%`, Dense `100.0%`, Hybrid `100.0%`.
- **Audit fix applied:** Converted `hybrid_search_policies` to a single-CTE `FULL OUTER JOIN` in `app/ai/retriever.py` to remove the extra cloud DB roundtrip (`1732.44 ms` vs `1080.09 ms` baseline).

## 5. Out-of-Catalog / No-Result Analysis (`n=6`)
| Mode | Returned 0 results | Avg Top Vector Score | Max Top Vector Score |
| :--- | :---: | :---: | :---: |
| Keyword | **6 / 6 (100%)** | N/A | N/A |
| Dense | **0 / 6 (0%)** | `0.5659` | `0.6124` |
| Hybrid | **0 / 6 (0%)** | `0.5659` | `0.6124` |

Every out-of-catalog query had `fts_score = 0.0` and `vector_score <= 0.6124` (e.g., `"Nintendo Switch OLED gaming console"` → `novaphone-x-oled` at `0.6124`). Because vector search returns nearest neighbors without a similarity floor, **`Smart Search` returns unrelated products for out-of-catalog queries**—whereas in live chat (`A07`), the LLM still correctly refused to claim NexCart carries PS5/Switch. **Recommended improvement:** Add a calibrated similarity floor (e.g., `vector_score >= 0.62` when `fts_score == 0`) validated against in-catalog minimum scores.

## 6. Full Retrieval Pipeline Latency (`n=6`, live `embed_query` + DB + RRF + ORM)
| Mode | Mean (ms) | p50 (ms) | p95 (ms) | Serial Throughput (QPS) |
| :--- | :---: | :---: | :---: | :---: |
| Keyword | 1664.51 | 1639.11 | 1801.12 | 0.601 |
| Dense | 2308.92 | 2238.38 | 2545.23 | 0.433 |
| Hybrid | 2155.26 | 2146.28 | 2262.86 | 0.464 |

*(Measured remotely from India to Neon `us-east-2` Ohio; database execution alone is ~10–12 ms on `cle1`/Render co-located regions. See [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).)*

## 7. Embedding & Indexing Checks
- Real Neon Postgres integration test (`test_pgvector_index_consistency_and_incremental_reindex_skip`) verified:
  - `66/66` (`100.0%`) product coverage, `13` policy chunks
  - `0` embeddings with dimension ≠ `768`
  - Incremental `reindex_all(force=False)` returns `products_embedded = 0`, `products_skipped = 66`, `policies_embedded = 0`, `policies_skipped = 13`
- Audit fix added stale `knowledge_chunks` pruning when policy hashes change, plus embedding dimension validation in `app/ai/llm.py`.

## 8. Statistical Limitations
- Small catalog (`66` products, `13` policy chunks) makes `R@5` easy to saturate (`100%`) for Dense and Hybrid. Real differentiation appears on `R@1`, `MRR`, `nDCG@5`, per-category slices, and out-of-catalog rejection.
- Single annotator labels (authored from catalog snapshot, independent of retriever). Multi-annotator graded relevance (0–3) and 1,000+ products would be required for production IR claims.
- Free-tier embedding API quota is **100 requests/minute** (`429 RESOURCE_EXHAUSTED` observed during initial unbatched run); benchmark script now batches 16 queries/call with local caching.

## 9. Reproduce
```powershell
cd ecommfastapi
python -m evals.run_rag_benchmark --out rag_benchmark_baseline.json --pipeline-sample 6
```
