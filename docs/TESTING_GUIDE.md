# Testing, Evaluation & Reproduction Guide

Every test, benchmark, lint, security scan, and build command in this repository can be reproduced locally.

## 1. Prerequisites
- Python `3.12+` (`ecommfastapi/venv` on local Windows ARM64)
- Node.js `22+` and `npm` (for Next.js build verification)
- PostgreSQL `16+` (or Neon Serverless PostgreSQL) with `pgvector` and `pg_trgm` extensions **only** for `RUN_PG_INTEGRATION=1` tests and RAG benchmarks

## 2. Required Environment Variables (names only)

### Backend (`ecommfastapi/.env`)
- `DATABASE_URL` — PostgreSQL DSN (Neon `-pooler` URIs are normalized automatically by `app/db/config.py`)
- `JWT_SECRET_KEY` — 64-hex random secret (never commit)
- `JWT_ALGORITHM` — `HS256`
- `JWT_ACCESS_TOKEN_TIME_MIN` — `60`
- `JWT_REFRESH_TOKEN_TIME_DAY` — `7`
- `EMAIL_VERIFICATION_TOKEN_TIME_HOUR` — `24`
- `EMAIL_PASSWORD_RESET_TOKEN_TIME_HOUR` — `1`
- `GEMINI_API_KEY` — required only for live embeddings, live agent evals, and chat
- `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL`, `GEMINI_EMBEDDING_MODEL`, `GEMINI_EMBEDDING_DIM`
- `FRONTEND_URL`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `DB_ECHO`
- `AI_RATE_LIMIT_PER_MIN`, `AI_MAX_TOOL_STEPS`

### Frontend (`ecommnextjs/.env.local`)
- `NEXT_PUBLIC_SITE_URL`
- `NEXT_PUBLIC_API_BASE_URL` (leave empty for same-origin proxying)
- `BACKEND_INTERNAL_URL` (e.g. `http://127.0.0.1:8001` locally, Render URL on Vercel)

## 3. Install Dependencies
```powershell
cd ecommfastapi
pip install -r requirements.txt -r requirements-dev.txt
```

```powershell
cd ecommnextjs
npm ci
```

## 4. Database Migrations
```powershell
cd ecommfastapi
alembic upgrade head
```

## 5. Run Automated Tests

### Unit, API contract, security & 9-tool matrix tests (no DB or LLM keys needed)
```powershell
cd ecommfastapi
pytest -v -m "not integration"
```

### Real PostgreSQL 18 + `pgvector` integration tests (SAVEPOINT rolled back — safe on staging/test DB)
```powershell
cd ecommfastapi
$env:RUN_PG_INTEGRATION = "1"
pytest -v -m integration
```
Every test binds an `AsyncSession` with `join_transaction_mode="create_savepoint"` inside an outer transaction rolled back at teardown, so zero test rows persist.

### Static analysis, security & dependency audit
```powershell
cd ecommfastapi
ruff check app evals tests --select E9,F63,F7,F82,S110,B006
bandit -r app -ll -q
pip-audit -r requirements.txt --progress-spinner off
```

## 6. Run Hybrid RAG Evaluations & Benchmarks

### Legacy 23-case regression eval (preserved for historical comparison)
```powershell
cd ecommfastapi
python -m evals.run_eval
```

### Expanded 134-case Hybrid RAG benchmark (`golden_dataset_v2.json`, read-only)
```powershell
cd ecommfastapi
python -m evals.run_rag_benchmark --out rag_benchmark_baseline.json --pipeline-sample 12
```
- Uses batched `RETRIEVAL_QUERY` embedding calls (16/batch) and caches query vectors in `evals/results/_query_vec_cache.json` to stay inside free-tier 100 RPM embedding quotas.
- Delete `evals/results/_query_vec_cache.json` if the embedding model changes.

### Live AI Answer Quality, Grounding & Multi-turn eval (uses Gemini free-tier calls)
```powershell
cd ecommfastapi
python -m evals.run_answer_eval
```

### DB-only Concurrency Benchmark (1 / 5 / 10 / 25 concurrent workers — DO NOT run against production traffic)
```powershell
cd ecommfastapi
python -m evals.run_concurrency_and_sse_bench
```

## 7. Frontend Production Build Check
```powershell
cd ecommnextjs
$env:BACKEND_INTERNAL_URL = "http://127.0.0.1:8001"
npm run build
```

## 8. Docker Build (when Docker Engine is installed)
```powershell
cd ecommfastapi
docker build -t nexcart-api:local .
```
*(Docker is not installed on the local Windows ARM64 audit machine; container runtime execution is noted as blocked/unverified.)*
