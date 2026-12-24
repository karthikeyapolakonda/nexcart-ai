"""Comprehensive, reproducible Hybrid RAG benchmark & latency profiler (golden_dataset_v2.json).

Separates:
  - DB-only retrieval latency (pre-computed query embeddings, warmed up)
  - Full retrieval pipeline latency (query embedding + DB + RRF + ORM hydration)
  - Product retrieval, policy retrieval, dual product+policy, and out-of-catalog no-result behavior

Does NOT modify any database records (read-only against products, product_embeddings, knowledge_chunks).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import platform
import statistics
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import app.db.models  # noqa: F401 - register SQLAlchemy mappers
from app.ai.config import ai_settings
from app.ai.llm import _embed_batch_sync, embed_query
from app.ai.retriever import hybrid_search_policies, hybrid_search_products
from app.db.config import async_session

EVAL_DIR = Path(__file__).parent
DATASET_V2 = EVAL_DIR / "golden_dataset_v2.json"
RESULTS_DIR = EVAL_DIR / "results"


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(math.ceil((pct / 100.0) * len(s))) - 1))
    return round(float(s[idx]), 2)


def dcg_at_k(rels: list[int], k: int = 5) -> float:
    return sum((r / math.log2(i + 2)) for i, r in enumerate(rels[:k]))


def ndcg_at_k(predicted: list[str], expected: set[str], k: int = 5) -> float:
    if not expected:
        return 0.0
    deduped = list(dict.fromkeys(predicted))
    rels = [1 if p in expected else 0 for p in deduped[:k]]
    idcg = dcg_at_k([1] * min(len(expected), k), k)
    return min(1.0, dcg_at_k(rels, k) / idcg) if idcg > 0 else 0.0


def mrr_at_k(predicted: list[str], expected: set[str], k: int = 5) -> float:
    deduped = list(dict.fromkeys(predicted))
    for i, p in enumerate(deduped[:k], start=1):
        if p in expected:
            return 1.0 / i
    return 0.0


def recall_at_k(predicted: list[str], expected: set[str], k: int) -> float:
    if not expected:
        return 0.0
    # Hit-rate Recall@K: fraction of expected relevant items retrieved in top-K? Wait:
    # We report standard item-level Recall@K = |pred[:k] ∩ expected| / min(|expected|, k)
    # so ambiguous multi-item queries aren't artificially penalized when |expected| > K.
    deduped = list(dict.fromkeys(predicted))[:k]
    hits = len(expected.intersection(deduped))
    denom = min(len(expected), k)
    return hits / denom if denom > 0 else 0.0


def hit_at_k(predicted: list[str], expected: set[str], k: int) -> float:
    deduped = list(dict.fromkeys(predicted))[:k]
    return 1.0 if expected.intersection(deduped) else 0.0


def precision_at_k(predicted: list[str], expected: set[str], k: int = 5) -> float:
    deduped = list(dict.fromkeys(predicted))[:k]
    if not deduped:
        return 0.0
    return len(expected.intersection(deduped)) / float(k)


def summarize_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(records)
    if n == 0:
        return {"n": 0}
    lats = [r["db_latency_ms"] for r in records if r["db_latency_ms"] is not None]
    failures = sum(1 for r in records if r.get("error"))
    zeros = sum(1 for r in records if r.get("num_results", 0) == 0 and not r.get("error"))
    return {
        "n": n,
        "hit_at_1": round(sum(r["hit_1"] for r in records) / n, 4),
        "hit_at_3": round(sum(r["hit_3"] for r in records) / n, 4),
        "hit_at_5": round(sum(r["hit_5"] for r in records) / n, 4),
        "recall_at_1": round(sum(r["r1"] for r in records) / n, 4),
        "recall_at_3": round(sum(r["r3"] for r in records) / n, 4),
        "recall_at_5": round(sum(r["r5"] for r in records) / n, 4),
        "precision_at_5": round(sum(r["p5"] for r in records) / n, 4),
        "mrr_at_5": round(sum(r["mrr"] for r in records) / n, 4),
        "ndcg_at_5": round(sum(r["ndcg"] for r in records) / n, 4),
        "zero_result_rate": round(zeros / n, 4),
        "failure_rate": round(failures / n, 4),
        "db_latency_mean_ms": round(statistics.mean(lats), 2) if lats else 0.0,
        "db_latency_p50_ms": percentile(lats, 50),
        "db_latency_p95_ms": percentile(lats, 95),
        "db_latency_p99_ms": percentile(lats, 99) if len(lats) >= 20 else None,
    }


async def run_benchmark(output_name: str, pipeline_sample: int = 18) -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ds = json.loads(DATASET_V2.read_text(encoding="utf-8"))
    product_cases = ds["product_cases"]
    policy_cases = ds["policy_cases"]
    dual_cases = ds["dual_cases"]
    no_result_cases = ds["no_result_cases"]

    all_queries = (
        [(c["id"], c["query"]) for c in product_cases]
        + [(c["id"], c["query"]) for c in policy_cases]
        + [(c["id"], c["query"]) for c in dual_cases]
        + [(c["id"], c["query"]) for c in no_result_cases]
    )

    cache_path = RESULTS_DIR / "_query_vec_cache.json"
    cached_vecs: dict[str, list[float]] = {}
    if cache_path.exists():
        cached_vecs = json.loads(cache_path.read_text(encoding="utf-8"))

    query_vecs: dict[str, list[float]] = {}
    embed_latencies_ms: list[float] = []

    missing = [(cid, q) for cid, q in all_queries if q not in cached_vecs]
    print(f"Pre-computing embeddings: {len(all_queries)} total ({len(cached_vecs)} cached, {len(missing)} to fetch in batches)...")
    # Batch RETRIEVAL_QUERY calls to stay well inside free-tier 100 RPM embedding quota
    batch_size = 16
    for i in range(0, len(missing), batch_size):
        chunk = missing[i : i + batch_size]
        texts = [q for _, q in chunk]
        vecs = await asyncio.to_thread(_embed_batch_sync, texts, "RETRIEVAL_QUERY")
        for (_, q), v in zip(chunk, vecs):
            cached_vecs[q] = v
        if i + batch_size < len(missing):
            await asyncio.sleep(0.5)
    cache_path.write_text(json.dumps(cached_vecs), encoding="utf-8")

    for cid, q in all_queries:
        query_vecs[cid] = cached_vecs[q]

    # Measure real single-query embed_query() latency on a warmed sample (8 calls — bounded timeout)
    try:
        _ = await asyncio.wait_for(embed_query("wireless headphones"), timeout=20)
        for _, q in all_queries[:8]:
            t0 = time.perf_counter()
            _ = await asyncio.wait_for(embed_query(q), timeout=20)
            embed_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    except Exception as exc:
        print(f"Single-query embed latency sample stopped early: {exc}", flush=True)

    # Check embedding properties
    sample_vec = next(iter(query_vecs.values()))
    norms = [math.sqrt(sum(v * v for v in vec)) for vec in query_vecs.values()]
    embed_stats = {
        "count": len(query_vecs),
        "dimension": len(sample_vec),
        "norm_min": round(min(norms), 6),
        "norm_max": round(max(norms), 6),
        "mean_ms": round(statistics.mean(embed_latencies_ms), 2),
        "p50_ms": percentile(embed_latencies_ms, 50),
        "p95_ms": percentile(embed_latencies_ms, 95),
        "p99_ms": percentile(embed_latencies_ms, 99),
    }

    product_results: dict[str, list[dict[str, Any]]] = {"keyword": [], "dense": [], "hybrid": []}
    policy_results: dict[str, list[dict[str, Any]]] = {"keyword": [], "dense": [], "hybrid": []}
    dual_results: dict[str, list[dict[str, Any]]] = {"keyword": [], "dense": [], "hybrid": []}
    no_result_analysis: dict[str, list[dict[str, Any]]] = {"keyword": [], "dense": [], "hybrid": []}

    async with async_session() as session:
        # Warm up DB pool & pgvector HNSW cache (3 warmup queries)
        for _ in range(3):
            await hybrid_search_products(session, "wireless headphones", limit=5, mode="hybrid", query_vec=sample_vec)

        for mode in ("keyword", "dense", "hybrid"):
            print(f"Evaluating DB-only mode={mode}...", flush=True)
            # 1. Product cases
            for idx_c, c in enumerate(product_cases, start=1):
                if idx_c % 25 == 0:
                    print(f"  {mode} product {idx_c}/{len(product_cases)}", flush=True)
                expected = set(c["expected_slugs"])
                err = None
                hits: list[dict[str, Any]] = []
                t0 = time.perf_counter()
                try:
                    hits, _ = await asyncio.wait_for(
                        hybrid_search_products(
                            session=session,
                            query=c["query"],
                            category=c.get("category"),
                            min_price=c.get("min_price"),
                            max_price=c.get("max_price"),
                            in_stock_only=bool(c.get("in_stock_only", False)),
                            limit=5,
                            mode=mode,  # type: ignore[arg-type]
                            query_vec=query_vecs[c["id"]] if mode != "keyword" else None,
                        ),
                        timeout=25,
                    )
                except Exception as exc:
                    err = str(exc)
                lat = (time.perf_counter() - t0) * 1000.0
                preds = [h["slug"] for h in hits]
                product_results[mode].append(
                    {
                        "id": c["id"],
                        "type": c["type"],
                        "query": c["query"],
                        "expected": c["expected_slugs"],
                        "preds": preds,
                        "top_vector_score": hits[0]["vector_score"] if hits else None,
                        "top_fts_score": hits[0]["fts_score"] if hits else None,
                        "num_results": len(hits),
                        "hit_1": hit_at_k(preds, expected, 1),
                        "hit_3": hit_at_k(preds, expected, 3),
                        "hit_5": hit_at_k(preds, expected, 5),
                        "r1": recall_at_k(preds, expected, 1),
                        "r3": recall_at_k(preds, expected, 3),
                        "r5": recall_at_k(preds, expected, 5),
                        "p5": precision_at_k(preds, expected, 5),
                        "mrr": mrr_at_k(preds, expected, 5),
                        "ndcg": ndcg_at_k(preds, expected, 5),
                        "db_latency_ms": round(lat, 2),
                        "error": err,
                    }
                )

            # 2. Policy cases
            for c in policy_cases:
                expected = set(c["expected_doc_keys"])
                err = None
                hits = []
                t0 = time.perf_counter()
                try:
                    hits, _ = await hybrid_search_policies(
                        session=session,
                        query=c["query"],
                        limit=5,
                        mode=mode,  # type: ignore[arg-type]
                        query_vec=query_vecs[c["id"]] if mode != "keyword" else None,
                    )
                except Exception as exc:
                    err = str(exc)
                lat = (time.perf_counter() - t0) * 1000.0
                preds = [h["doc_key"] for h in hits]
                policy_results[mode].append(
                    {
                        "id": c["id"],
                        "type": c["type"],
                        "query": c["query"],
                        "expected": c["expected_doc_keys"],
                        "preds": preds,
                        "num_results": len(hits),
                        "hit_1": hit_at_k(preds, expected, 1),
                        "hit_3": hit_at_k(preds, expected, 3),
                        "hit_5": hit_at_k(preds, expected, 5),
                        "r1": recall_at_k(preds, expected, 1),
                        "r3": recall_at_k(preds, expected, 3),
                        "r5": recall_at_k(preds, expected, 5),
                        "p5": precision_at_k(preds, expected, 5),
                        "mrr": mrr_at_k(preds, expected, 5),
                        "ndcg": ndcg_at_k(preds, expected, 5),
                        "db_latency_ms": round(lat, 2),
                        "error": err,
                    }
                )

            # 3. Dual product + policy cases
            for c in dual_cases:
                t0 = time.perf_counter()
                phits, _ = await hybrid_search_products(
                    session=session,
                    query=c["query"],
                    limit=5,
                    mode=mode,  # type: ignore[arg-type]
                    query_vec=query_vecs[c["id"]] if mode != "keyword" else None,
                )
                khits, _ = await hybrid_search_policies(
                    session=session,
                    query=c["query"],
                    limit=5,
                    mode=mode,  # type: ignore[arg-type]
                    query_vec=query_vecs[c["id"]] if mode != "keyword" else None,
                )
                lat = (time.perf_counter() - t0) * 1000.0
                pp = [h["slug"] for h in phits]
                kp = [h["doc_key"] for h in khits]
                pe = set(c["expected_slugs"])
                ke = set(c["expected_doc_keys"])
                dual_results[mode].append(
                    {
                        "id": c["id"],
                        "query": c["query"],
                        "product_hit_5": hit_at_k(pp, pe, 5),
                        "policy_hit_5": hit_at_k(kp, ke, 5),
                        "both_hit_5": 1.0 if (hit_at_k(pp, pe, 5) and hit_at_k(kp, ke, 5)) else 0.0,
                        "product_mrr": mrr_at_k(pp, pe, 5),
                        "policy_mrr": mrr_at_k(kp, ke, 5),
                        "db_latency_ms": round(lat, 2),
                    }
                )

            # 4. Out-of-catalog / no-result cases
            for c in no_result_cases:
                hits, _ = await hybrid_search_products(
                    session=session,
                    query=c["query"],
                    limit=5,
                    mode=mode,  # type: ignore[arg-type]
                    query_vec=query_vecs[c["id"]] if mode != "keyword" else None,
                )
                no_result_analysis[mode].append(
                    {
                        "id": c["id"],
                        "query": c["query"],
                        "num_results": len(hits),
                        "top_slug": hits[0]["slug"] if hits else None,
                        "top_vector_score": hits[0]["vector_score"] if hits else None,
                        "top_fts_score": hits[0]["fts_score"] if hits else None,
                        "top_match_pct": hits[0]["match_pct"] if hits else None,
                    }
                )

        # 5. Full retrieval pipeline latency (embed_query + DB + RRF + ORM hydration) on warmed sample
        sample_cases = product_cases[:pipeline_sample]
        pipeline_latencies: dict[str, list[float]] = {"keyword": [], "dense": [], "hybrid": []}
        for mode in ("keyword", "dense", "hybrid"):
            print(f"Benchmarking full retrieval pipeline mode={mode} (n={len(sample_cases)})...", flush=True)
            for c in sample_cases:
                t0 = time.perf_counter()
                await asyncio.wait_for(
                    hybrid_search_products(
                        session=session,
                        query=c["query"],
                        category=c.get("category"),
                        min_price=c.get("min_price"),
                        max_price=c.get("max_price"),
                        in_stock_only=bool(c.get("in_stock_only", False)),
                        limit=5,
                        mode=mode,  # type: ignore[arg-type]
                        query_vec=None,  # force live embed_query for dense & hybrid!
                    ),
                    timeout=30,
                )
                pipeline_latencies[mode].append((time.perf_counter() - t0) * 1000.0)

    # Aggregate summaries + by-type breakdown
    product_summary = {m: summarize_records(product_results[m]) for m in ("keyword", "dense", "hybrid")}
    policy_summary = {m: summarize_records(policy_results[m]) for m in ("keyword", "dense", "hybrid")}

    by_type: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for m in ("keyword", "dense", "hybrid"):
        buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in product_results[m]:
            buckets[r["type"]].append(r)
        for qt, recs in sorted(buckets.items()):
            by_type[qt][m] = summarize_records(recs)

    def delta_pp(a: float, b: float) -> float:
        return round((a - b) * 100.0, 2)

    deltas = {
        "product_hybrid_minus_keyword_pp": {
            k: delta_pp(product_summary["hybrid"][k], product_summary["keyword"][k])
            for k in ("hit_at_1", "hit_at_3", "hit_at_5", "recall_at_1", "recall_at_3", "recall_at_5", "precision_at_5", "mrr_at_5", "ndcg_at_5")
        },
        "product_hybrid_minus_dense_pp": {
            k: delta_pp(product_summary["hybrid"][k], product_summary["dense"][k])
            for k in ("hit_at_1", "hit_at_3", "hit_at_5", "recall_at_1", "recall_at_3", "recall_at_5", "precision_at_5", "mrr_at_5", "ndcg_at_5")
        },
        "policy_hybrid_minus_keyword_pp": {
            k: delta_pp(policy_summary["hybrid"][k], policy_summary["keyword"][k])
            for k in ("hit_at_1", "hit_at_3", "hit_at_5", "recall_at_5", "mrr_at_5", "ndcg_at_5")
        },
        "policy_hybrid_minus_dense_pp": {
            k: delta_pp(policy_summary["hybrid"][k], policy_summary["dense"][k])
            for k in ("hit_at_1", "hit_at_3", "hit_at_5", "recall_at_5", "mrr_at_5", "ndcg_at_5")
        },
    }

    # Hybrid failures & regressions (where keyword or dense beat hybrid!)
    kw_map = {r["id"]: r for r in product_results["keyword"]}
    dn_map = {r["id"]: r for r in product_results["dense"]}
    hybrid_misses = []
    hybrid_worse_than_kw = []
    hybrid_worse_than_dense = []
    for r in product_results["hybrid"]:
        if r["hit_5"] == 0.0:
            hybrid_misses.append({"id": r["id"], "type": r["type"], "query": r["query"], "expected": r["expected"], "preds": r["preds"]})
        if r["mrr"] < kw_map[r["id"]]["mrr"]:
            hybrid_worse_than_kw.append({"id": r["id"], "type": r["type"], "query": r["query"], "hybrid_mrr": r["mrr"], "kw_mrr": kw_map[r["id"]]["mrr"]})
        if r["mrr"] < dn_map[r["id"]]["mrr"]:
            hybrid_worse_than_dense.append({"id": r["id"], "type": r["type"], "query": r["query"], "hybrid_mrr": r["mrr"], "dense_mrr": dn_map[r["id"]]["mrr"]})

    pipeline_summary = {}
    for m, lats in pipeline_latencies.items():
        tot_s = sum(lats) / 1000.0
        pipeline_summary[m] = {
            "n": len(lats),
            "mean_ms": round(statistics.mean(lats), 2),
            "p50_ms": percentile(lats, 50),
            "p95_ms": percentile(lats, 95),
            "throughput_qps_serial": round(len(lats) / tot_s, 3) if tot_s > 0 else 0.0,
        }

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "embedding_model": ai_settings.gemini_embedding_model,
            "embedding_dim": ai_settings.gemini_embedding_dim,
            "db_target": "Neon PostgreSQL 18.7 (us-east-2 pooler, remote from local Windows ARM64)",
            "concurrency": 1,
            "warmup_queries": 3,
        },
        "dataset": {
            "version": ds["version"],
            "catalog_size": ds["catalog_size"],
            "product_cases": len(product_cases),
            "policy_cases": len(policy_cases),
            "dual_cases": len(dual_cases),
            "no_result_cases": len(no_result_cases),
        },
        "embedding_stats": embed_stats,
        "product_summary": product_summary,
        "policy_summary": policy_summary,
        "deltas_pp": deltas,
        "product_by_type": dict(by_type),
        "dual_summary": {
            m: {
                "n": len(dual_results[m]),
                "product_hit_5": round(sum(r["product_hit_5"] for r in dual_results[m]) / len(dual_results[m]), 4),
                "policy_hit_5": round(sum(r["policy_hit_5"] for r in dual_results[m]) / len(dual_results[m]), 4),
                "both_hit_5": round(sum(r["both_hit_5"] for r in dual_results[m]) / len(dual_results[m]), 4),
                "db_latency_mean_ms": round(statistics.mean(r["db_latency_ms"] for r in dual_results[m]), 2),
            }
            for m in ("keyword", "dense", "hybrid")
        },
        "no_result_analysis": {
            m: {
                "n": len(no_result_analysis[m]),
                "returned_zero_count": sum(1 for r in no_result_analysis[m] if r["num_results"] == 0),
                "avg_top_vector_score": round(
                    statistics.mean([r["top_vector_score"] for r in no_result_analysis[m] if r["top_vector_score"] is not None]), 4
                ) if any(r["top_vector_score"] is not None for r in no_result_analysis[m]) else None,
                "max_top_vector_score": max(
                    [r["top_vector_score"] for r in no_result_analysis[m] if r["top_vector_score"] is not None], default=None
                ),
                "cases": no_result_analysis[m],
            }
            for m in ("keyword", "dense", "hybrid")
        },
        "pipeline_latency_warmed": pipeline_summary,
        "hybrid_misses": hybrid_misses,
        "hybrid_worse_than_keyword": hybrid_worse_than_kw,
        "hybrid_worse_than_dense": hybrid_worse_than_dense,
        "policy_details_hybrid": policy_results["hybrid"],
    }

    out_path = RESULTS_DIR / output_name
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved full benchmark report to {out_path}\n")
    print("=== PRODUCT RETRIEVAL (n=110, DB-only warmed) ===")
    for m in ("keyword", "dense", "hybrid"):
        s = product_summary[m]
        print(
            f"  {m:<8} R@1={s['recall_at_1']:.2%} R@3={s['recall_at_3']:.2%} R@5={s['recall_at_5']:.2%} "
            f"Hit@5={s['hit_at_5']:.2%} P@5={s['precision_at_5']:.3f} MRR={s['mrr_at_5']:.3f} nDCG@5={s['ndcg_at_5']:.3f} "
            f"zero={s['zero_result_rate']:.2%} p50={s['db_latency_p50_ms']}ms p95={s['db_latency_p95_ms']}ms"
        )
    print("\n=== POLICY RETRIEVAL (n=14, DB-only warmed) ===")
    for m in ("keyword", "dense", "hybrid"):
        s = policy_summary[m]
        print(
            f"  {m:<8} R@1={s['recall_at_1']:.2%} R@5={s['recall_at_5']:.2%} "
            f"MRR={s['mrr_at_5']:.3f} nDCG@5={s['ndcg_at_5']:.3f} zero={s['zero_result_rate']:.2%} p50={s['db_latency_p50_ms']}ms"
        )
    print("\n=== FULL PIPELINE LATENCY (n=%d, includes embed_query) ===" % len(sample_cases))
    for m in ("keyword", "dense", "hybrid"):
        p = pipeline_summary[m]
        print(f"  {m:<8} mean={p['mean_ms']}ms p50={p['p50_ms']}ms p95={p['p95_ms']}ms qps={p['throughput_qps_serial']}")
    print(f"\nHybrid misses: {len(hybrid_misses)} | worse vs kw: {len(hybrid_worse_than_kw)} | worse vs dense: {len(hybrid_worse_than_dense)}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="rag_benchmark_baseline.json")
    parser.add_argument("--pipeline-sample", type=int, default=18)
    args = parser.parse_args()
    asyncio.run(run_benchmark(args.out, pipeline_sample=args.pipeline_sample))


if __name__ == "__main__":
    main()
