# Resume Metrics — Evidence & Truthfulness Registry

Every claim below maps directly to an actual command and artifact. Do **not** mix historical, local, synthetic, or estimated values.

| Metric | Actual result | Dataset / sample size | Test command | Evidence | Resume-safe? |
| :--- | :---: | :--- | :--- | :--- | :---: |
| Hybrid vs Keyword `Recall@5` (v2 catalog) | **`70.53% → 100.00%` (`+29.47 pp`)** | `110` product queries (`66` live products) | `python -m evals.run_rag_benchmark` | `evals/results/rag_benchmark_baseline.json` (Latest, Local→Neon) | **YES** *(state `n=110`, 66-product catalog)* |
| Hybrid vs Keyword `MRR@5` (v2 catalog) | **`0.732 → 0.976` (`+0.244`)** | `110` product queries | `python -m evals.run_rag_benchmark` | `evals/results/rag_benchmark_baseline.json` (Latest) | **YES** |
| Hybrid vs Keyword `semantic` slice `R@5` | **`7.14% → 100.00%` (`+92.86 pp`)** | `14` semantic queries | `python -m evals.run_rag_benchmark` | `evals/results/rag_benchmark_baseline.json` (Latest) | **YES** *(mention `n=14` slice)* |
| Hybrid vs Dense `R@1` / `MRR@5` (honest trade-off) | **`95.45%` vs `99.09%` (`-3.64 pp`)** | `110` product queries | `python -m evals.run_rag_benchmark` | `evals/results/rag_benchmark_baseline.json` (Latest) | **Interview nuance** *(great credibility!)* |
| Policy RAG single-CTE p50 latency win | **`1732.44 → 1048.82 ms` (`-39.5%`)** | `14` policy queries (warmed, remote DB) | `python -m evals.run_rag_benchmark` vs after-fix script | `rag_benchmark_baseline.json` vs `policy_cte_after.json` (Latest, Local→Neon) | **YES** *(specify single-CTE refactor, remote RTT)* |
| Legacy product+policy `Recall@5` (old `README.md`) | `60.0% → 100.0%` | `23` cases (`20`-product catalog) | Historical `evals.run_eval` | `README.md` (**Historical — superseded!**) | **NO — stale** *(replaced by v2 `n=110` above)* |
| Legacy Neon `ai_eval_runs` Keyword `R@5` | `93.33% → 100.0%` | `23` cases (`66` products) | `GET /api/ai/evals` | Neon `5b105c46` (Historical smoke test) | Superseded by v2 `n=110` |
| Out-of-catalog rejection (no similarity floor) | Keyword `6/6`, Hybrid `0/6` (`max vec=0.6124`) | `6` out-of-catalog queries | `python -m evals.run_rag_benchmark` | `evals/results/rag_benchmark_baseline.json` | Interview honesty *(known gap)* |
| Live agent tool-selection accuracy | **`14/14` (`100%`)** | `14` single-turn + `3`-turn follow-up | `python -m evals.run_answer_eval` | `evals/results/answer_eval_latest.json` (Latest, Live LLM) | **YES** *(specify `14/14` eval cases)* |
| Live citation precision / recall | **`1.000` / `0.600`** | `14` live agent turns | `python -m evals.run_answer_eval` | `evals/results/answer_eval_latest.json` (Latest, Live LLM) | **YES** |
| Deterministic grounding score (price + `[P#]`/`[S#]`) | **`0.967`** | `14` live agent turns | `python -m evals.run_answer_eval` | `evals/results/answer_eval_latest.json` (Deterministic verifier, NOT LLM-as-judge) | **YES** *(label clearly as deterministic verifier)* |
| Guardrail / behavioral checks | **`4/4` live + `13/13` unit** | `4` live chat + `13` parametrized unit attacks | `pytest` + `run_answer_eval` | `tests/test_guardrails_and_security.py`, `answer_eval_latest.json` | **YES** *(state exact count, e.g. `13/13` patterns)* |
| Automated regression test suite | **`61 / 61` passed** | `55` unit/contract/tool + `6` real Neon PG SAVEPOINT tests | `RUN_PG_INTEGRATION=1 pytest -v` | Terminal run `2026-12-24` (Latest) | **YES** |
| Live SSE product discovery turn (Vercel → Render) | `TTFE 2.5s / TTFT 5.8s / Total 6.9s` | `1` live warm probe | Python SSE probe | Production `nexcart-ai-psi.vercel.app` (`2026-12-24`) | Context only (`n=1`, free tier) |
| Render free-tier cold start | `38.9 s` | `1` wake-up probe | `GET /health` | Production Render free tier (`2026-12-24`) | Operational note |
| DB-only concurrency (`c=25`, pool `5+10`) | `3.73 RPS`, `p50=5.60s`, `0%` errors | `50` requests (remote DB, no LLM) | `python -m evals.run_concurrency_and_sse_bench` | `evals/results/concurrency_benchmark.json` (Local→Neon) | Context only (remote RTT) |
| Estimated token cost (`14` eval turns) | `$0.004772` | `14` single-turn cases | `python -m evals.run_answer_eval` | **Estimated** from `MODEL_PRICING_PER_1M`, **NOT** billed | Never claim as billed |
| Security static checks (`bandit`, `ruff`) | `0` High sev / `0` High conf; Ruff gate exit `0` | `5,633` LOC backend | `bandit -r app -ll`, `ruff check ...` | Post-fix scan (`2026-12-24`) | **YES** *(note `pip-audit` `python-jose`/`ecdsa` open)* |
| User traffic / active shoppers | **None (portfolio demo)** | `0` production customers | N/A | N/A | **NEVER fabricate** |

## 5 Strongest Technically Defensible Resume Bullets
- Engineered a **single-CTE Hybrid RAG** engine (`pgvector` HNSW + `TSVECTOR` + `pg_trgm`, RRF) with SHA-256 incremental indexing across 66 products and 13 policy chunks, raising `Recall@5` from **`70.5% → 100%` (`+29.5 pp`)** and `MRR@5` from **`0.732 → 0.976`** on a **110-query** golden catalog benchmark (cutting policy hybrid `p50` latency **`39.5%`** by collapsing multi-query retrieval into one CTE).
- Built a **streaming agentic shopping copilot** with **9 user-scoped tools** (discovery, comparison, bundling, policy RAG, cart, orders), memory summarization, model fallback, and unbuffered SSE proxied through Next.js App Router with same-origin HttpOnly JWT cookies.
- Hardened **AI safety and reliability** with prompt-injection/SQLi/delimiter screening, rolling split-chunk secret redaction, IP-keyed rate limiting, and deterministic price/citation grounding—achieving **`14/14` tool accuracy**, **`1.00` citation precision**, **`0.967` grounding score**, and **`0` model/stack leaks** in live evals.
- Audited and fixed **critical backend & security defects** (broken checkout rollback via premature `commit()`, product row-locking against oversell, cancel stock restoration, feedback IDOR, cart cumulative stock bypass, `UserCreate` mass-assignment, upload validation, refresh-token rotation), verified by **61 automated tests** including real PostgreSQL 18.7 SAVEPOINT integration tests.
- Deployed a **full-stack e-commerce platform** (Next.js 16 + FastAPI + Neon `pgvector` across Vercel & Render) with PostgreSQL `ai_traces` LLMOps observability, admin analytics, a non-root `Dockerfile`, and GitHub Actions CI (`ruff`, `bandit`, `pytest`, `next build`).
