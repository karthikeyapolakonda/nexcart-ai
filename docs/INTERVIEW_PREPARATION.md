# NexCart AI — Technical Interview Preparation Guide

Detailed, accurate, defensible answers grounded in the actual codebase (`ecommfastapi/` + `ecommnextjs/`).

---

## 1. Why Hybrid RAG instead of keyword-only retrieval?
- **Problem with keyword-only (`TSVECTOR` + `LIKE`):** Misses semantic paraphrases and vocabulary mismatch (e.g., `"relieve sore muscles after leg day"` doesn't match `"percussion massager"`), and struggles with heavy typos.
- **Problem with dense-only (`pgvector` cosine):** Can rank semantically adjacent but wrong items above exact product names, numeric specs (`20L`, `128GB`, `400W`), or hyphenated slugs (`voltcore-100w-gan-charger`).
- **Why Hybrid:** Fusing both lets dense embeddings capture meaning while Postgres FTS + `pg_trgm` anchor exact titles, attributes, and typos—verified via ablation in [RAG_EVALUATION.md](RAG_EVALUATION.md).
- *Follow-up:* **When can Hybrid perform worse than Dense or Keyword?** On queries where a misleading lexical token pulls an off-topic item into the sparse top-5, RRF gives it a rank boost (`w_sparse=0.38`) that can drop the semantically right result from rank 1 to rank 2 or below. That's why we evaluate per-category deltas honestly instead of assuming Hybrid always wins.

## 2. Why use `pgvector` instead of Pinecone/Qdrant/Weaviate?
- **Single-source-of-truth & ACID consistency:** Product prices, stock counts, categories, and embeddings live in the **same** PostgreSQL database—no dual-write drift between a vector DB and a relational DB.
- **SQL pre-filtering in one query:** `WHERE p.price <= :max_price AND p.stock_quantity > 0` runs inside the same query planner alongside `pe.embedding <=> :qvec`.
- **Operational simplicity & cost:** For catalogs under ~100K–1M rows, `pgvector` HNSW on Neon Postgres eliminates an extra managed service, network hop, and sync pipeline.
- *Follow-up:* **When would you move to a dedicated vector DB?** At tens of millions of vectors, very high QPS vector-only traffic, heavy HNSW write churn, or specialized multi-tenant sharding/filtering workloads where Postgres RAM/vacuum overhead becomes the bottleneck.

## 3. Why use Reciprocal Rank Fusion (RRF)?
- Cosine similarity (`[0, 1]`) and `ts_rank_cd` (unbounded, length-sensitive) live on **incompatible score scales**. Normalizing them with min-max fails on small candidate sets and outliers.
- RRF merges by **rank**, not raw score: `RRF(d) = w_dense / (k + rank_dense(d)) + w_sparse / (k + rank_sparse(d))` with `k = 60`, `w_dense = 0.62`, `w_sparse = 0.38`.
- It rewards items ranked strongly by **both** legs without requiring fragile score calibration.
- *Follow-up:* **Why `k = 60`?** Standard smoothing constant from Cormack et al. (2009); it dampens extreme sensitivity between rank 1 and rank 2 while keeping top-ranked candidates dominant.

## 4. How does HNSW work?
- Hierarchical Navigable Small World (HNSW) builds a **multi-layer proximity graph**: sparse long-range links on upper layers for fast coarse hops, dense short-range links on layer 0 for accurate local neighborhood search.
- Search complexity is approximately `O(log N)` vs `O(N)` for brute-force flat scan.
- Index parameters in `app/ai/models.py`: `m = 16` (max bidirectional edges per node), `ef_construction = 64` (search beam width during build, trading build time/memory for recall), `vector_cosine_ops` on L2-normalized 768-dim vectors.
- *Follow-up:* **Gotcha with filtered HNSW:** Aggressive SQL `WHERE` filters can cause HNSW post-filtering to return fewer than `LIMIT` rows if `ef_search` isn't large enough; `pgvector 0.8` added iterative index scans (`hnsw.iterative_scan`) to mitigate this.

## 5. How is incremental indexing implemented?
- `app/ai/indexer.py` builds canonical text (`title`, `categories`, `price`, `availability`, `description`) and hashes `f"{embedding_model}|{canonical_text}"` with **SHA-256**.
- Including `embedding_model` in the hash guarantees that changing the embedding model automatically invalidates stale hashes and forces re-embedding.
- Unchanged products/policy chunks are skipped (`products_embedded = 0` on repeated `reindex_all(force=False)` — verified by real Postgres integration test).
- Fixed during audit: orphaned `knowledge_chunks` are now pruned when policy text changes, preventing zombie policy citations in RAG.
- *Follow-up:* **What about concurrent CRUD + partial failures?** Product CRUD hooks log warnings instead of crashing storefront writes if the embedding API transiently fails; an admin re-index catches up any missed rows. At scale, this belongs on a durable queue/worker with dead-letter retry.

## 6. How does the agent select tools?
- 9 native `FunctionDeclaration` schemas (`app/ai/tools.py`) are sent to the model with clear descriptions, parameter types, and `required` fields.
- Non-cart intents are capped at 1 tool round followed immediately by a streaming synthesis turn with `FunctionCallingConfig(mode="NONE")` (cutting tail latency).
- Short acknowledgements (`"ok"`, `"thanks"`, `"hi"`) fast-path before the LLM call (0 tools, 0 product cards, ~0 token cost).
- *Follow-up:* **Why preserve `thought_signature` / model content verbatim?** Some reasoning models attach signed state parts alongside function calls; stripping and reconstructing only `function_call` breaks multi-turn tool continuation.

## 7. How do you prevent prompt injection?
Defense in depth (never rely on a single regex!):
1. **Input guardrail screen (`app/ai/guardrails.py`):** Blocks instruction overrides, system-prompt exfiltration, secret exfiltration, SQLi patterns, jailbreak personas, cross-user access requests, and delimiter tokens (`<|im_start|>`, `[SYSTEM]`) before any LLM call.
2. **Untrusted-data framing (`app/ai/agent.py`):** System prompt explicitly marks tool outputs, product descriptions, slugs, and conversation summaries as untrusted data; `current_product_slug` is character-allowlisted.
3. **Least-privilege tool layer:** Even if an injection bypassed the LLM, private tools enforce server-side `user.id` SQL scoping from the verified HttpOnly JWT cookie—never from model-supplied `user_id` args.
4. **Output redaction (`ChunkSecretRedactor`):** Rolling 80-char tail buffer catches API keys, DSNs, and JWTs even when split across streaming SSE chunks.
- *Honest limitation:* Regex guardrails do not catch novel paraphrased or encoded jailbreaks. Authorization enforcement in Python/SQL is the hard security boundary.

## 8. How do you isolate user data?
- Authentication reads `access_token` from an `HttpOnly`, `Secure` (prod) JWT cookie (`app/account/deps.py`); the LLM never receives or supplies `user_id`.
- Every cart, order, payment, shipping address, and conversation query filters strictly on `user.id` (or `user_id IS NULL AND guest_session_id = :gid` for guest chats).
- Fixed during audit: closed a real IDOR in `POST /api/ai/messages/{id}/feedback` where `if not allowed and not user:` previously allowed any logged-in user to rate another user's message.

## 9. How does SSE work through Next.js and FastAPI?
- FastAPI (`app/ai/routers.py`) returns `StreamingResponse` (`text/event-stream`) with `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no`, emitting typed events: `meta`, `tool_start`, `tool_result`, `cards`, `delta`, `done`, `error`.
- Next.js App Router (`app/api/ai/chat/stream/route.js`) runs before `afterFiles` rewrites, uses `runtime = "nodejs"`, `dynamic = "force-dynamic"`, `maxDuration = 120`, forwards `cookie`, propagates `request.signal` for cancellation, and pipes `upstream.body` directly without buffering.
- Proxying through Vercel keeps auth cookies **first-party / same-origin** on `nexcart-ai-psi.vercel.app` while backend compute runs on Render.

## 10. How do you measure hallucinations?
- **Deterministic grounding verifier (`compute_grounding_score`):** Checks every `[P#]`/`[S#]` citation against actually retrieved IDs and every mentioned INR price against retrieved prices (plus ₹999 policy threshold & bundle sums). Fast, cheap, zero extra LLM calls—**and explicitly NOT a complete measure of semantic faithfulness** (it wouldn't catch a subtle wrong spec like claiming "waterproof" when description says "sweat resistant").
- **Answer evaluation suite (`evals/run_answer_eval.py`):** Separately tracks tool selection accuracy, citation precision/recall, out-of-scope/no-result behavior, secret/model-name leaks, and saves raw transcripts for human review.
- *What we'd add next:* Independent LLM-as-judge faithfulness rubric (using a different model family than the generator) on a stratified sample plus human annotation.

## 11. What are your real evaluation results?
Cite only the exact reproduced artifacts in [RESUME_METRICS.md](RESUME_METRICS.md) and [RAG_EVALUATION.md](RAG_EVALUATION.md):
- Never quote stale `60% → 100%` from the initial 20-product smoke test as current performance.
- State dataset size (`n=134` in `golden_dataset_v2.json` for retrieval; `n=23` in legacy `golden_dataset.json`), query conditions (DB-only warmed vs full pipeline), and honestly mention cases where Hybrid loses or ties.

## 12. What were the hardest engineering problems?
1. **Checkout atomicity bug discovered in audit:** `payment/services.py` called `session.commit()` inside `checkout()`, silently breaking rollback on failed payments! Also `checkout()` locked `CartItem` instead of `Product` rows (`with_for_update()`), allowing oversell races. Fixed by flushing payment, locking `Product` rows in sorted ID order, and restoring stock on `cancel_order()`.
2. **Coordinating SSE streaming + tool calling + cookie auth across Vercel and Render:** Keeping cookies same-origin via Next.js proxy, bypassing `/api/products-category` `307` redirect leak, and propagating abort signals without buffering SSE.
3. **Neon PgBouncer `-pooler` compatibility:** Stripping `sslmode`/`channel_binding`, enforcing TLS `ssl.create_default_context()`, and disabling asyncpg prepared-statement caches (`statement_cache_size=0`).
4. **Tail latency & free-tier quota limits:** Fusing dense + sparse into a single CTE (`FULL OUTER JOIN`), capping non-cart tool rounds at 1 before streaming, and batching `RETRIEVAL_QUERY` embeddings (16/batch) to stay under the 100 RPM free-tier limit.

## 13. What trade-offs did you make?
- `pgvector` inside Neon over a dedicated vector DB (simpler ACID consistency vs massive-scale throughput).
- Single-CTE RRF + heuristic grounding verifier over cross-encoder reranking + LLM-as-judge in the request path (lower latency & cost vs deeper semantic precision).
- Render free tier + Vercel Hobby for zero-cost demo (cold-start 30–50 s sleep + 0.1 CPU vs always-on paid compute).
- Legacy `python-jose` left pending migration to `PyJWT` (audit flagged 3 advisories; avoided breaking live tokens without scheduled rotation).

## 14. What would you improve at 10,000 users?
1. **Distributed state:** Replace in-memory `SlidingWindowRateLimiter` with Redis token bucket; add Redis cache for hot query embeddings and catalog pages.
2. **Compute & DB scaling:** Move FastAPI off free 0.1 CPU to autoscaled containers co-located in `us-east-2` beside Neon; add read replicas for catalog/search and tune PgBouncer pool size.
3. **Async indexing pipeline:** Offload product embedding generation to a durable queue (SQS/Celery/Vercel Queues) with exponential backoff respecting `Retry-After` and dead-letter alerting.
4. **Retrieval quality:** Add a cross-encoder / lightweight reranker over top-20 hybrid candidates, minimum similarity threshold for out-of-catalog rejection, query rewriting, and `hnsw.iterative_scan`.
5. **Security & observability:** Migrate `python-jose` → `PyJWT`, enforce CSRF tokens on state-changing cookie endpoints, add OpenTelemetry traces + Prometheus metrics + structured JSON logs, add real email provider (Resend/SES) + Razorpay webhook HMAC verification.

## 15. What are the known limitations?
- Small catalog (`66` products, `13` policy chunks) with no dedicated `sku` column (legacy mismatched slugs remain on some photo-updated items).
- `pip-audit` flags `python-jose 3.5.0` and transitive `ecdsa 0.19.2`.
- Mock payment gateway (Razorpay returns `400` unconfigured); email verification/reset logs event only (no SMTP provider).
- Free-tier Render sleep (`~30–50 s` cold start) and Gemini free-tier embedding quota (`100 RPM`).
- Docker runtime build could not be executed locally (no Docker Engine on audit host).
