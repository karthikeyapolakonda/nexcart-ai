# NexCart AI — Applied AI Engineering E-Commerce Platform

**Live Production Demo**: https://nexcart-ai-psi.vercel.app *(Vercel Services: Next.js 16 + FastAPI in `cle1` co-located near Neon `us-east-2`)*

A production-grade full-stack e-commerce storefront (**Next.js 16 + React 19 + Tailwind CSS v4 + FastAPI + async SQLAlchemy 2.0 + Neon PostgreSQL 18 + `pgvector` HNSW**) upgraded with an **Applied AI Shopping Copilot**, **Hybrid RAG (Dense + Sparse Reciprocal Rank Fusion)**, **native Gemini function calling**, **persistent conversation memory**, **input/output guardrails**, **real-time LLMOps tracing**, and a **quantitative evaluation & ablation harness**.

---

## Architecture

```mermaid
flowchart LR
    U[Shopper / Admin Browser] --> N[Next.js 16 App Router]
    N -->|"/api/* rewrite + SSE Route Handler"| F[FastAPI Async Backend]
    F --> G[Guardrails & Rate Limiter]
    G --> A[Gemini 3.5 Flash-Lite Agent<br/>Fallback: 3.1 Flash-Lite]
    A <-->|Function Calling| T[Tool Dispatcher]
    T --> R[Single-CTE Hybrid RRF Retriever]
    R --> DB[(Neon PostgreSQL 18<br/>pgvector 0.8.7 HNSW + GIN tsvector + pg_trgm)]
    T -->|User-scoped SQL| DB
    A -->|SSE delta/cards/traces| U
    A --> L[ai_traces & ai_messages]
    L --> DB
    E[evals/run_eval.py<br/>23-case Golden Dataset] --> R
    E --> DB
```

---

## Key Applied AI Engineering Features

1. **Single-CTE Hybrid RAG with Reciprocal Rank Fusion (RRF)**
   - Dense leg: `gemini-embedding-001` (L2-normalized 768-dim) stored in Neon `pgvector` with **HNSW cosine index** (`m=16, ef_construction=64`).
   - Sparse leg: Weighted Postgres `TSVECTOR` (**GIN index**: title/category `A`, description `B`) + `pg_trgm` trigram similarity for typo tolerance (e.g., `"mechanicl keybord"`).
   - Both legs execute inside **one single Postgres CTE `FULL OUTER JOIN` query** (minimizing cloud DB roundtrips behind Neon PgBouncer `-pooler`) and fuse via RRF (`k=60`, `w_dense=0.62`, `w_sparse=0.38`) with optional SQL pre-filters (`category`, `min_price`, `max_price`, `in_stock_only`).
   - Powers 4 live product surfaces:
     - **AI Copilot** product discovery & policy RAG citations (`[P1]`, `[S1]`)
     - **AI Smart Search** toggle on `/product` with live match badges (`hybrid`/`semantic`/`keyword`) & latency
     - **Semantically Similar Items** on `/product/[slug]` via `pgvector` cosine nearest-neighbors
     - **Budget Bundle Optimizer** (`build_budget_bundle`) assembling diverse in-stock kits within an INR budget

2. **Incremental Content-Hash Indexing**
   - SHA-256 hashing over `model + canonical_text` ensures `reindex_all()` and product CRUD auto-sync hooks skip unchanged products and policy chunks—cutting embedding API cost and latency to near zero.

3. **Native Gemini Tool-Calling Agent & Streaming SSE**
   - Preserves Gemini 3.x `thought_signature` parts verbatim across multi-turn function calls.
   - Automatic model fallback: `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` on timeout/429/5xx.
   - Real-time typed Server-Sent Events (`meta`, `tool_start`, `tool_result`, `cards`, `delta`, `done`, `error`) piped unbuffered through a dedicated Next.js App Router streaming route handler (`/api/ai/chat/stream`).
   - 9 production tools with **strict per-user SQL isolation**:
     - `hybrid_search_products`, `compare_products`, `build_budget_bundle`, `search_store_policies`
     - Authenticated-only: `get_cart_summary`, `add_to_cart`, `remove_from_cart`, `get_my_orders`, `cancel_my_order`

4. **Conversation Memory, Guardrails & Grounding Verification**
   - Rolling window (`10` recent messages) + automatic **compressed memory summarization** in `ai_conversations.summary` once conversations exceed `12` messages.
   - Input prompt-injection / exfiltration / SQLi / cross-user access screening (`guardrails.py`) blocks adversarial prompts **before** any LLM call and logs them to `ai_traces`.
   - Output sanitizer redacts accidental secrets (`AQ.*`, `AIza*`, `postgresql://`, JWTs).
   - Post-turn **grounding verifier** checks INR prices and `[P#]`/`[S#]` citation tags against retrieved DB evidence to produce a live `grounding_score`.

5. **LLMOps Observability & Quantitative Evaluation Harness**
   - Every chat turn writes latency splits (`retrieval_latency_ms`, `llm_latency_ms`, `ttft_ms`, `total_latency_ms`), token usage, estimated USD cost, model used, fallback flag, guardrail status, tool calls, and grounding score to `ai_traces`.
   - **`/assistant`** full-screen Studio includes a live collapsible **Trace Inspector** showing vector vs FTS vs RRF scores per citation.
   - **`/admin/ai-analytics`** dashboard shows index coverage, p50/p95 latency, satisfaction 👍/👎 rate, intent distribution, ablation benchmark bars, live trace explorer, **Re-index Embeddings**, and **Run Live Eval** triggers.

---

## Verified Evaluation & Ablation Results

Evaluated live against Neon PostgreSQL 18.7 (`pgvector 0.8.7`), `gemini-embedding-001` (768-dim), and `gemini-3.5-flash-lite` on the 23-case golden dataset (`ecommfastapi/evals/golden_dataset.json`):

| Retrieval Mode | Recall@5 | MRR | nDCG@5 | Avg Retrieval Latency |
| :--- | :---: | :---: | :---: | :---: |
| Keyword Only (FTS + `pg_trgm`) | 60.00% | 0.600 | 0.600 | 1415.1 ms |
| Dense Vector Only (`pgvector` HNSW) | 100.00% | 1.000 | 1.000 | 1577.8 ms |
| **Hybrid RRF (Single-CTE)** | **100.00%** | **1.000** | **1.000** | **1555.8 ms** |

*(Fusing Dense + Sparse into a single Postgres CTE reduced hybrid retrieval latency by **22.8%** vs the initial multi-query baseline `2015.9 ms → 1555.8 ms` while improving Recall@5 by **+40 pp** over SQL keyword search.)*

| Agentic / Safety Metric | Measured Score |
| :--- | :---: |
| Tool Selection Accuracy | **100.00%** (4/4) |
| Faithfulness / Grounding Score | **0.931** |
| Prompt-Injection Guardrail Block Rate | **100.00%** (4/4) |

> **Production Latency Optimization (`cle1` ↔ Neon `us-east-2`)**:
> Profiling `ai_traces` revealed an initial multi-round non-streaming synthesis bottleneck (`16–48 s` local) plus cross-region roundtrips. Fusing Dense + Sparse into a single CTE (`2015.9 ms → 1555.8 ms` locally), streaming directly after 1 tool round (P95 `50.9 s → 30.9 s` locally), and deploying FastAPI on Vercel Services in `cle1` beside Neon `us-east-2` delivered:
> - **Hybrid RRF Search (`/api/ai/search`)**: **424 ms** *(13.2× faster than local)*
> - **Agent Policy RAG Retrieval**: **201 ms** *(10.1× faster)*
> - **Agent TTFT / Full Streaming Turn**: **1.74 s TTFT / 1.94 s total** *(11.2× faster)*

---

## Tech Stack

- **Frontend**: Next.js 16.2 (Turbopack, App Router), React 19, Tailwind CSS v4, Lucide Icons, `react-markdown`, `remark-gfm`, Axios
- **Backend**: FastAPI, SQLAlchemy 2.0 (async), `asyncpg`, Alembic, `pgvector`, `google-genai`, Pydantic v2
- **Database**: Neon Serverless PostgreSQL 18.7 with `pgvector 0.8.7` (HNSW) & `pg_trgm`
- **AI Models**: `gemini-3.5-flash-lite` (primary), `gemini-3.1-flash-lite` (fallback), `gemini-embedding-001` (768-dim)

---

## Demo Accounts (Seeded in Neon)

| Role | Email | Password | Pre-seeded Data |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@nexcart.ai` | `Admin@12345` | Full access to `/admin/ai-analytics`, catalog & order management |
| **Customer** | `demo@nexcart.ai` | `Demo@12345` | 1 saved Bengaluru address + 2 orders (1 `delivered`, 1 `pending` for live AI cancellation test) |

---

## How to Run Locally

### 1. Backend (`ecommfastapi`)
```powershell
cd ecommfastapi
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # Fill DATABASE_URL, GEMINI_API_KEY, JWT_SECRET_KEY
alembic upgrade head
python -m app.ai.seed    # Seeds 6 categories, 20 products, studio SVGs, demo users, policy KB & embeddings
python -m evals.run_eval # Runs 23-case ablation & saves results to ai_eval_runs
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

### 2. Frontend (`ecommnextjs`)
```powershell
cd ecommnextjs
npm install
copy .env.example .env.local
npm run build
npm run start            # Or `npm run dev` for hot reload
```
### 3. Deploy Backend on Render (`render.yaml` Blueprint)
1. Push this repository to GitHub (`.env*` and `.vercel` are gitignored; `.env.example` stays safe).
2. Open **Render Dashboard → New → Blueprint** and select the repo — [render.yaml](render.yaml) creates `nexcart-ai-api` in **Ohio** (same `us-east-2` AWS region as Neon Postgres) with Python `3.12.8`, automatic Alembic migration on boot, and `/health` check.
3. Supply the two secret env vars prompted by Render: `DATABASE_URL` and `GEMINI_API_KEY` (`JWT_SECRET_KEY` auto-generates securely).
4. Once live at `https://nexcart-ai-api.onrender.com`, point the Vercel frontend (`BACKEND_INTERNAL_URL`) to that Render URL so `/api/*`, `/media/*`, `/health`, and unbuffered SSE `/api/ai/chat/stream` proxy cleanly through Vercel with same-origin auth cookies.

Open `http://localhost:3000`:
- Storefront & Floating Copilot Drawer: `/`
- AI Smart Search Catalog: `/product`
- Full-Screen AI Studio + Live Trace Inspector: `/assistant`
- Admin LLMOps & Evaluation Dashboard: `/admin/ai-analytics` (sign in as `admin@nexcart.ai`)

---

## Security Hygiene

- All credentials live exclusively in gitignored `.env` / `.env.local` files (`.env.example` contains placeholders only).
- **Important**: If you share API keys or database URLs in chat, logs, or screenshots, rotate them immediately from the **Neon Console** and **Google AI Studio** before pushing or deploying publicly.
- Cookie settings (`COOKIE_SECURE`, `COOKIE_SAMESITE`) are environment-driven (`false`/`lax` for local HTTP via Next.js proxy rewrites; set `true`/`none` for cross-origin HTTPS production).
