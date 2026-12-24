# NexCart AI — Engineering & Architecture Audit

**Audit Date:** 2026-12-24  
**Branch:** `audit/engineering-hardening` (base `76b702d`)  
**Live Deployment Inspected:** Vercel `https://nexcart-ai-psi.vercel.app` → Render `https://nexcart-ai-46wl.onrender.com` → Neon PostgreSQL `18.7` (`pgvector 0.8.7`, `us-east-2`)

## 1. Architecture Overview

```mermaid
flowchart LR
    U[Shopper / Admin Browser] --> V[Next.js 16 on Vercel]
    V -->|"afterFiles rewrite /api/*, /media/*, /health"| R[FastAPI Async on Render]
    V -->|"Unbuffered Node route /api/ai/chat/stream"| R
    R --> G[Input Guardrails + IP Rate Limiter]
    G --> A[Agentic Loop + Rolling Memory]
    A <-->|"9 native FunctionDeclaration tools"| T[Tool Dispatcher]
    T --> RET[Single-CTE Hybrid RRF Retriever]
    RET --> DB[(Neon PostgreSQL 18.7<br/>pgvector HNSW + GIN TSVECTOR + pg_trgm)]
    T -->|"User-scoped SQL"| DB
    A -->|"SSE meta/tool/cards/delta/done"| V
    A -->|"ai_traces & ai_messages"| DB
```

### Request Lifecycle & Storage
- **Frontend (`ecommnextjs/`):** Next.js 16 App Router, React 19, Tailwind v4. All API calls use relative same-origin paths (`""` baseURL) proxied through `next.config.mjs` `afterFiles` rewrites (including `/api/products-category` → `/api/products-category/` to prevent FastAPI `307` cross-origin redirects). `/api/ai/chat/stream` runs via a dedicated Node.js route handler (`maxDuration = 120`, `signal: request.signal`) before `afterFiles` rewrites so SSE stays unbuffered and cookies remain first-party.
- **Backend (`ecommfastapi/`):** FastAPI async + SQLAlchemy 2.0 + `asyncpg`. `normalize_async_db_url()` strips `sslmode`/`channel_binding`, enforces TLS, and disables prepared-statement caching (`statement_cache_size=0`) on Neon `-pooler`.
- **Database Schema:** Core commerce (`users`, `refresh_tokens`, `categories`, `products`, `product_category`, `cart_items`, `shipping_addresses`, `orders`, `order_items`, `shipping_status`, `payments`) + AI/LLMOps (`product_embeddings`, `knowledge_chunks`, `ai_conversations`, `ai_messages`, `ai_traces`, `ai_eval_runs`) with Alembic migrations.

## 2. Prioritized Findings & Fixes Implemented

| Priority | Finding | Root Cause / Location | Fix Applied | Verified By |
| :--- | :--- | :--- | :--- | :--- |
| **P0 Critical** | Broken atomic checkout rollback | `app/payment/services.py:46` called `session.commit()` inside `checkout()`, so `session.rollback()` on failed payment could not undo the `Order` or `Payment` rows. | Changed to `await session.flush()`. | Real Neon PG SAVEPOINT test `test_checkout_atomic_rollback_on_failed_payment_and_stock_restore_on_cancel` |
| **P0 Critical** | `razorpay` payment branch crash | `app/payment/services.py:25-27` used `pass`, causing `UnboundLocalError` (500). | Raises explicit `HTTPException(400, "Razorpay payment gateway is not yet configured")`. | Code review + schema validation |
| **P1 High** | Checkout oversell race & missing cancel stock restore | `app/order/services.py` locked `CartItem` instead of `Product` rows, used float `!=`, allowed empty orders if products were deleted, and never restored inventory in `cancel_order()`. | Lock `Product` rows sorted by `id` (`with_for_update()`), Decimal price comparison, reject empty items, restore stock on cancel, order history sorted newest-first. | Real Neon PG SAVEPOINT test |
| **P1 High** | IDOR in AI message feedback | `app/ai/routers.py:227` checked `if not allowed and not user:` — any logged-in user could overwrite another user's rating/note. | Require owner or `user.is_admin`. | `test_feedback_idor_blocked_for_other_authenticated_user` |
| **P1 High** | Cart negative qty & cumulative stock bypass | `app/cart/schemas.py` lacked `gt=0, le=20`; `add_to_cart` checked only incoming delta, not `existing_qty + delta`. | Added `Field(gt=0, le=20)` and row-locked cumulative stock check. | Pytest unit + real Neon PG test |
| **P1 High** | `UserCreate` mass-assignment & weak passwords | `UserCreate` inherited `is_admin`/`is_verified`/`is_active` and had no password strength check. | Standalone `UserCreate(BaseModel)` with `min_length=8` + upper/lower/digit validator. | Pytest unit + API contract test |
| **P2 Medium** | Unrestricted file upload & `B108` `/tmp` | `app/product/utils.py` allowed arbitrary extensions (e.g. `.php`, `.svg`), unlimited file size, unvalidated `sub_dir`, hardcoded `/tmp`. | Allowlist image extensions, `5 MB` cap (`413`), `sub_dir` regex, `tempfile.gettempdir()`. | Pytest unit + `bandit` |
| **P2 Medium** | Streaming info disclosure & split-chunk secret leak | `agent.py` emitted raw `error_message[:200]` over SSE; per-chunk regex redaction missed split secrets. | Generic SSE error string (sanitized error saved server-side only); `ChunkSecretRedactor` 80-char holdback buffer. | Pytest unit |
| **P2 Medium** | Rate-limit bypass & memory leak | `_client_key` keyed by user-supplied `guest_session_id`; `_hits` dict never pruned. | Key unauthenticated traffic by IP; prune stale keys + `max_keys=4096` cap. | Pytest API contract + unit |
| **P2 Medium** | Refresh token reuse & stdout token logs | `/refresh` didn't revoke old token; email verification/reset printed raw tokens and leaked account existence (`404`). | Revoke old refresh token on rotation; remove stdout token logging; generic reset message; safe `int(sub)` guards. | Code review + unit tests |
| **P2 Medium** | Policy RAG extra DB roundtrip & zombie chunks | `hybrid_search_policies` ran 3 SQL queries (`1732 ms` baseline vs `1080 ms` dense); `reindex_all` never pruned stale policy hashes. | Single-CTE `FULL OUTER JOIN` in `retriever.py`; orphan `knowledge_chunks` pruning in `indexer.py`. | `policy_cte_after.json` + PG tests |
| **P2 Medium** | Client-disconnect stream leak & bad health status | `stream_generate_text` had no cancel flag; `route.js` didn't pass `request.signal`; `/health` returned `200` when DB failed. | Added `threading.Event` cancel flag, `request.signal` + 32 KB body cap in proxy route, HTTP `503` on degraded `/health`. | `test_security_headers_and_health_degraded_returns_503` |
| **P2 Medium** | Product pagination count & validation bugs | `func.count(Product.id)` overcounted multi-category joins; `ProductUpdate` allowed negative price/stock; `except Exception: pass` hid embedding errors; mutable `=[]` default in router. | `func.count(func.distinct(Product.id))`, `Field(gt=0/ge=0)`, `logger.warning`, `None` default, `min_price <= max_price` checks. | Ruff critical gate + unit tests |
| **P3 Low** | Live UI/UX defects caught by browser E2E | `"Verified on catalog"` appeared on `"ok"`/blocked turns; `first[:28]` truncated follow-up chip mid-word; duplicate `"Admin"` label in navbar. | Required `citations.length > 0 && !guardrail_triggered`; word-boundary truncation; account pill says `"Dashboard"`. | Next.js build |

## 3. Remaining Known Limitations & Unresolved Items
1. **Open high-severity dependency advisory (`pip-audit`):** `python-jose 3.5.0` (`PYSEC-2026-4298`) and transitive `ecdsa 0.19.2` (`PYSEC-2026-1325` × 2). Recommended fix: migrate to `PyJWT`.
2. **Legacy mismatched slugs & no `sku` column:** Products updated with real studio photos retained starter slugs (e.g., `FlexBeat Neckband Wireless Earphones` → `velvetstitch-xl-desk-mat`). Changing slugs would break existing URLs unless redirects are added.
3. **Legacy duplicate frontend routes:** Starter template left `/user/product*`, `/user/category*`, `/user/shippingstatus` routes alongside `/admin/*` (backend still protects admin mutations via `require_admin`).
4. **Minor UI defects noted in E2E (not yet changed):** Mobile `390x844` textarea placeholder clips slightly on `/assistant`; mobile trust badges truncate with ellipses on `/`; `Fragrances` pill clips right edge at `1280px`; `"source s"` screen-reader text nuance; out-of-catalog `Smart Search` returns unrelated nearest-neighbor items (`vector_score <= 0.6124`, no floor); `"ok thanks"` bypasses single-word `_ACKS` fast-path.
5. **External infra gaps:** No SMTP email provider, mock payments only, in-memory rate limiter (needs Redis for multi-replica), Render free-tier cold start (`~30–50 s`) & 0.1 CPU, Gemini free-tier embedding quota (`100 RPM`), no Docker Engine locally to execute container build.
6. **Production deployment safety:** All fixes on `audit/engineering-hardening` are **local commits only**—NOT pushed to `origin/main` yet, so live Render/Vercel still run `76b702d` until you review and push.

## 4. Production-Readiness Assessment
**Verdict: Strong portfolio / staging-ready Applied AI system; NOT yet enterprise production-ready.**
- **Ready:** Clean architecture, real ACID fixes verified on Postgres 18.7, strong RAG/agent eval hygiene, live streaming SSE, RBAC/IDOR fixes, CI workflow, non-root Dockerfile.
- **Before real paid traffic:** Migrate `python-jose` → `PyJWT`, add Redis rate limiting/caching, move FastAPI off free-tier sleep/0.1 CPU into `us-east-2` beside Neon, add CSRF tokens (or switch `COOKIE_SAMESITE=lax` once proxy-only), integrate real payment + email providers, add similarity thresholding for out-of-catalog search, and expand the catalog + golden eval set.
