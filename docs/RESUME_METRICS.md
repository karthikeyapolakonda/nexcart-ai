# Resume Metrics — Evidence & Truthfulness Registry (Updated Iteration 2)

Every number maps directly to an actual command and saved JSON artifact. Originals are preserved for fair comparison.

| Metric | Actual result | Dataset / sample size | Test command | Evidence | Resume-safe? |
| :--- | :---: | :--- | :--- | :--- | :---: |
| Hybrid vs Keyword `Recall@5` (v2 catalog) | **`70.53% → 99.09%` (`+28.56 pp`)** *(w/ OOD gate; `100%` w/o gate)* | `110` product queries (`66` products) | `python -m evals.verify_live_after_rag` | `rag_benchmark_baseline.json` vs `rag_after_live_verification.json` | **YES** *(state `n=110`)* |
| Hybrid `R@1` / `MRR@5` uplift over `k=60` RRF | **`v2`: `95.45% → 97.27%`**, **`val_id`: `80% → 100%` (`+20 pp`)**, **`hard`: `91.7% → 100%` (`+8.3 pp`)** | `110` + `20` + `24` = `154` queries | `python -m evals.verify_live_after_rag` | `rag_after_live_verification.json` (Latest, Neon PG 18.7) | **YES** *(strongest IR engineering win!)* |
| Disjoint Out-of-Catalog (OOD) rejection | **Val: `20/20` (`TNR 100%, FPR 0%`) · Held-out: `6/6` (`TNR 100%, FPR 0%`) · ID FNR: `1/154` (`0.65%`)** | `40` disjoint val + `116` v2 + `24` hard | `python -m evals.run_retrieval_experiments` + `verify_live_after_rag` | `retrieval_experiments.json`, `rag_after_live_verification.json` | **YES** *(report `1/154` FN honestly!)* |
| Hybrid vs Keyword `semantic` slice `R@5` | **`7.14% → 100.00%`** *(baseline, no OOD gate; `1` FN w/ gate)* | `14` semantic queries | `python -m evals.run_rag_benchmark` | `rag_benchmark_baseline.json` | **YES** *(note `n=14`)* |
| Policy RAG single-CTE `p50` latency cut | **`1732.44 → 1048.82 ms` (`-39.5%`)** | `14` policy queries (warmed, remote DB) | `run_rag_benchmark` vs `policy_cte_after.json` | `policy_cte_after.json` (Latest, Local→Neon) | **YES** |
| Legacy `README.md` `60% → 100%` | `60.0% → 100.0%` | `23` cases (`20` products) | Historical `evals.run_eval` | **Superseded** by `v2` (`n=154`) | **NO — stale** |
| Live agent citation precision | **`0.750 → 1.000`** *(eliminated phantom `[P1]` on empty `[]`)* | `18` single-turn cases | `python -m evals.run_agent_v2_eval answer_eval_v2_after.json` | `answer_eval_v2.json` vs `answer_eval_v2_after.json` | **YES** |
| Claim-level citation recall *(factual lines)* | **`0.806–0.889`** *(pool cov `0.425–0.614`)* | `18` single-turn cases | `run_agent_v2_eval` | `answer_eval_v2*.json` (Latest) | **YES** *(prefer claim-level over pool coverage)* |
| Exact live catalog price accuracy | **`12/12` (`100%`)** | `18` live agent turns (both runs) | `run_agent_v2_eval` | `answer_eval_v2*.json` | **YES** |
| Multi-step 4-turn shopping workflow | **`4/4` turns passed**, `0` accidental cart mutations, `0` leaks | `4`-turn workflow + `18` single-turn | `run_agent_v2_eval` | `answer_eval_v2*.json` | **YES** |
| Live tool-selection accuracy | `18/18` (Iter 1) · `17/18` (Iter 2, `1` Neon drop) | `18` cases | `run_agent_v2_eval` | `answer_eval_v2*.json` | **YES** *(report cleanly)* |
| Automated regression test suite | **`72/72` unit/regression** + **`6/6` real Neon PG SAVEPOINT** (`78` total items) | `tests/` (6 files) | `pytest -m "not integration"` & `RUN_PG_INTEGRATION=1 pytest -m integration` | Terminal runs `2026-12-24` | **YES** |
| Vercel proxy vs Render latency overhead | **`+34 to +166 ms`** *(not the bottleneck)* | `3` samples × `3` endpoints | Inline profile script | `proxy_overhead_profile.json` | Context only |
| Render free-tier cold start | **`38.9 s`** *(warm `/health 0.9 s`)* | `1` wake-up probe | `GET /health` | Live Render (`2026-12-24`) | Operational note |
| Estimated token cost (`18` live cases) | `$0.0050–$0.0055` | `18` single-turn cases | `run_agent_v2_eval` | **Estimated** — NOT billed | Never claim as billed |
| Production user traffic | **None (portfolio demo)** | `0` real customers | N/A | N/A | **NEVER fabricate** |

## 5 Strongest Technically Defensible Resume Bullets
- Replaced uncalibrated `k=60` RRF with a **single-CTE Hybrid retrieval + bounded exact-lexical reranker** (`pgvector` HNSW + `TSVECTOR` + `pg_trgm`) after diagnosing rank-1 trigram hijacking (`0.161` work-tote beating headphones), lifting **`R@1` by `+20.0 pp`** on unseen validation (`80% → 100%`) and **`+8.3 pp`** on held-out hard queries (`91.7% → 100%`) while cutting policy RAG `p50` latency **`39.5%`** via CTE fusion.
- Calibrated a **two-signal out-of-catalog rejection gate** on a disjoint 40-query validation set (`20` ID + `20` near-domain OOD), achieving **`26/26` (`100%`) OOD rejection (`0%` FPR)** across validation and held-out sets at **`0.65%` FNR (`1/154` in-catalog)**—fixing nearest-neighbor hallucinations without test-set leakage.
- Built a **streaming agentic shopping copilot** with **9 user-scoped tools**, 256-entry TTL LRU query-embedding caching, multi-word acknowledgement fast-paths, memory summarization, model fallback, and unbuffered SSE proxied same-origin via Next.js App Router (`Vercel → Render`, `+34–166 ms` proxy overhead).
- Measured and hardened **AI grounding & safety**, recovering **citation precision from `0.75 → 1.00`** (eliminating phantom `[P1]` tags on empty searches), achieving **`12/12` exact price accuracy**, **`81–89%` claim-level citation recall**, **`4/4` multi-step workflow completion**, **`0` model/stack leaks**, and **`0` accidental cart mutations**.
- Executed a full security/ACID audit (fixing broken checkout rollback, oversell row-locking, cancel stock restore, feedback IDOR, cart stock bypass, `UserCreate` mass assignment, upload limits, and refresh-token rotation) backed by **78 automated tests** (including real PostgreSQL 18.7 SAVEPOINT integration tests), GitHub Actions CI, and a non-root `Dockerfile`.
