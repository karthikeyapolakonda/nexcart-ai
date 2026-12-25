"""Iteration 3: End-to-end RAG training, KB expansion verification, and leak-free 351-query evaluation.

Strict 3-way split (verified zero cross-file overlap programmatically):
  - Product TRAIN: evals/rag_train_dataset.json (60 ID + 16 OOD)
  - Product VAL:   evals/ood_validation_dataset.json (20 ID + 20 OOD)
  - Product TEST:  golden_dataset_v2 (110 ID + 6 OOD) + retrieval_hard_test (24 ID) + hard_ood_test (16 OOD)
  - Policy TRAIN:  rag_train_dataset.json policy_train_cases (20 in-policy)
  - Policy VAL:    evals/policy_ood_val.json (12 in-policy + 12 out-of-policy)
  - Policy TEST:   evals/policy_eval_v2.json (25 in-policy covering ALL 25 chunks + 10 out-of-policy)

Trains (in pure NumPy — zero extra production deps):
  1. L2-regularized Pairwise Logistic Ranker (RankNet / BPR loss) on real single-CTE Neon candidate pools.
  2. Policy single-CTE exact-lex reranker + calibrated policy OOD threshold (fitted on policy_ood_val ONLY).
  3. Calibrated logistic product OOD gate (compared fairly against Iteration 2 hard threshold 0.64 / 0.56).

Usage:
  python -u -m evals.train_rag_reranker [--reindex] [--export-weights]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import text

import app.db.models  # noqa: F401
from app.ai.indexer import get_index_stats, reindex_all
from app.ai.knowledge_base import POLICY_DOCUMENTS
from app.ai.llm import _embed_batch_sync
from app.ai.retriever import (
    OOD_STRONG_TITLE_SIM,
    OOD_STRONG_TS_RANK,
    OOD_VEC_THRESHOLD_NO_LEX,
    OOD_VEC_THRESHOLD_WITH_LEX,
    _escape_like,
    _vec_literal,
)
from app.db.config import async_session

EVAL_DIR = Path(__file__).parent
RESULTS_DIR = EVAL_DIR / "results"
VEC_CACHE_PATH = RESULTS_DIR / "_query_vec_cache.json"
V3_POOLS_PATH = RESULTS_DIR / "_v3_candidate_pools.json"
REPORT_PATH = RESULTS_DIR / "rag_v3_training_report.json"
EXPORT_WEIGHTS_PATH = Path(__file__).resolve().parent.parent / "app" / "ai" / "reranker_weights.json"

FEATURE_NAMES = [
    "vec_score",
    "vec_rel_max",
    "ts_rank",
    "title_sim",
    "is_exact",
    "title_tok_ov",
    "in_stock",
]


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def validate_all_splits() -> dict[str, dict[str, Any]]:
    cat = {p["slug"] for p in _load_json(EVAL_DIR / "_catalog_snapshot.json")}
    secs = {d["section"] for d in POLICY_DOCUMENTS}
    splits = {
        "v2": _load_json(EVAL_DIR / "golden_dataset_v2.json"),
        "ood_val": _load_json(EVAL_DIR / "ood_validation_dataset.json"),
        "hard_test": _load_json(EVAL_DIR / "retrieval_hard_test.json"),
        "train": _load_json(EVAL_DIR / "rag_train_dataset.json"),
        "pol_val": _load_json(EVAL_DIR / "policy_ood_val.json"),
        "pol_v2": _load_json(EVAL_DIR / "policy_eval_v2.json"),
        "hard_ood": _load_json(EVAL_DIR / "hard_ood_test.json"),
    }
    seen: dict[str, str] = {}
    dups: list[tuple[str, str, str]] = []
    bad_refs: list[tuple[str, str, str]] = []
    for name, data in splits.items():
        for key, val in data.items():
            if not isinstance(val, list):
                continue
            for case in val:
                q = case["query"].strip().lower()
                tag = f"{name}.{key}:{case['id']}"
                if q in seen:
                    dups.append((q, seen[q], tag))
                else:
                    seen[q] = tag
                for sl in case.get("expected_slugs", []):
                    if sl not in cat:
                        bad_refs.append((name, case["id"], sl))
                for sc in case.get("expected_sections", []):
                    if sc not in secs:
                        bad_refs.append((name, case["id"], sc))
    if dups:
        raise RuntimeError(f"Cross-file query overlap detected: {dups[:5]}")
    if bad_refs:
        raise RuntimeError(f"Invalid catalog/policy references detected: {bad_refs[:5]}")
    print(
        f"[SPLIT CHECK] OK — {len(seen)} unique disjoint queries across 7 datasets, "
        f"{len(cat)} catalog products, {len(secs)} policy sections, 0 overlaps, 0 bad refs.",
        flush=True,
    )
    return splits


def _embed_missing(queries: list[str], cache: dict[str, list[float]]) -> None:
    missing = [q for q in dict.fromkeys(q.strip() for q in queries if q.strip()) if q.lower() not in cache]
    if not missing:
        print(f"[EMBED] Cache hit for all {len(queries)} queries.", flush=True)
        return
    print(f"[EMBED] Embedding {len(missing)} new queries (rate-safe 16/batch, 12s pacing, incremental cache)...", flush=True)
    for i in range(0, len(missing), 16):
        batch = missing[i : i + 16]
        for attempt in range(4):
            try:
                vecs = _embed_batch_sync(batch, task_type="RETRIEVAL_QUERY")
                break
            except RuntimeError as exc:
                if "429" in str(exc) and attempt < 3:
                    wait_s = 65
                    print(f"  [429] Quota window full; sleeping {wait_s}s before retry {attempt + 1}...", flush=True)
                    time.sleep(wait_s)
                else:
                    raise
        for q, v in zip(batch, vecs):
            cache[q.lower()] = v
        _save_json(VEC_CACHE_PATH, cache)
        done = min(i + 16, len(missing))
        print(f"  embedded & cached {done}/{len(missing)}", flush=True)
        if done < len(missing):
            time.sleep(12.0)


async def _fetch_product_pool(session, case: dict[str, Any], vec: list[float], cand_limit: int = 24) -> list[dict[str, Any]]:
    q = case["query"].strip()
    filters: list[str] = []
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
        SELECT COALESCE(d.id, s.id), COALESCE(d.slug, s.slug), COALESCE(d.title, s.title),
               COALESCE(d.stock_quantity, s.stock_quantity),
               d.rnk, COALESCE(d.vector_score, 0.0),
               s.rnk, COALESCE(s.fts_score, 0.0), COALESCE(s.ts_rank, 0.0),
               COALESCE(s.title_sim, 0.0), COALESCE(s.is_like, 0)
        FROM dense d
        FULL OUTER JOIN sparse s ON s.id = d.id
        """
    )
    rows = (await session.execute(sql, params)).all()
    return [
        {
            "id": int(r[0]),
            "slug": str(r[1] or ""),
            "title": str(r[2] or ""),
            "stock_quantity": int(r[3] or 0),
            "d_rnk": int(r[4]) if r[4] is not None else None,
            "vector_score": float(r[5] or 0.0),
            "s_rnk": int(r[6]) if r[6] is not None else None,
            "fts_score": float(r[7] or 0.0),
            "ts_rank": float(r[8] or 0.0),
            "title_sim": float(r[9] or 0.0),
            "is_like": int(r[10] or 0),
        }
        for r in rows
    ]


async def _fetch_policy_pool(session, query: str, vec: list[float], cand_limit: int = 16) -> list[dict[str, Any]]:
    q = query.strip()
    sql = text(
        """
        WITH dense AS (
            SELECT id, doc_key, title, section,
                   (1 - (embedding <=> CAST(:qvec AS vector))) AS vector_score,
                   ROW_NUMBER() OVER (ORDER BY embedding <=> CAST(:qvec AS vector) ASC) AS rnk
            FROM knowledge_chunks
            ORDER BY embedding <=> CAST(:qvec AS vector) ASC
            LIMIT :cand_limit
        ),
        sparse AS (
            SELECT id, doc_key, title, section,
                   COALESCE(ts_rank_cd(search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0) AS ts_rank,
                   similarity(lower(section || ' ' || title), lower(CAST(:q AS text))) AS title_sim,
                   CASE WHEN lower(section || ' ' || content) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 1 ELSE 0 END AS is_like,
                   (COALESCE(ts_rank_cd(search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                    + 0.3 * similarity(lower(section || ' ' || content), lower(CAST(:q AS text)))) AS fts_score,
                   ROW_NUMBER() OVER (
                       ORDER BY (
                           COALESCE(ts_rank_cd(search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                           + 0.3 * similarity(lower(section || ' ' || content), lower(CAST(:q AS text)))
                       ) DESC
                   ) AS rnk
            FROM knowledge_chunks
            WHERE search_vector @@ websearch_to_tsquery('english', CAST(:q AS text))
               OR similarity(lower(section || ' ' || title), lower(CAST(:q AS text))) > 0.14
               OR lower(section || ' ' || content) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\'
            LIMIT :cand_limit
        )
        SELECT COALESCE(d.id, s.id), COALESCE(d.doc_key, s.doc_key), COALESCE(d.title, s.title),
               COALESCE(d.section, s.section),
               d.rnk, COALESCE(d.vector_score, 0.0),
               s.rnk, COALESCE(s.fts_score, 0.0), COALESCE(s.ts_rank, 0.0),
               COALESCE(s.title_sim, 0.0), COALESCE(s.is_like, 0)
        FROM dense d
        FULL OUTER JOIN sparse s ON s.id = d.id
        """
    )
    rows = (await session.execute(sql, {"cand_limit": cand_limit, "qvec": _vec_literal(vec), "q": q, "q_like": f"%{_escape_like(q)}%"})).all()
    return [
        {
            "id": int(r[0]),
            "doc_key": str(r[1] or ""),
            "title": str(r[2] or ""),
            "section": str(r[3] or ""),
            "d_rnk": int(r[4]) if r[4] is not None else None,
            "vector_score": float(r[5] or 0.0),
            "s_rnk": int(r[6]) if r[6] is not None else None,
            "fts_score": float(r[7] or 0.0),
            "ts_rank": float(r[8] or 0.0),
            "title_sim": float(r[9] or 0.0),
            "is_like": int(r[10] or 0),
        }
        for r in rows
    ]


def _extract_product_features(query: str, cands: list[dict[str, Any]]) -> np.ndarray:
    ql = query.strip().lower()
    q_tokens = [tok for tok in re.split(r"[^a-z0-9]+", ql) if len(tok) >= 2]
    max_vec = max((float(c["vector_score"]) for c in cands), default=0.0)
    rows = []
    for c in cands:
        vs = float(c["vector_score"])
        tl = c["title"].lower()
        ov = (sum(1 for t in q_tokens if t in tl) / max(1, len(q_tokens))) if q_tokens else 0.0
        is_exact = 1.0 if (c["slug"].lower() == ql or c["is_like"] == 1) else 0.0
        rows.append([
            vs,
            vs - max_vec,
            min(1.0, float(c["ts_rank"])),
            float(c["title_sim"]),
            is_exact,
            ov,
            1.0 if int(c["stock_quantity"]) > 0 else 0.0,
        ])
    return np.array(rows, dtype=np.float64)


def _fit_cosine_prior_ranker(D: np.ndarray, l2: float, epochs: int = 400, lr: float = 0.08) -> np.ndarray:
    """Fit L2-regularized pairwise logistic ranker shrunk toward semantic cosine prior [1,0,...,0]."""
    w_prior = np.array([1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float64)
    w = np.array([1.0, 0.0, 0.01, 0.01, 0.05, 0.02, 0.01], dtype=np.float64)
    lo = np.array([0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float64)
    hi = np.array([2.0, 0.5, 0.15, 0.06, 0.15, 0.06, 0.04], dtype=np.float64)
    for _ in range(epochs):
        margins = np.clip(D @ w, -30.0, 30.0)
        sig = 1.0 / (1.0 + np.exp(margins))
        grad = -(D.T @ sig) / len(D) + l2 * (w - w_prior)
        w = np.clip(w - lr * grad, lo, hi)
    return w


def _train_pairwise_ranker(
    train_cases: list[dict[str, Any]],
    pools: dict[str, list[dict[str, Any]]],
    epochs: int = 400,
) -> dict[str, Any]:
    """Train Cosine-Prior Regularized Pairwise Logistic Ranker with 5-fold CV strictly on train_cases."""
    per_case_diffs: list[list[np.ndarray]] = []
    for case in train_cases:
        cands = pools[case["id"]]
        exp = set(case["expected_slugs"])
        X = _extract_product_features(case["query"], cands)
        pos_idx = [i for i, c in enumerate(cands) if c["slug"] in exp]
        neg_idx = [i for i, c in enumerate(cands) if c["slug"] not in exp]
        neg_idx.sort(key=lambda i: max(cands[i]["vector_score"], cands[i]["title_sim"]), reverse=True)
        cd = [X[pi] - X[ni] for pi in pos_idx for ni in neg_idx[:8]]
        per_case_diffs.append(cd)

    # 5-fold CV inside train_cases ONLY to pick l2 (zero peeking at val/test!)
    best_l2 = 1.0
    best_cv_acc = -1.0
    l2_grid = [0.2, 0.5, 1.0, 2.0, 5.0]
    cv_scores = {}
    for l2 in l2_grid:
        fold_accs = []
        for f in range(5):
            tr_d = [d for idx, cd in enumerate(per_case_diffs) if idx % 5 != f for d in cd]
            va_d = [d for idx, cd in enumerate(per_case_diffs) if idx % 5 == f for d in cd]
            if not tr_d or not va_d:
                continue
            wf = _fit_cosine_prior_ranker(np.array(tr_d, dtype=np.float64), l2=l2, epochs=epochs)
            acc = float(np.mean(np.clip(np.array(va_d) @ wf, -30.0, 30.0) > 0.0))
            fold_accs.append(acc)
        mean_acc = float(statistics.mean(fold_accs))
        cv_scores[str(l2)] = round(mean_acc, 4)
        # Prefer stronger regularization (larger l2) on exact ties
        if mean_acc > best_cv_acc + 1e-6 or (abs(mean_acc - best_cv_acc) <= 1e-6 and l2 > best_l2):
            best_cv_acc, best_l2 = mean_acc, l2

    D = np.array([d for cd in per_case_diffs for d in cd], dtype=np.float64)
    w = _fit_cosine_prior_ranker(D, l2=best_l2, epochs=epochs)
    scale = float(w[0]) if w[0] > 1e-6 else 1.0
    w_norm = (w / scale).tolist()
    final_margins = np.clip(D @ w, -30.0, 30.0)
    pair_acc = float(np.mean(final_margins > 0.0))
    return {
        "feature_names": FEATURE_NAMES,
        "weights_scaled_to_vec": [round(float(x), 5) for x in w_norm],
        "weights_raw": [round(float(x), 5) for x in w.tolist()],
        "train_pairs": len(D),
        "train_pairwise_accuracy": round(pair_acc, 4),
        "cv_l2_scores": cv_scores,
        "selected_l2": best_l2,
        "cv_pairwise_accuracy": round(best_cv_acc, 4),
        "epochs": epochs,
    }


def _train_ood_logistic(
    train_id_feats: list[list[float]],
    train_ood_feats: list[list[float]],
    val_id_feats: list[list[float]],
    val_ood_feats: list[list[float]],
) -> dict[str, Any]:
    """Fit 2-feature logistic classifier [best_vec, has_strong_lex] on train, select threshold on val ONLY."""
    X = np.array(train_id_feats + train_ood_feats, dtype=np.float64)
    y = np.array([1.0] * len(train_id_feats) + [0.0] * len(train_ood_feats), dtype=np.float64)
    mean = X.mean(axis=0)
    std = np.maximum(X.std(axis=0), 1e-6)
    Xs = (X - mean) / std
    w = np.zeros(2, dtype=np.float64)
    b = 0.0
    for _ in range(800):
        z = np.clip(Xs @ w + b, -30.0, 30.0)
        p = 1.0 / (1.0 + np.exp(-z))
        err = p - y
        w -= 0.15 * ((Xs.T @ err) / len(X) + 0.05 * w)
        b -= 0.15 * float(np.mean(err))

    def prob(feats: list[list[float]]) -> np.ndarray:
        A = (np.array(feats, dtype=np.float64) - mean) / std
        return 1.0 / (1.0 + np.exp(-np.clip(A @ w + b, -30.0, 30.0)))

    pv_id = prob(val_id_feats)
    pv_ood = prob(val_ood_feats)
    best_t, best_j = 0.5, -1.0
    for t in np.linspace(0.05, 0.95, 91):
        tpr = float(np.mean(pv_id >= t))
        tnr = float(np.mean(pv_ood < t))
        j = tpr + tnr - 1.0
        if j > best_j or (abs(j - best_j) < 1e-9 and abs(t - 0.5) < abs(best_t - 0.5)):
            best_j, best_t = j, float(t)
    return {
        "features": ["best_vec", "has_strong_lex"],
        "mean": [round(float(x), 6) for x in mean.tolist()],
        "std": [round(float(x), 6) for x in std.tolist()],
        "w": [round(float(x), 6) for x in w.tolist()],
        "b": round(float(b), 6),
        "val_threshold": round(best_t, 4),
        "val_youden_j": round(best_j, 4),
        "val_tpr": round(float(np.mean(pv_id >= best_t)), 4),
        "val_tnr": round(float(np.mean(pv_ood < best_t)), 4),
    }


def _eval_product_strategy(
    cases: list[dict[str, Any]],
    pools: dict[str, list[dict[str, Any]]],
    strategy: str,
    learned_w: list[float] | None = None,
    ood_mode: str = "none",
    ood_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    r1s, r3s, r5s, mrrs, ndcgs = [], [], [], [], []
    fns = 0
    for case in cases:
        cands = pools[case["id"]]
        exp = set(case["expected_slugs"])
        if ood_mode != "none" and cands:
            best_vec = max(c["vector_score"] for c in cands)
            has_lex = any((c["is_like"] == 1 or c["ts_rank"] > OOD_STRONG_TS_RANK or c["title_sim"] >= OOD_STRONG_TITLE_SIM) for c in cands)
            if ood_mode == "hard_gate":
                thr = OOD_VEC_THRESHOLD_WITH_LEX if has_lex else OOD_VEC_THRESHOLD_NO_LEX
                if best_vec < thr:
                    fns += 1
                    r1s.append(0.0); r3s.append(0.0); r5s.append(0.0); mrrs.append(0.0); ndcgs.append(0.0)
                    continue
            elif ood_mode == "logistic" and ood_model:
                xs = (np.array([best_vec, 1.0 if has_lex else 0.0]) - np.array(ood_model["mean"])) / np.array(ood_model["std"])
                p = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, float(xs @ np.array(ood_model["w"]) + ood_model["b"])))))
                if p < ood_model["val_threshold"]:
                    fns += 1
                    r1s.append(0.0); r3s.append(0.0); r5s.append(0.0); mrrs.append(0.0); ndcgs.append(0.0)
                    continue

        ql = case["query"].strip().lower()
        q_tokens = [tok for tok in re.split(r"[^a-z0-9]+", ql) if len(tok) >= 2]
        if strategy == "learned_pairwise" and learned_w is not None:
            X = _extract_product_features(case["query"], cands)
            scores = (X @ np.array(learned_w)).tolist()
            order = sorted(range(len(cands)), key=lambda i: scores[i], reverse=True)
            preds = [cands[i]["slug"] for i in order[:5]]
        else:
            scored = []
            for c in cands:
                vs = float(c["vector_score"])
                fs = float(c["fts_score"])
                if strategy == "keyword_only":
                    sc = fs if c["s_rnk"] is not None else -1.0
                elif strategy == "dense_only":
                    sc = vs if c["d_rnk"] is not None else -1.0
                elif strategy == "rrf_k60_62_38":
                    sc = (0.62 / (60 + c["d_rnk"]) if c["d_rnk"] is not None else 0.0) + (0.38 / (60 + c["s_rnk"]) if c["s_rnk"] is not None else 0.0)
                elif strategy == "hand_exact_rerank":
                    exact = 0.12 if (c["slug"].lower() == ql or c["is_like"] == 1) else 0.0
                    tl = c["title"].lower()
                    ov = (sum(1 for t in q_tokens if t in tl) / max(1, len(q_tokens))) if q_tokens else 0.0
                    sc = vs + exact + 0.04 * ov + (0.03 if c["title_sim"] >= 0.50 else 0.0)
                    sc *= (1.0 if int(c["stock_quantity"]) > 0 else 0.92)
                else:
                    raise ValueError(strategy)
                if sc > -0.5:
                    scored.append((c["slug"], sc))
            scored.sort(key=lambda x: x[1], reverse=True)
            preds = [s[0] for s in scored[:5]]

        def _rec(k: int) -> float:
            d = list(dict.fromkeys(preds[:k]))
            den = min(len(exp), k)
            return len(exp.intersection(d)) / den if den > 0 else 0.0

        def _mrr() -> float:
            for idx, s in enumerate(dict.fromkeys(preds[:5]), start=1):
                if s in exp:
                    return 1.0 / idx
            return 0.0

        def _ndcg() -> float:
            dedup = list(dict.fromkeys(preds[:5]))
            dcg = sum(1.0 / math.log2(i + 2) for i, s in enumerate(dedup) if s in exp)
            idcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(exp), 5)))
            return min(1.0, dcg / idcg) if idcg > 0 else 0.0

        r1s.append(_rec(1)); r3s.append(_rec(3)); r5s.append(_rec(5)); mrrs.append(_mrr()); ndcgs.append(_ndcg())
    return {
        "n": len(cases),
        "r1": round(statistics.mean(r1s), 4),
        "r3": round(statistics.mean(r3s), 4),
        "r5": round(statistics.mean(r5s), 4),
        "mrr": round(statistics.mean(mrrs), 4),
        "ndcg": round(statistics.mean(ndcgs), 4),
        "fn": fns,
    }


def _eval_ood_only(cases: list[dict[str, Any]], pools: dict[str, list[dict[str, Any]]], ood_mode: str, ood_model: dict[str, Any] | None = None) -> dict[str, Any]:
    rejected = 0
    for case in cases:
        cands = pools[case["id"]]
        if not cands:
            rejected += 1
            continue
        best_vec = max(c["vector_score"] for c in cands)
        has_lex = any((c["is_like"] == 1 or c["ts_rank"] > OOD_STRONG_TS_RANK or c["title_sim"] >= OOD_STRONG_TITLE_SIM) for c in cands)
        if ood_mode == "hard_gate":
            thr = OOD_VEC_THRESHOLD_WITH_LEX if has_lex else OOD_VEC_THRESHOLD_NO_LEX
            if best_vec < thr:
                rejected += 1
        elif ood_mode == "logistic" and ood_model:
            xs = (np.array([best_vec, 1.0 if has_lex else 0.0]) - np.array(ood_model["mean"])) / np.array(ood_model["std"])
            p = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, float(xs @ np.array(ood_model["w"]) + ood_model["b"])))))
            if p < ood_model["val_threshold"]:
                rejected += 1
    return {"n": len(cases), "rejected": rejected, "fp": len(cases) - rejected, "tnr": round(rejected / max(1, len(cases)), 4)}


def _eval_policy_strategy(
    cases: list[dict[str, Any]],
    pools: dict[str, list[dict[str, Any]]],
    strategy: str,
    pol_ood_thr: float | None = None,
) -> dict[str, Any]:
    h1, h3, mrrs = [], [], []
    fns = 0
    misses = []
    for case in cases:
        cands = pools[case["id"]]
        exp = set(case["expected_sections"])
        if pol_ood_thr is not None and cands:
            best_vec = max(c["vector_score"] for c in cands)
            has_lex = any((c["is_like"] == 1 or c["ts_rank"] > 0.04 or c["title_sim"] >= 0.35) for c in cands)
            if not has_lex and best_vec < pol_ood_thr:
                fns += 1
                h1.append(0.0); h3.append(0.0); mrrs.append(0.0)
                misses.append({"id": case["id"], "query": case["query"], "best_vec": round(best_vec, 4), "reason": "ood_fn"})
                continue
        ql = case["query"].strip().lower()
        q_tokens = [tok for tok in re.split(r"[^a-z0-9]+", ql) if len(tok) >= 3]
        scored = []
        for c in cands:
            vs = float(c["vector_score"])
            if strategy == "rrf_k60_62_38":
                sc = (0.62 / (60 + c["d_rnk"]) if c["d_rnk"] is not None else 0.0) + (0.38 / (60 + c["s_rnk"]) if c["s_rnk"] is not None else 0.0)
            elif strategy == "dense_only":
                sc = vs if c["d_rnk"] is not None else -1.0
            elif strategy == "exact_lex_rerank":
                sec_title = f"{c['title']} {c['section']}".lower()
                ov = (sum(1 for t in q_tokens if t in sec_title) / max(1, len(q_tokens))) if q_tokens else 0.0
                sc = vs + 0.06 * ov + (0.04 if c["is_like"] == 1 else 0.0) + (0.02 if c["ts_rank"] > 0.02 else 0.0)
            else:
                raise ValueError(strategy)
            if sc > -0.5:
                scored.append((c["section"], sc))
        scored.sort(key=lambda x: x[1], reverse=True)
        preds = [s[0] for s in scored[:4]]
        ok1 = 1.0 if preds[:1] and preds[0] in exp else 0.0
        ok3 = 1.0 if exp.intersection(preds[:3]) else 0.0
        m = next((1.0 / i for i, s in enumerate(preds[:4], start=1) if s in exp), 0.0)
        h1.append(ok1); h3.append(ok3); mrrs.append(m)
        if not ok1:
            misses.append({"id": case["id"], "top": preds[0] if preds else None, "expected": list(exp)})
    return {
        "n": len(cases),
        "hit1": round(statistics.mean(h1), 4),
        "hit3": round(statistics.mean(h3), 4),
        "mrr": round(statistics.mean(mrrs), 4),
        "fn": fns,
        "misses": misses[:6],
    }


async def run(args: argparse.Namespace) -> None:
    splits = validate_all_splits()

    if args.reindex:
        print("[REINDEX] Pass 1: incremental reindex against Neon PostgreSQL...", flush=True)
        async with async_session() as s:
            r1 = await reindex_all(s, force=False)
            print("  Pass 1:", r1, flush=True)
            r2 = await reindex_all(s, force=False)
            print("  Pass 2 (idempotency check):", r2, flush=True)
            stats = await get_index_stats(s)
            print("  Index stats:", stats, flush=True)
    else:
        r1 = r2 = stats = None

    cache = _load_json(VEC_CACHE_PATH) if VEC_CACHE_PATH.exists() else {}

    prod_groups = {
        "train_id": splits["train"]["product_cases"],
        "train_ood": splits["train"]["ood_train_cases"],
        "val_id": splits["ood_val"]["in_catalog"],
        "val_ood": splits["ood_val"]["out_of_catalog"],
        "v2_id": splits["v2"]["product_cases"],
        "v2_ood": splits["v2"]["no_result_cases"],
        "hard_id": splits["hard_test"]["product_cases"],
        "hard_ood": splits["hard_ood"]["out_of_catalog"],
    }
    pol_groups = {
        "pol_train": splits["train"]["policy_train_cases"],
        "pol_val_in": splits["pol_val"]["in_policy"],
        "pol_val_ood": splits["pol_val"]["out_of_policy"],
        "pol_test_in": splits["pol_v2"]["in_policy"],
        "pol_test_ood": splits["pol_v2"]["out_of_policy"],
    }

    all_queries = [c["query"] for g in prod_groups.values() for c in g] + [c["query"] for g in pol_groups.values() for c in g]
    _embed_missing(all_queries, cache)

    if V3_POOLS_PATH.exists() and not args.reindex and not args.refresh_pools:
        print(f"[POOLS] Loading cached Neon candidate pools from {V3_POOLS_PATH.name}", flush=True)
        pool_bundle = _load_json(V3_POOLS_PATH)
    else:
        print("[POOLS] Fetching fresh single-CTE Neon candidate pools for all 351 queries...", flush=True)
        prod_pools: dict[str, list[dict[str, Any]]] = {}
        pol_pools: dict[str, list[dict[str, Any]]] = {}
        async with async_session() as s:
            for gname, cases in prod_groups.items():
                for c in cases:
                    prod_pools[c["id"]] = await _fetch_product_pool(s, c, cache[c["query"].strip().lower()])
                print(f"  product pool {gname}: {len(cases)}", flush=True)
            for gname, cases in pol_groups.items():
                for c in cases:
                    pol_pools[c["id"]] = await _fetch_policy_pool(s, c["query"], cache[c["query"].strip().lower()])
                print(f"  policy pool {gname}: {len(cases)}", flush=True)
        pool_bundle = {"products": prod_pools, "policies": pol_pools}
        _save_json(V3_POOLS_PATH, pool_bundle)

    prod_pools = pool_bundle["products"]
    pol_pools = pool_bundle["policies"]

    # 1. Train Pairwise Logistic Ranker STRICTLY on train_id
    ranker = _train_pairwise_ranker(prod_groups["train_id"], prod_pools)
    w_learned = ranker["weights_scaled_to_vec"]
    print(f"\n[TRAINED RANKER] {ranker['train_pairs']} pairs, pairwise acc={ranker['train_pairwise_accuracy']}", flush=True)
    print(f"  weights (scaled to vec=1.0): {dict(zip(FEATURE_NAMES, w_learned))}", flush=True)

    # 2. Train Logistic OOD Classifier on train, select threshold on val ONLY
    def _ood_feat_list(cases):
        out = []
        for c in cases:
            cands = prod_pools[c["id"]]
            bv = max((x["vector_score"] for x in cands), default=0.0)
            hl = 1.0 if any((x["is_like"] == 1 or x["ts_rank"] > OOD_STRONG_TS_RANK or x["title_sim"] >= OOD_STRONG_TITLE_SIM) for x in cands) else 0.0
            out.append([bv, hl])
        return out

    ood_lr = _train_ood_logistic(
        _ood_feat_list(prod_groups["train_id"]),
        _ood_feat_list(prod_groups["train_ood"]),
        _ood_feat_list(prod_groups["val_id"]),
        _ood_feat_list(prod_groups["val_ood"]),
    )
    print(f"[TRAINED OOD LR] val_thr={ood_lr['val_threshold']} TPR={ood_lr['val_tpr']} TNR={ood_lr['val_tnr']} J={ood_lr['val_youden_j']}", flush=True)

    # 3. Calibrate Policy OOD threshold STRICTLY on pol_val ONLY
    pv_in_vecs = sorted(max((x["vector_score"] for x in pol_pools[c["id"]]), default=0.0) for c in pol_groups["pol_val_in"])
    pv_ood_vecs = sorted(max((x["vector_score"] for x in pol_pools[c["id"]]), default=0.0) for c in pol_groups["pol_val_ood"])
    best_pt, best_pj = 0.60, -1.0
    for t in np.linspace(0.45, 0.78, 67):
        tpr = sum(1 for v in pv_in_vecs if v >= t) / len(pv_in_vecs)
        tnr = sum(1 for v in pv_ood_vecs if v < t) / len(pv_ood_vecs)
        j = tpr + tnr - 1.0
        if j > best_pj:
            best_pj, best_pt = j, float(t)
    best_pt = round(best_pt, 3)
    print(f"[POLICY OOD CAL] val in_min={pv_in_vecs[0]:.4f}, ood_max={pv_ood_vecs[-1]:.4f} -> frozen thr={best_pt} (val J={best_pj:.4f})", flush=True)

    # 4. Evaluate ALL strategies fairly on every split (no test peeking!)
    prod_eval = {}
    for sname in ["keyword_only", "dense_only", "rrf_k60_62_38", "hand_exact_rerank", "learned_pairwise"]:
        prod_eval[sname] = {
            "train_id_60": _eval_product_strategy(prod_groups["train_id"], prod_pools, sname, w_learned),
            "val_id_20": _eval_product_strategy(prod_groups["val_id"], prod_pools, sname, w_learned),
            "v2_id_110_no_gate": _eval_product_strategy(prod_groups["v2_id"], prod_pools, sname, w_learned),
            "hard_id_24": _eval_product_strategy(prod_groups["hard_id"], prod_pools, sname, w_learned),
        }
    prod_eval["hand_exact_plus_hard_gate"] = {
        "v2_id_110": _eval_product_strategy(prod_groups["v2_id"], prod_pools, "hand_exact_rerank", ood_mode="hard_gate"),
        "hard_id_24": _eval_product_strategy(prod_groups["hard_id"], prod_pools, "hand_exact_rerank", ood_mode="hard_gate"),
    }
    prod_eval["learned_plus_logistic_ood"] = {
        "v2_id_110": _eval_product_strategy(prod_groups["v2_id"], prod_pools, "learned_pairwise", w_learned, ood_mode="logistic", ood_model=ood_lr),
        "hard_id_24": _eval_product_strategy(prod_groups["hard_id"], prod_pools, "learned_pairwise", w_learned, ood_mode="logistic", ood_model=ood_lr),
    }

    ood_eval = {
        "hard_gate_064_056": {
            "val_ood_20": _eval_ood_only(prod_groups["val_ood"], prod_pools, "hard_gate"),
            "v2_ood_6": _eval_ood_only(prod_groups["v2_ood"], prod_pools, "hard_gate"),
            "hard_ood_16": _eval_ood_only(prod_groups["hard_ood"], prod_pools, "hard_gate"),
        },
        "logistic_ood_lr": {
            "val_ood_20": _eval_ood_only(prod_groups["val_ood"], prod_pools, "logistic", ood_lr),
            "v2_ood_6": _eval_ood_only(prod_groups["v2_ood"], prod_pools, "logistic", ood_lr),
            "hard_ood_16": _eval_ood_only(prod_groups["hard_ood"], prod_pools, "logistic", ood_lr),
        },
    }

    pol_eval = {
        "rrf_k60_no_gate": {
            "pol_train_20": _eval_policy_strategy(pol_groups["pol_train"], pol_pools, "rrf_k60_62_38"),
            "pol_val_in_12": _eval_policy_strategy(pol_groups["pol_val_in"], pol_pools, "rrf_k60_62_38"),
            "pol_test_in_25": _eval_policy_strategy(pol_groups["pol_test_in"], pol_pools, "rrf_k60_62_38"),
        },
        "dense_only": {
            "pol_val_in_12": _eval_policy_strategy(pol_groups["pol_val_in"], pol_pools, "dense_only"),
            "pol_test_in_25": _eval_policy_strategy(pol_groups["pol_test_in"], pol_pools, "dense_only"),
        },
        "exact_lex_rerank_with_gate": {
            "pol_train_20": _eval_policy_strategy(pol_groups["pol_train"], pol_pools, "exact_lex_rerank", pol_ood_thr=best_pt),
            "pol_val_in_12": _eval_policy_strategy(pol_groups["pol_val_in"], pol_pools, "exact_lex_rerank", pol_ood_thr=best_pt),
            "pol_test_in_25": _eval_policy_strategy(pol_groups["pol_test_in"], pol_pools, "exact_lex_rerank", pol_ood_thr=best_pt),
        },
        "policy_ood_rejection": {
            "pol_val_ood_12": {
                "rejected": sum(1 for v in pv_ood_vecs if v < best_pt),
                "n": len(pv_ood_vecs),
                "tnr": round(sum(1 for v in pv_ood_vecs if v < best_pt) / len(pv_ood_vecs), 4),
            },
            "pol_test_ood_10": {
                "rejected": sum(
                    1 for c in pol_groups["pol_test_ood"]
                    if max((x["vector_score"] for x in pol_pools[c["id"]]), default=0.0) < best_pt
                ),
                "n": len(pol_groups["pol_test_ood"]),
                "tnr": round(
                    sum(
                        1 for c in pol_groups["pol_test_ood"]
                        if max((x["vector_score"] for x in pol_pools[c["id"]]), default=0.0) < best_pt
                    ) / len(pol_groups["pol_test_ood"]),
                    4,
                ),
            },
        },
    }

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "total_disjoint_queries": len(all_queries),
        "policy_chunks_total": len(POLICY_DOCUMENTS),
        "reindex_pass1": r1,
        "reindex_pass2_idempotency": r2,
        "index_stats": stats,
        "trained_pairwise_ranker": ranker,
        "trained_ood_logistic": ood_lr,
        "policy_ood_calibration": {
            "val_in_min": round(pv_in_vecs[0], 4),
            "val_in_p50": round(statistics.median(pv_in_vecs), 4),
            "val_ood_max": round(pv_ood_vecs[-1], 4),
            "val_ood_p50": round(statistics.median(pv_ood_vecs), 4),
            "frozen_threshold": best_pt,
            "val_youden_j": round(best_pj, 4),
        },
        "product_eval": prod_eval,
        "ood_eval": ood_eval,
        "policy_eval": pol_eval,
    }
    _save_json(REPORT_PATH, report)

    print("\n=== HELD-OUT PRODUCT SUMMARY ===", flush=True)
    for k, v in prod_eval.items():
        print(f"  {k}: {v}", flush=True)
    print("\n=== HELD-OUT OOD SUMMARY (22 unseen OOD!) ===", flush=True)
    for k, v in ood_eval.items():
        print(f"  {k}: {v}", flush=True)
    print("\n=== HELD-OUT POLICY SUMMARY (25 chunks + 10 unseen OOD!) ===", flush=True)
    for k, v in pol_eval.items():
        print(f"  {k}: {v}", flush=True)

    if args.export_weights:
        artifact = {
            "version": "3.0",
            "trained_at_utc": report["timestamp_utc"],
            "training_dataset": "evals/rag_train_dataset.json",
            "validation_datasets": ["evals/ood_validation_dataset.json", "evals/policy_ood_val.json"],
            "product_reranker": {
                "feature_names": FEATURE_NAMES,
                "weights": ranker["weights_scaled_to_vec"],
                "train_pairs": ranker["train_pairs"],
                "train_pairwise_accuracy": ranker["train_pairwise_accuracy"],
            },
            "product_ood_logistic": ood_lr,
            "policy_ood_threshold": best_pt,
        }
        _save_json(EXPORT_WEIGHTS_PATH, artifact)
        print(f"\n[EXPORT] Wrote trained artifact to {EXPORT_WEIGHTS_PATH}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reindex", action="store_true", help="Run 2-pass incremental Neon reindex first")
    parser.add_argument("--refresh-pools", action="store_true", help="Refetch Neon candidate pools even if cached")
    parser.add_argument("--export-weights", action="store_true", help="Export trained JSON artifact to app/ai/reranker_weights.json")
    asyncio.run(run(parser.parse_args()))
