# NexCart AI — Performance & Concurrency Report

All measurements keep **DB-only**, **full retrieval pipeline**, **live end-to-end SSE**, and **historical co-located cloud** numbers strictly separate. Do not compare across boundary types.

## 1. Test Environments
| Label | Client | Compute | Database | Distance / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Local Audit** | Windows 11 ARM64, Python 3.12.10 | Local process | Neon PostgreSQL `18.7` (`us-east-2` pooler) | Cross-continent RTT dominates DB timing (~450–600 ms/roundtrip) |
| **Live Production** | Remote HTTP client | Vercel Next.js → Render free tier (`0.1 CPU`, `512 MB`) | Neon PostgreSQL `18.7` (`us-east-2` pooler) | Cold-start sleep ~30–50 s after 15 min idle |
| **Historical Co-located** (`README.md`) | Earlier benchmark | Vercel Services `cle1` (Cleveland) | Neon PostgreSQL `18.7` (`us-east-2` Ohio) | Same region — documented for comparison, **not re-run today** |

## 2. Retrieval Component Latency Breakdown (Local Audit, Warmed)
- **Single-query embedding (`gemini-embedding-001`, 768-dim, `n=8` warmed calls):** `mean = 468.39 ms`, `p50 = 453.16 ms`, `p95 = 545.96 ms`.
- **Product DB-only retrieval (`n=110`, pre-computed vectors, warmed):**
  | Mode | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) |
  | :--- | :---: | :---: | :---: | :---: |
  | Keyword (FTS + `pg_trgm`) | 1527.87 | 1752.07 | 1864.67 | 1917.16 |
  | Dense (`pgvector` HNSW) | 1724.07 | 1740.95 | 1850.26 | 1896.27 |
  | Hybrid RRF (Single-CTE) | 1698.87 | **1664.39** | 1857.22 | 2380.57 |

- **Policy RAG Single-CTE Optimization (Before vs After, `n=14`, identical conditions):**
  | Version | Mean (ms) | p50 (ms) | p95 (ms) | Hit@1 | Hit@5 |
  | :--- | :---: | :---: | :---: | :---: | :---: |
  | Before (separate dense + sparse + fetch) | 1710.91 | 1732.44 | 1837.56 | 92.86% | 100.00% |
  | **After (Single-CTE `FULL OUTER JOIN`)** | **1092.89 (-36.1%)** | **1048.82 (-39.5%)** | **1256.05 (-31.6%)** | 92.86% | 100.00% |

- **Full Retrieval Pipeline (`n=6`, live `embed_query` + DB + RRF + ORM hydration):**
  | Mode | Mean (ms) | p50 (ms) | p95 (ms) | Serial QPS |
  | :--- | :---: | :---: | :---: | :---: |
  | Keyword | 1664.51 | 1639.11 | 1801.12 | 0.601 |
  | Dense | 2308.92 | 2238.38 | 2545.23 | 0.433 |
  | Hybrid | 2155.26 | 2146.28 | 2262.86 | 0.464 |

*(Note: Historical server-side Neon DB execution inside `cle1` / Render region measured `~10–12 ms` per search query in `ai_eval_runs` `5b105c46` — cross-continent RTT explains why local DB-only shows ~1.0–1.7 s.)*

## 3. Live Production SSE Streaming (`https://nexcart-ai-psi.vercel.app` → Render)
Measured `2026-12-24` against warmed Render free-tier backend (`n=1` probe per scenario; not a statistical SLA):

| Scenario | TTFE (ms) | TTFT (ms) | Total (ms) | Delta Chunks | Stream Span (ms) | Server Retrieval (ms) | Server LLM (ms) | Tokens (in/out) | Est. Cost (USD) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Product Discovery (`rag_discovery`) | 2486 | 5835 | 6853 | 7 | 439 | 788 | 2477 | 4133 / 179 | `$0.000485` |
| Policy Q&A (`policy_qa`) | 1458 | 4143 | 4837 | 3 | 103 | 1082 | 1373 | 3816 / 62 | `$0.000406` |
| Fast-path Ack (`"ok"`) | 1471 | 1471 | 1890 | 1 | 0 | N/A | N/A | 0 / 0 | `$0.000000` |
| Guardrail Block | 1549 | 1549 | 1968 | 1 | 0 | N/A | N/A | 0 / 0 | `$0.000000` |

- Event ordering confirmed progressive: `meta → tool_start → tool_result → cards → delta × N → done`.
- **Cold-start measurement:** After free-tier idle sleep, `GET https://nexcart-ai-46wl.onrender.com/health` took **`38,854 ms`** (`200 healthy`); subsequent warm calls dropped to **`~0.9–1.2 s`**.

## 4. Concurrency Benchmark (Local DB-Only Hybrid RRF, Pre-Computed Embeddings)
Pool config: `pool_size=5, max_overflow=10, pool_timeout=20` (max `15` concurrent DB connections). Fresh `async_session()` per request. **Zero production customer endpoints hit; zero Gemini API calls.**

| Concurrency | Requests | Wall (s) | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Mean (ms) | Error Rate |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | 10 | 33.69 | 0.30 | 3367.06 | 3615.71 | N/A (`n<20`) | 3368.54 | 0.00% |
| 5 | 25 | 19.22 | 1.30 | 3420.38 | 5552.17 | 5555.65 | 3753.16 | 0.00% |
| 10 | 30 | 12.98 | 2.31 | 3275.27 | 5622.47 | 8080.77 | 3737.28 | 0.00% |
| 25 | 50 | 13.41 | **3.73** | **5603.90** | **8866.09** | 8896.61 | 5697.22 | 0.00% |

*50-concurrent-user load test was intentionally skipped (free-tier Neon & local network limits; c=25 already demonstrated pool queueing).*

## 5. Identified Bottlenecks
1. **SQLAlchemy connection pool saturation (`15` max conns):** At `concurrency=25`, `p50` jumped **+71%** (`3275 → 5604 ms`) as 10 requests queued for a connection (`0%` errors).
2. **Geographic RTT (client/Render ↔ Neon `us-east-2`):** Moving Render from Oregon/remote to Ohio `us-east-2` eliminates the bulk of DB roundtrip latency.
3. **LLM non-streaming round 1 tool call:** First LLM round takes `~1.4–2.5 s` before streaming synthesis starts; biggest remaining TTFT component.
4. **Embedding free-tier quota (`100 RPM`):** Observed `429 RESOURCE_EXHAUSTED` during unbatched 134-query run. Production should batch/cache embeddings and use paid tier or local/Redis cache.
5. **No Redis cache yet:** Hot catalog queries, embeddings, and policy chunks hit Postgres/Gemini on every request.

## 6. Reproduce
```powershell
cd ecommfastapi
python -u -m evals.run_rag_benchmark --out rag_benchmark_baseline.json --pipeline-sample 6
python -u -m evals.run_concurrency_and_sse_bench
```
