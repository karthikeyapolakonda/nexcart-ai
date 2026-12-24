"""Live end-to-end verification of the upgraded app.ai.retriever.hybrid_search_products()
against Neon PostgreSQL 18.7 across ALL 3 datasets:
  - golden_dataset_v2.json (110 product + 6 OOD)
  - ood_validation_dataset.json (20 ID + 20 OOD)
  - retrieval_hard_test.json (24 held-out hard ID)

Uses cached query vectors from _query_vec_cache.json (zero extra Gemini API quota).
Saves results to evals/results/rag_after_live_verification.json (preserving rag_benchmark_baseline.json).
"""

from __future__ import annotations

import asyncio
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import app.db.models  # noqa: F401
from app.ai.retriever import (
    OOD_VEC_THRESHOLD_NO_LEX,
    OOD_VEC_THRESHOLD_WITH_LEX,
    hybrid_search_products,
)
from app.db.config import async_session

EVAL_DIR = Path(__file__).parent
RESULTS_DIR = EVAL_DIR / "results"


def _mrr(preds: list[str], exp: set[str], k: int = 5) -> float:
    for i, s in enumerate(dict.fromkeys(preds[:k]), start=1):
        if s in exp:
            return 1.0 / i
    return 0.0


def _ndcg(preds: list[str], exp: set[str], k: int = 5) -> float:
    dedup = list(dict.fromkeys(preds[:k]))
    dcg = sum((1.0 / math.log2(i + 2)) for i, s in enumerate(dedup) if s in exp)
    idcg = sum((1.0 / math.log2(i + 2)) for i in range(min(len(exp), k)))
    return min(1.0, dcg / idcg) if idcg > 0 else 0.0


def _recall(preds: list[str], exp: set[str], k: int) -> float:
    dedup = list(dict.fromkeys(preds[:k]))
    denom = min(len(exp), k)
    return len(exp.intersection(dedup)) / denom if denom > 0 else 0.0


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    return round(s[min(len(s) - 1, max(0, int(math.ceil(p * len(s))) - 1))], 2)


async def _eval_id(session, cases, vecs, label: str) -> dict[str, Any]:
    r1s, r3s, r5s, h5s, mrrs, ndcgs, lats = [], [], [], [], [], [], []
    rejected = []
    misses = []
    for idx, c in enumerate(cases, start=1):
        if idx % 25 == 0:
            print(f"  {label} {idx}/{len(cases)}", flush=True)
        t0 = time.perf_counter()
        hits, _ = await hybrid_search_products(
            session=session,
            query=c["query"],
            category=c.get("category"),
            min_price=c.get("min_price"),
            max_price=c.get("max_price"),
            in_stock_only=bool(c.get("in_stock_only", False)),
            limit=5,
            mode="hybrid",
            query_vec=vecs[c["query"]],
            apply_ood_gate=True,
        )
        lats.append((time.perf_counter() - t0) * 1000.0)
        preds = [h["slug"] for h in hits]
        exp = set(c["expected_slugs"])
        if not hits:
            rejected.append({"id": c["id"], "query": c["query"]})
        if not exp.intersection(preds[:5]):
            misses.append({"id": c["id"], "query": c["query"], "preds": preds, "expected": c["expected_slugs"]})
        r1s.append(_recall(preds, exp, 1))
        r3s.append(_recall(preds, exp, 3))
        r5s.append(_recall(preds, exp, 5))
        h5s.append(1.0 if exp.intersection(preds[:5]) else 0.0)
        mrrs.append(_mrr(preds, exp, 5))
        ndcgs.append(_ndcg(preds, exp, 5))
    n = len(cases)
    return {
        "n": n,
        "recall_at_1": round(sum(r1s) / n, 4),
        "recall_at_3": round(sum(r3s) / n, 4),
        "recall_at_5": round(sum(r5s) / n, 4),
        "hit_at_5": round(sum(h5s) / n, 4),
        "mrr_at_5": round(sum(mrrs) / n, 4),
        "ndcg_at_5": round(sum(ndcgs) / n, 4),
        "accepted_count": n - len(rejected),
        "false_negative_count": len(rejected),
        "fnr": round(len(rejected) / n, 4),
        "false_negatives": rejected,
        "misses": misses,
        "db_p50_ms": _pct(lats, 0.50),
        "db_p95_ms": _pct(lats, 0.95),
    }


async def _eval_ood(session, cases, vecs, label: str) -> dict[str, Any]:
    fps = []
    for c in cases:
        hits, _ = await hybrid_search_products(
            session=session,
            query=c["query"],
            limit=5,
            mode="hybrid",
            query_vec=vecs[c["query"]],
            apply_ood_gate=True,
        )
        if hits:
            fps.append({"id": c["id"], "query": c["query"], "top_slug": hits[0]["slug"], "top_vec": hits[0]["vector_score"]})
    n = len(cases)
    return {
        "n": n,
        "rejected_count": n - len(fps),
        "false_positive_count": len(fps),
        "tnr": round((n - len(fps)) / n, 4),
        "fpr": round(len(fps) / n, 4),
        "false_positives": fps,
    }


async def main() -> None:
    vecs = json.loads((RESULTS_DIR / "_query_vec_cache.json").read_text(encoding="utf-8"))
    v2 = json.loads((EVAL_DIR / "golden_dataset_v2.json").read_text(encoding="utf-8"))
    val = json.loads((EVAL_DIR / "ood_validation_dataset.json").read_text(encoding="utf-8"))
    ht = json.loads((EVAL_DIR / "retrieval_hard_test.json").read_text(encoding="utf-8"))

    async with async_session() as session:
        # Warm up
        await hybrid_search_products(session, "wireless headphones", limit=5, mode="hybrid", query_vec=vecs["Aether QuietPro ANC Headphones"])
        print("Evaluating v2 product (110)...", flush=True)
        v2_id = await _eval_id(session, v2["product_cases"], vecs, "v2_id")
        print("Evaluating v2 OOD (6)...", flush=True)
        v2_ood = await _eval_ood(session, v2["no_result_cases"], vecs, "v2_ood")
        print("Evaluating val ID (20)...", flush=True)
        val_id = await _eval_id(session, val["in_catalog"], vecs, "val_id")
        print("Evaluating val OOD (20)...", flush=True)
        val_ood = await _eval_ood(session, val["out_of_catalog"], vecs, "val_ood")
        print("Evaluating held-out hard test (24)...", flush=True)
        ht_id = await _eval_id(session, ht["product_cases"], vecs, "hard_test")

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "thresholds": {
            "ood_vec_no_lex": OOD_VEC_THRESHOLD_NO_LEX,
            "ood_vec_with_lex": OOD_VEC_THRESHOLD_WITH_LEX,
        },
        "v2_product_110": v2_id,
        "v2_ood_6": v2_ood,
        "val_id_20": val_id,
        "val_ood_20": val_ood,
        "hard_test_24": ht_id,
    }
    out_path = RESULTS_DIR / "rag_after_live_verification.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {out_path}")
    for k in ("v2_product_110", "val_id_20", "hard_test_24"):
        s = report[k]
        print(f"  {k:<16} R@1={s['recall_at_1']:.2%} R@3={s['recall_at_3']:.2%} R@5={s['recall_at_5']:.2%} MRR={s['mrr_at_5']:.3f} nDCG={s['ndcg_at_5']:.3f} FN={s['false_negative_count']}/{s['n']} p50={s['db_p50_ms']}ms")
    for k in ("v2_ood_6", "val_ood_20"):
        s = report[k]
        print(f"  {k:<16} rejected={s['rejected_count']}/{s['n']} TNR={s['tnr']:.2%} FPR={s['fpr']:.2%}")


if __name__ == "__main__":
    asyncio.run(main())
