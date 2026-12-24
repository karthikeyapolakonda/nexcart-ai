# NexCart AI — Performance, Latency Anatomy & Concurrency Report

Strictly separates **proxy/network RTT**, **DB execution**, **query embedding**, **LLM generation**, **Render cold start**, and **historical co-located cloud** figures.

## 1. End-to-End Streaming TTFT Anatomy (`5.8 s` Discovery Turn & `38.9 s` Cold Start)

### Live Proxy vs Direct Render (`evals/results/proxy_overhead_profile.json`, 3 samples each, warmed)
| Endpoint | Direct Render client mean (ms) | Vercel Proxy client mean (ms) | Proxy Overhead (ms) | Server-reported `latency_ms` |
| :--- | :---: | :---: | :---: | :---: |
| `/health` | 904.5 | 938.3 | **+33.8** | N/A |
| `/api/ai/search?q=headphones&mode=keyword` | 814.1 | 980.0 | **+165.9** | `541–548` (Render) / `541–543` (via Vercel) |
| `/api/ai/search?q=quiet+flights&mode=hybrid` | 1294.8 | 1391.1 | **+96.3** | `984–1066` (Render) / `712–720` (warmed) |

### Breakdown of `5,835 ms` Discovery TTFT (`rag_discovery` SSE probe)
1. **Client ↔ Vercel proxy ↔ Render network hop:** `~100–270 ms` (NOT the bottleneck!)
2. **LLM Round 1 (non-streaming tool-selection call):** `~1,800–2,200 ms` (**largest controllable slice!**)
3. **Tool execution (`788 ms` server-reported):**
   - `embed_query()` (`gemini-embedding-001`): `~453 ms p50` (`468 ms mean`, `546 ms p95`) — **now cached via 256-entry 10-min TTL LRU cache (`~0 ms` on repeat/autocomplete hits!)**
   - Render → Neon `us-east-2` SQL + `pool_pre_ping`: `~250–335 ms` (vs `~10–12 ms` DB-side when co-located in Ohio!)
4. **LLM Round 2 (streaming synthesis first token):** `~1,500–2,000 ms`
5. **Render free-tier `38.9 s` cold start:** Completely separate infrastructure event — Render free tier spins down containers after ~15 min idle; wake-up includes container boot + Python/FastAPI import + `alembic upgrade head` + initial Neon TLS handshake. Warm `/health` responds in **`~0.9 s`**.

## 2. Retrieval & Single-CTE Latency (Local Audit → Remote Neon `us-east-2`)
- **Embedding generation (`n=8` warmed):** `mean = 468.39 ms`, `p50 = 453.16 ms`, `p95 = 545.96 ms`.
- **Product DB-only (`n=110`, pre-computed vectors, warmed):**
  - Baseline Hybrid RRF: `p50 = 1664.39 ms`, `p95 = 1857.22 ms`
  - After Exact-Lex Rerank + OOD Gate (`rag_after_live_verification.json`): `p50 = 1734.78 ms` *(same cross-continent RTT; `< 0.1 ms` Python rerank overhead)*
- **Policy RAG single-CTE optimization (`n=14`, identical conditions):**
  - Before (3 SQL roundtrips): `mean = 1710.91 ms`, `p50 = 1732.44 ms`, `p95 = 1837.56 ms`
  - **After (Single-CTE `FULL OUTER JOIN`):** **`mean = 1092.89 ms (-36.1%)`**, **`p50 = 1048.82 ms (-39.5%)`**, **`p95 = 1256.05 ms (-31.6%)`**
- **Full Retrieval Pipeline (`n=6`, live `embed_query` + DB + ORM):** Keyword `p50 1639 ms` (`0.601 QPS`), Dense `p50 2238 ms` (`0.433 QPS`), Hybrid `p50 2146 ms` (`0.464 QPS`).

## 3. Live SSE Streaming (`https://nexcart-ai-psi.vercel.app` → Render)
| Scenario | TTFE (ms) | TTFT (ms) | Total (ms) | Delta Chunks | Server Retrieval / LLM (ms) | Tokens (in/out) | Est. Cost |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Discovery | 2486 | 5835 | 6853 | 7 (`439 ms` span) | `788 / 2477` | `4133 / 179` | `$0.000485` |
| Policy Q&A | 1458 | 4143 | 4837 | 3 (`103 ms` span) | `1082 / 1373` | `3816 / 62` | `$0.000406` |
| Fast-path `"ok"` | 1471 | 1471 | 1890 | 1 | `N/A` | `0 / 0` | `$0.00` |
| Guardrail block | 1549 | 1549 | 1968 | 1 | `N/A` | `0 / 0` | `$0.00` |

## 4. DB-Only Concurrency Benchmark (`pool_size=5, max_overflow=10, pool_timeout=20`)
| Concurrency | Requests | Wall (s) | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error Rate |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | 10 | 33.69 | 0.30 | 3367.06 | 3615.71 | N/A | 0.00% |
| 5 | 25 | 19.22 | 1.30 | 3420.38 | 5552.17 | 5555.65 | 0.00% |
| 10 | 30 | 12.98 | 2.31 | 3275.27 | 5622.47 | 8080.77 | 0.00% |
| 25 | 50 | 13.41 | **3.73** | **5603.90** | **8866.09** | 8896.61 | 0.00% |

*Queueing jump (`+71% p50`) appears at `c=25` once exceeding the 15-connection pool limit. `c=50` intentionally skipped on free tier.*

## 5. Additional Reliability Bottlenecks Found
- `google-genai` HTTP client had no explicit request timeout (a hung eval call stalled `task-1054` until killed); add SDK HTTP timeout config in production hardening.
- Observed transient Gemini `503 UNAVAILABLE` during `V09` (automatically recovered on retry).
- Free-tier embedding quota is `100 RPM` (`429 RESOURCE_EXHAUSTED` observed unbatched; mitigated by batching + LRU query cache).

## 6. Reproduce
```powershell
cd ecommfastapi
python -u -m evals.run_rag_benchmark --out rag_benchmark_baseline.json --pipeline-sample 6
python -u -m evals.run_concurrency_and_sse_bench
```
