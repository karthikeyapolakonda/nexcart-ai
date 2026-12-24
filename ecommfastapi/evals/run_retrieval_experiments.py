"""Systematic offline experiments for:
  1. Disjoint OOD rejection threshold calibration (validation set ONLY -> frozen eval on held-out sets)
  2. Root-cause diagnosis of Dense vs Hybrid regressions (SE12, SY01, TY07, NL04)
  3. Fusion strategy ablation: RRF weights/k, score-normalized linear fusion, query-adaptive fusion,
     cosine-gated sparse boost, and lightweight exact-phrase/slug reranker.

Caches candidate pools once so all experiments run reproducibly in <1s with zero API quota waste.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import statistics
import time
from pathlib import Path
from typing import Any

from sqlalchemy import text

import app.db.models  # noqa: F401
from app.ai.llm import _embed_batch_sync
from app.ai.retriever import _escape_like, _vec_literal
from app.db.config import async_session

EVAL_DIR = Path(__file__).parent
RESULTS_DIR = EVAL_DIR / "results"
VEC_CACHE_PATH = RESULTS_DIR / "_query_vec_cache.json"
POOL_CACHE_PATH = RESULTS_DIR / "_candidate_pools.json"


def _dist_stats(vals: list[float]) -> dict[str, float]:
    if not vals:
        return {}
    s = sorted(vals)
    def pct(p: float) -> float:
        i = min(len(s) - 1, max(0, int(math.ceil(p * len(s))) - 1))
        return round(s[i], 4)
    return {
        "n": len(s),
        "min": round(s[0], 4),
        "p10": pct(0.10),
        "p25": pct(0.25),
        "p50": pct(0.50),
        "p75": pct(0.75),
        "p90": pct(0.90),
        "max": round(s[-1], 4),
        "mean": round(statistics.mean(s), 4),
    }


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


def _recall(preds: list[str], exp: set[str], k: int = 5) -> float:
    dedup = list(dict.fromkeys(preds[:k]))
    denom = min(len(exp), k)
    return len(exp.intersection(dedup)) / denom if denom > 0 else 0.0


async def _fetch_pool(session, case: dict[str, Any], vec: list[float], cand_limit: int = 24) -> list[dict[str, Any]]:
    q = case["query"].strip()
    filters = []
    params: dict[str, Any] = {
        "cand_limit": cand_limit,
        "qvec": _vec_literal(vec),
        "q": q,
        "q_like": f"%{_escape_like(q)}%",
    }
    if case.get("category"):
        filters.append(
            "EXISTS (SELECT 1 FROM product_category pc JOIN categories c ON c.id = pc.category_id "
            "WHERE pc.product_id = p.id AND lower(c.name) LIKE lower(:category) ESCAPE '\\')"
        )
        params["category"] = f"%{_escape_like(case['category'].strip())}%"
    if case.get("min_price") is not None:
        filters.append("p.price >= :min_price")
        params["min_price"] = float(case["min_price"])
    if case.get("max_price") is not None:
        filters.append("p.price <= :max_price")
        params["max_price"] = float(case["max_price"])
    if case.get("in_stock_only"):
        filters.append("p.stock_quantity > 0")
    where_sql = ("WHERE " + " AND ".join(filters)) if filters else ""
    sparse_filter = (
        (where_sql + " AND ") if where_sql else "WHERE "
    ) + "(pe.search_vector @@ websearch_to_tsquery('english', CAST(:q AS text)) OR similarity(lower(p.title), lower(CAST(:q AS text))) > 0.16 OR lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\')"

    sql = text(
        f"""
        WITH dense AS (
            SELECT p.id, p.slug, p.title, p.stock_quantity,
                   (1 - (pe.embedding <=> CAST(:qvec AS vector))) AS vector_score,
                   ROW_NUMBER() OVER (ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC) AS rnk
            FROM product_embeddings pe
            JOIN products p ON p.id = pe.product_id
            {where_sql}
            ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC
            LIMIT :cand_limit
        ),
        sparse AS (
            SELECT p.id, p.slug, p.title, p.stock_quantity,
                   COALESCE(ts_rank_cd(pe.search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0) AS ts_rank,
                   similarity(lower(p.title), lower(CAST(:q AS text))) AS title_sim,
                   CASE WHEN lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 1 ELSE 0 END AS is_like,
                   (COALESCE(ts_rank_cd(pe.search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                    + 0.4 * similarity(lower(p.title), lower(CAST(:q AS text)))
                    + CASE WHEN lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 0.25 ELSE 0.0 END) AS fts_score,
                   ROW_NUMBER() OVER (
                       ORDER BY (
                           COALESCE(ts_rank_cd(pe.search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                           + 0.4 * similarity(lower(p.title), lower(CAST(:q AS text)))
                           + CASE WHEN lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 0.25 ELSE 0.0 END
                       ) DESC
                   ) AS rnk
            FROM product_embeddings pe
            JOIN products p ON p.id = pe.product_id
            {sparse_filter}
            LIMIT :cand_limit
        )
        SELECT COALESCE(d.id, s.id) AS id,
               COALESCE(d.slug, s.slug) AS slug,
               COALESCE(d.title, s.title) AS title,
               COALESCE(d.stock_quantity, s.stock_quantity) AS stock_quantity,
               d.rnk AS d_rnk,
               COALESCE(d.vector_score, 0.0) AS vector_score,
               s.rnk AS s_rnk,
               COALESCE(s.fts_score, 0.0) AS fts_score,
               COALESCE(s.ts_rank, 0.0) AS ts_rank,
               COALESCE(s.title_sim, 0.0) AS title_sim,
               COALESCE(s.is_like, 0) AS is_like
        FROM dense d
        FULL OUTER JOIN sparse s ON s.id = d.id
        """
    )
    rows = (await session.execute(sql, params)).mappings().all()
    return [
        {
            "id": int(r["id"]),
            "slug": r["slug"],
            "title": r["title"],
            "stock_quantity": int(r["stock_quantity"]),
            "d_rnk": int(r["d_rnk"]) if r["d_rnk"] is not None else None,
            "vector_score": float(r["vector_score"]),
            "s_rnk": int(r["s_rnk"]) if r["s_rnk"] is not None else None,
            "fts_score": float(r["fts_score"]),
            "ts_rank": float(r["ts_rank"]),
            "title_sim": float(r["title_sim"]),
            "is_like": int(r["is_like"]),
        }
        for r in rows
    ]


def _is_exact_or_short_lexical(query: str) -> bool:
    q = query.strip()
    tokens = q.split()
    # Slug/hyphenated ID, model code with digits+letters, or short 1-2 word lookup
    if "-" in q and len(tokens) == 1:
        return True
    if len(tokens) <= 2 and not any(w in q.lower() for w in ("for", "with", "best", "under")):
        return True
    if any(re.search(r"[A-Za-z]+\d|\d+[A-Za-z]+", tok) for tok in tokens) and len(tokens) <= 4:
        return True
    return False


def rank_pool(query: str, pool: list[dict[str, Any]], strategy: str) -> list[str]:
    scored = []
    if not pool:
        return []
    max_fts = max((c["fts_score"] for c in pool), default=0.0) or 1.0
    v_vals = [c["vector_score"] for c in pool if c["d_rnk"] is not None]
    v_min = min(v_vals) if v_vals else 0.0
    v_span = max(1e-6, (max(v_vals) - v_min)) if v_vals else 1.0
    ql = query.strip().lower()
    q_tokens = [t for t in re.split(r"[^a-z0-9]+", ql) if len(t) >= 2]

    for c in pool:
        d = c["d_rnk"]
        s = c["s_rnk"]
        vs = c["vector_score"]
        fs = c["fts_score"]
        if strategy == "keyword_only":
            if s is None:
                continue
            sc = fs
        elif strategy == "dense_only":
            if d is None:
                continue
            sc = vs
        elif strategy.startswith("rrf_"):
            _, k_str, wd_str, ws_str = strategy.split("_")
            k = int(k_str[1:])
            wd, ws = float(wd_str) / 100.0, float(ws_str) / 100.0
            sc = (wd / (k + d) if d else 0.0) + (ws / (k + s) if s else 0.0)
        elif strategy == "score_norm_80_20":
            vn = ((vs - v_min) / v_span) if d is not None else 0.0
            sn = (fs / max_fts) if s is not None else 0.0
            sc = 0.80 * vn + 0.20 * sn
        elif strategy == "score_norm_70_30":
            vn = ((vs - v_min) / v_span) if d is not None else 0.0
            sn = (fs / max_fts) if s is not None else 0.0
            sc = 0.70 * vn + 0.30 * sn
        elif strategy == "query_adaptive_rrf":
            # Exact/slug/short lookups benefit from strong lexical anchor; NL/semantic favor dense
            if _is_exact_or_short_lexical(query):
                wd, ws, k = 0.55, 0.45, 40
            else:
                wd, ws, k = 0.86, 0.14, 40
            sc = (wd / (k + d) if d else 0.0) + (ws / (k + s) if s else 0.0)
        elif strategy == "cosine_gated_rrf":
            # Sparse rank boosts ONLY when dense similarity isn't strongly contradicting it (or exact title substring)
            strong_lex = c["is_like"] == 1 or c["slug"].lower() == ql or c["title_sim"] >= 0.45
            top_v = max(v_vals) if v_vals else 0.0
            dense_close = (d is not None) and (top_v - vs <= 0.10)
            wd, ws, k = 0.78, 0.22, 40
            sc = (wd / (k + d) if d else 0.0) + ((ws / (k + s)) if (s is not None and (strong_lex or dense_close)) else 0.0)
        elif strategy == "lightweight_exact_rerank":
            # Dense cosine base + small deterministic bonus for exact slug/title substring or high token overlap
            base = vs if d is not None else 0.0
            exact_bonus = 0.12 if (c["slug"].lower() == ql or c["is_like"] == 1) else 0.0
            tl = c["title"].lower()
            ov = sum(1 for tok in q_tokens if tok in tl) / max(1, len(q_tokens))
            # Only small lexical tie-break bonus so noisy single tokens never beat strong semantic match
            lex_bonus = 0.04 * ov + (0.03 if c["title_sim"] >= 0.5 else 0.0)
            sc = base + exact_bonus + lex_bonus
        else:
            raise ValueError(strategy)

        adj = sc * (1.0 if c["stock_quantity"] > 0 else 0.92)
        scored.append((c["slug"], adj))

    scored.sort(key=lambda x: x[1], reverse=True)
    return [slug for slug, _ in scored[:5]]


def eval_strategy(cases: list[dict[str, Any]], pools: dict[str, list[dict[str, Any]]], strategy: str) -> dict[str, float]:
    r1s, r3s, r5s, mrrs, ndcgs = [], [], [], [], []
    for c in cases:
        preds = rank_pool(c["query"], pools[c["id"]], strategy)
        exp = set(c["expected_slugs"])
        r1s.append(_recall(preds, exp, 1))
        r3s.append(_recall(preds, exp, 3))
        r5s.append(_recall(preds, exp, 5))
        mrrs.append(_mrr(preds, exp, 5))
        ndcgs.append(_ndcg(preds, exp, 5))
    n = len(cases)
    return {
        "n": n,
        "r1": round(sum(r1s) / n, 4),
        "r3": round(sum(r3s) / n, 4),
        "r5": round(sum(r5s) / n, 4),
        "mrr": round(sum(mrrs) / n, 4),
        "ndcg": round(sum(ndcgs) / n, 4),
    }


def _ood_accept(pool: list[dict[str, Any]], tau_no_fts: float, tau_with_fts: float = 0.0, require_ts_or_like: bool = True) -> bool:
    """Return True if query is ACCEPTED as in-catalog, False if REJECTED as out-of-catalog."""
    if not pool:
        return False
    best_vec = max((c["vector_score"] for c in pool if c["d_rnk"] is not None), default=0.0)
    has_strong_lex = any(
        (c["is_like"] == 1 or c["ts_rank"] > 0.02 or c["title_sim"] >= 0.30)
        if require_ts_or_like else (c["fts_score"] > 0.0)
        for c in pool if c["s_rnk"] is not None
    )
    if has_strong_lex:
        return best_vec >= tau_with_fts
    return best_vec >= tau_no_fts


def _ood_metrics(id_cases, ood_cases, pools, tau_no_fts, tau_with_fts=0.0) -> dict[str, Any]:
    tp = sum(1 for c in id_cases if _ood_accept(pools[c["id"]], tau_no_fts, tau_with_fts))
    fn = len(id_cases) - tp
    fp = sum(1 for c in ood_cases if _ood_accept(pools[c["id"]], tau_no_fts, tau_with_fts))
    tn = len(ood_cases) - fp
    tpr = tp / max(1, len(id_cases))
    fnr = fn / max(1, len(id_cases))
    tnr = tn / max(1, len(ood_cases))
    fpr = fp / max(1, len(ood_cases))
    prec = tp / max(1, tp + fp)
    f1 = (2 * prec * tpr / (prec + tpr)) if (prec + tpr) > 0 else 0.0
    return {
        "tau_no_fts": round(tau_no_fts, 2),
        "tau_with_fts": round(tau_with_fts, 2),
        "tp_id_accepted": tp,
        "fn_id_rejected": fn,
        "tn_ood_rejected": tn,
        "fp_ood_accepted": fp,
        "tpr": round(tpr, 4),
        "fnr": round(fnr, 4),
        "tnr": round(tnr, 4),
        "fpr": round(fpr, 4),
        "precision": round(prec, 4),
        "f1": round(f1, 4),
        "youden_j": round(tpr - fpr, 4),
    }


async def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    v2 = json.loads((EVAL_DIR / "golden_dataset_v2.json").read_text(encoding="utf-8"))
    val = json.loads((EVAL_DIR / "ood_validation_dataset.json").read_text(encoding="utf-8"))
    ht = json.loads((EVAL_DIR / "retrieval_hard_test.json").read_text(encoding="utf-8"))

    all_cases = (
        v2["product_cases"] + v2["no_result_cases"]
        + val["in_catalog"] + val["out_of_catalog"]
        + ht["product_cases"]
    )

    # 1. Batch-embed any missing queries into _query_vec_cache.json
    vec_cache = json.loads(VEC_CACHE_PATH.read_text(encoding="utf-8")) if VEC_CACHE_PATH.exists() else {}
    missing = [c["query"] for c in all_cases if c["query"] not in vec_cache]
    missing = list(dict.fromkeys(missing))
    print(f"Vector cache: {len(vec_cache)} existing, {len(missing)} new queries to embed...", flush=True)
    for i in range(0, len(missing), 16):
        batch = missing[i : i + 16]
        vecs = await asyncio.to_thread(_embed_batch_sync, batch, "RETRIEVAL_QUERY")
        for q, v in zip(batch, vecs):
            vec_cache[q] = v
        if i + 16 < len(missing):
            await asyncio.sleep(0.6)
    VEC_CACHE_PATH.write_text(json.dumps(vec_cache), encoding="utf-8")

    # 2. Fetch & cache candidate pools (single query per case)
    pools: dict[str, list[dict[str, Any]]] = json.loads(POOL_CACHE_PATH.read_text(encoding="utf-8")) if POOL_CACHE_PATH.exists() else {}
    missing_pools = [c for c in all_cases if c["id"] not in pools]
    print(f"Pool cache: {len(pools)} existing, {len(missing_pools)} to fetch from Neon...", flush=True)
    if missing_pools:
        t0 = time.perf_counter()
        async with async_session() as session:
            for idx, c in enumerate(missing_pools, start=1):
                if idx % 30 == 0:
                    print(f"  fetched {idx}/{len(missing_pools)}", flush=True)
                pools[c["id"]] = await _fetch_pool(session, c, vec_cache[c["query"]], cand_limit=24)
        POOL_CACHE_PATH.write_text(json.dumps(pools, indent=2), encoding="utf-8")
        print(f"Fetched {len(missing_pools)} pools in {time.perf_counter()-t0:.1f}s", flush=True)

    # 3. Diagnose SE12, SY01, TY07, NL04
    diag = {}
    for cid in ("SE12", "SY01", "TY07", "NL04"):
        c = next(x for x in v2["product_cases"] if x["id"] == cid)
        p = pools[cid]
        base_top = rank_pool(c["query"], p, "rrf_k60_62_38")
        dense_top = rank_pool(c["query"], p, "dense_only")
        top_detail = sorted(
            p,
            key=lambda x: ((0.62 / (60 + x["d_rnk"]) if x["d_rnk"] else 0.0) + (0.38 / (60 + x["s_rnk"]) if x["s_rnk"] else 0.0)),
            reverse=True,
        )[:5]
        diag[cid] = {
            "query": c["query"],
            "expected": c["expected_slugs"],
            "baseline_hybrid_top5": base_top,
            "dense_top5": dense_top,
            "candidates": top_detail,
        }

    # 4. OOD Threshold Calibration on DISJOINT Validation Set (20 ID + 20 OOD)
    val_id_vecs = [max((x["vector_score"] for x in pools[c["id"]] if x["d_rnk"]), default=0.0) for c in val["in_catalog"]]
    val_ood_vecs = [max((x["vector_score"] for x in pools[c["id"]] if x["d_rnk"]), default=0.0) for c in val["out_of_catalog"]]
    val_id_lex = sum(1 for c in val["in_catalog"] if any((x["is_like"] == 1 or x["ts_rank"] > 0.02 or x["title_sim"] >= 0.30) for x in pools[c["id"]] if x["s_rnk"]))
    val_ood_lex = sum(1 for c in val["out_of_catalog"] if any((x["is_like"] == 1 or x["ts_rank"] > 0.02 or x["title_sim"] >= 0.30) for x in pools[c["id"]] if x["s_rnk"]))

    # Also inspect raw vector_score threshold WITHOUT lexical bypass (pure cosine sweep)
    val_sweep = []
    for t_int in range(48, 76):
        tau = t_int / 100.0
        val_sweep.append(_ood_metrics(val["in_catalog"], val["out_of_catalog"], pools, tau_no_fts=tau, tau_with_fts=tau - 0.08))
    # Pure cosine (no lex bypass) for direct comparison
    pure_cos_sweep = []
    for t_int in range(52, 76):
        tau = t_int / 100.0
        tp = sum(1 for c in val["in_catalog"] if max((x["vector_score"] for x in pools[c["id"]] if x["d_rnk"]), default=0.0) >= tau)
        fp = sum(1 for c in val["out_of_catalog"] if max((x["vector_score"] for x in pools[c["id"]] if x["d_rnk"]), default=0.0) >= tau)
        tpr = tp / len(val["in_catalog"])
        fpr = fp / len(val["out_of_catalog"])
        prec = tp / max(1, tp + fp)
        f1 = (2 * prec * tpr / (prec + tpr)) if (prec + tpr) > 0 else 0.0
        pure_cos_sweep.append({"tau": tau, "tp": tp, "fn": 20 - tp, "tn": 20 - fp, "fp": fp, "tpr": round(tpr, 4), "fpr": round(fpr, 4), "f1": round(f1, 4), "youden_j": round(tpr - fpr, 4)})

    best_val_gated = max(val_sweep, key=lambda r: (r["youden_j"], r["f1"], -r["fpr"]))
    best_val_pure = max(pure_cos_sweep, key=lambda r: (r["youden_j"], r["f1"], -r["fpr"]))

    # Evaluate FROZEN calibrated threshold ONCE on held-out sets!
    heldout_v2_gated = _ood_metrics(v2["product_cases"], v2["no_result_cases"], pools, best_val_gated["tau_no_fts"], best_val_gated["tau_with_fts"])
    heldout_ht_accept = sum(1 for c in ht["product_cases"] if _ood_accept(pools[c["id"]], best_val_gated["tau_no_fts"], best_val_gated["tau_with_fts"]))
    heldout_v2_pure = {
        "tau": best_val_pure["tau"],
        "v2_id_accepted": sum(1 for c in v2["product_cases"] if max((x["vector_score"] for x in pools[c["id"]] if x["d_rnk"]), default=0.0) >= best_val_pure["tau"]),
        "v2_id_total": len(v2["product_cases"]),
        "v2_ood_rejected": sum(1 for c in v2["no_result_cases"] if max((x["vector_score"] for x in pools[c["id"]] if x["d_rnk"]), default=0.0) < best_val_pure["tau"]),
        "v2_ood_total": len(v2["no_result_cases"]),
        "ht_id_accepted": sum(1 for c in ht["product_cases"] if max((x["vector_score"] for x in pools[c["id"]] if x["d_rnk"]), default=0.0) >= best_val_pure["tau"]),
        "ht_id_total": len(ht["product_cases"]),
    }

    # 5. Fusion Ablation across ALL 3 in-catalog sets
    strategies = [
        "keyword_only", "dense_only",
        "rrf_k60_62_38", "rrf_k60_75_25", "rrf_k60_80_20", "rrf_k60_85_15",
        "rrf_k20_80_20", "rrf_k10_85_15",
        "score_norm_80_20", "score_norm_70_30",
        "query_adaptive_rrf", "cosine_gated_rrf", "lightweight_exact_rerank",
    ]
    ablation = {}
    for st in strategies:
        ablation[st] = {
            "v2_110": eval_strategy(v2["product_cases"], pools, st),
            "val_id_20": eval_strategy(val["in_catalog"], pools, st),
            "hard_test_24": eval_strategy(ht["product_cases"], pools, st),
        }

    report = {
        "diagnosis_4_regressions": diag,
        "ood_validation_distributions": {
            "val_id_top_vec": _dist_stats(val_id_vecs),
            "val_ood_top_vec": _dist_stats(val_ood_vecs),
            "val_id_has_strong_lex": f"{val_id_lex}/20",
            "val_ood_has_strong_lex": f"{val_ood_lex}/20",
            "val_ood_cases": [
                {
                    "id": c["id"],
                    "query": c["query"],
                    "category_ood": c["category_ood"],
                    "top_slug": pools[c["id"]][0]["slug"] if pools[c["id"]] else None,
                    "top_vec": round(max((x["vector_score"] for x in pools[c["id"]] if x["d_rnk"]), default=0.0), 4),
                    "has_strong_lex": any((x["is_like"] == 1 or x["ts_rank"] > 0.02 or x["title_sim"] >= 0.30) for x in pools[c["id"]] if x["s_rnk"]),
                    "max_ts_rank": round(max((x["ts_rank"] for x in pools[c["id"]]), default=0.0), 4),
                    "max_title_sim": round(max((x["title_sim"] for x in pools[c["id"]]), default=0.0), 4),
                }
                for c in val["out_of_catalog"]
            ],
        },
        "ood_calibration_best_gated": best_val_gated,
        "ood_calibration_best_pure_cosine": best_val_pure,
        "ood_sweep_gated": val_sweep,
        "ood_sweep_pure_cosine": pure_cos_sweep,
        "ood_heldout_v2_gated": heldout_v2_gated,
        "ood_heldout_ht_gated_accepted": f"{heldout_ht_accept}/{len(ht['product_cases'])}",
        "ood_heldout_pure_cosine": heldout_v2_pure,
        "fusion_ablation": ablation,
    }
    out_path = RESULTS_DIR / "retrieval_experiments.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== OOD DISTRIBUTIONS (VALIDATION 20 ID vs 20 OOD) ===")
    print("  VAL ID  top_vec:", report["ood_validation_distributions"]["val_id_top_vec"], "strong_lex:", f"{val_id_lex}/20")
    print("  VAL OOD top_vec:", report["ood_validation_distributions"]["val_ood_top_vec"], "strong_lex:", f"{val_ood_lex}/20")
    print("  BEST GATED (val):", best_val_gated)
    print("  HELD-OUT v2 (110 ID + 6 OOD, gated):", heldout_v2_gated)
    print("  HELD-OUT hard test accepted (gated):", f"{heldout_ht_accept}/24")
    print("  BEST PURE COSINE (val):", best_val_pure)
    print("  HELD-OUT pure cosine:", heldout_v2_pure)

    print("\n=== FUSION ABLATION (R@1 / R@5 / MRR / nDCG@5) ===")
    print(f"{'Strategy':<25} | {'v2(110) R@1/MRR/nDCG':<22} | {'valID(20) R@1/MRR':<18} | {'hard(24) R@1/MRR/nDCG':<22}")
    print("-" * 96)
    for st in strategies:
        a, b, c = ablation[st]["v2_110"], ablation[st]["val_id_20"], ablation[st]["hard_test_24"]
        print(f"{st:<25} | {a['r1']:.3f}/{a['mrr']:.3f}/{a['ndcg']:.3f}      | {b['r1']:.3f}/{b['mrr']:.3f}        | {c['r1']:.3f}/{c['mrr']:.3f}/{c['ndcg']:.3f}")


if __name__ == "__main__":
    asyncio.run(main())
