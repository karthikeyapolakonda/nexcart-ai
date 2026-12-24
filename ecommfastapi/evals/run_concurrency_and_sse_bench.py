"""Local read-only concurrency & latency benchmark for NexCart FastAPI retrieval endpoints (DO NOT run against prod!).

Tests concurrency levels 1, 5, 10, 25 against local PostgreSQL-backed FastAPI/retriever functions
using pre-computed query vectors (measures DB pool + FastAPI async + RRF throughput without hitting
Gemini free-tier RPM limits or production customer endpoints).
"""

from __future__ import annotations

import asyncio
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import app.db.models  # noqa: F401
from app.ai.retriever import hybrid_search_products
from app.db.config import async_session

RESULTS_DIR = Path(__file__).parent / "results"


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(math.ceil((pct / 100.0) * len(s))) - 1))
    return round(float(s[idx]), 2)


async def run_level(concurrency: int, total_requests: int, queries: list[tuple[str, list[float]]]) -> dict:
    sem = asyncio.Semaphore(concurrency)
    lats: list[float] = []
    errors = 0

    async def _worker(i: int) -> None:
        nonlocal errors
        q, vec = queries[i % len(queries)]
        async with sem:
            t0 = time.perf_counter()
            try:
                async with async_session() as session:
                    hits, _ = await hybrid_search_products(
                        session=session, query=q, limit=5, mode="hybrid", query_vec=vec
                    )
                    if not hits:
                        raise RuntimeError("empty_hits")
            except Exception:
                errors += 1
            finally:
                lats.append((time.perf_counter() - t0) * 1000.0)

    t_start = time.perf_counter()
    await asyncio.gather(*[_worker(i) for i in range(total_requests)])
    wall_s = time.perf_counter() - t_start

    return {
        "concurrency": concurrency,
        "total_requests": total_requests,
        "wall_seconds": round(wall_s, 3),
        "rps": round(total_requests / wall_s, 2) if wall_s > 0 else 0.0,
        "p50_ms": percentile(lats, 50),
        "p95_ms": percentile(lats, 95),
        "p99_ms": percentile(lats, 99) if len(lats) >= 20 else None,
        "mean_ms": round(statistics.mean(lats), 2) if lats else 0.0,
        "error_count": errors,
        "error_rate": round(errors / total_requests, 4) if total_requests else 0.0,
    }


async def main() -> None:
    cache_path = RESULTS_DIR / "_query_vec_cache.json"
    if not cache_path.exists():
        raise SystemExit("Run evals.run_rag_benchmark first to populate _query_vec_cache.json")
    vec_cache = json.loads(cache_path.read_text(encoding="utf-8"))
    queries = list(vec_cache.items())[:20]

    # Warm up pool
    async with async_session() as s:
        await hybrid_search_products(s, queries[0][0], limit=5, mode="hybrid", query_vec=queries[0][1])

    levels = [(1, 10), (5, 25), (10, 30), (25, 50)]
    results = []
    for c, n in levels:
        print(f"Benchmarking concurrency={c}, total_requests={n} (DB pool_size=5, max_overflow=10)...")
        res = await run_level(c, n, queries)
        print(" ", res)
        results.append(res)

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "Remote Neon PostgreSQL 18.7 (us-east-2 pooler) from local Windows ARM64, DB-only Hybrid RRF (pre-computed embeddings, zero Gemini calls)",
        "pool_config": {"pool_size": 5, "max_overflow": 10, "pool_timeout": 20},
        "levels": results,
    }
    out_path = RESULTS_DIR / "concurrency_benchmark.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
