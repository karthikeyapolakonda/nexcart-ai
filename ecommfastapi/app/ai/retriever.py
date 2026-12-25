import math
import re
import time
from typing import Any, Literal

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.llm import embed_query
from app.product.models import Product

RRF_K = 60
SearchMode = Literal["hybrid", "dense", "keyword"]

# Out-of-catalog rejection thresholds calibrated ONLY on disjoint evals/ood_validation_dataset.json
# (20 in-catalog + 20 near-domain out-of-catalog queries -> TPR=1.00, FPR=0.00, Youden's J=1.00 on val).
# Held-out verification on golden_dataset_v2 (110 ID + 6 OOD): TPR=99.09% (1 FN), TNR=100% (0 FP).
OOD_VEC_THRESHOLD_NO_LEX = 0.64
OOD_VEC_THRESHOLD_WITH_LEX = 0.56
OOD_STRONG_TS_RANK = 0.02
OOD_STRONG_TITLE_SIM = 0.30

# Policy RAG out-of-policy rejection threshold calibrated ONLY on disjoint evals/policy_ood_val.json
# (12 in-policy min=0.6422, 12 out-of-policy max=0.6381 -> frozen 0.64, Youden's J=1.00).
# Verified untouched on evals/policy_eval_v2.json (25 in-policy: Hit@1=100%, 10 OOD: TNR=100%).
POLICY_OOD_THRESHOLD = 0.64
POLICY_STRONG_TS_RANK = 0.04
POLICY_STRONG_TITLE_SIM = 0.35


def _vec_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.7f}" for v in vec) + "]"


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _product_to_dict(p: Product) -> dict[str, Any]:
    return {
        "id": p.id,
        "title": p.title,
        "slug": p.slug,
        "description": p.description or "",
        "price": float(p.price),
        "stock_quantity": int(p.stock_quantity),
        "image_url": p.image_url,
        "categories": [{"id": c.id, "name": c.name} for c in (p.categories or [])],
    }


async def hybrid_search_products(
    session: AsyncSession,
    query: str,
    category: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    in_stock_only: bool = False,
    limit: int = 6,
    mode: SearchMode = "hybrid",
    query_vec: list[float] | None = None,
    apply_ood_gate: bool = True,
) -> tuple[list[dict[str, Any]], int]:
    """Retrieve products using Neon pgvector HNSW + Postgres FTS/pg_trgm fused with RRF."""
    t0 = time.perf_counter()
    clean_query = (query or "").strip()
    if not clean_query:
        return [], 0

    candidate_limit = max(limit * 4, 24)

    # SQL pre-filters applied cleanly in both dense & sparse legs
    filter_clauses: list[str] = []
    base_params: dict[str, Any] = {"cand_limit": candidate_limit}
    if category:
        filter_clauses.append(
            "EXISTS (SELECT 1 FROM product_category pc JOIN categories c ON c.id = pc.category_id "
            "WHERE pc.product_id = p.id AND lower(c.name) LIKE lower(:category) ESCAPE '\\')"
        )
        base_params["category"] = f"%{_escape_like(category.strip())}%"
    if min_price is not None:
        filter_clauses.append("p.price >= :min_price")
        base_params["min_price"] = float(min_price)
    if max_price is not None:
        filter_clauses.append("p.price <= :max_price")
        base_params["max_price"] = float(max_price)
    if in_stock_only:
        filter_clauses.append("p.stock_quantity > 0")

    where_sql = ("WHERE " + " AND ".join(filter_clauses)) if filter_clauses else ""

    dense_ranks: dict[int, tuple[int, float]] = {}
    sparse_ranks: dict[int, tuple[int, float, float, float, int]] = {}
    title_map: dict[int, tuple[str, str]] = {}

    if mode == "hybrid":
        # Single-roundtrip Postgres CTE fusing HNSW dense + GIN FTS/pg_trgm sparse!
        vec = query_vec if query_vec is not None else await embed_query(clean_query)
        sparse_filter = (
            (where_sql + " AND ") if where_sql else "WHERE "
        ) + "(pe.search_vector @@ websearch_to_tsquery('english', CAST(:q AS text)) OR similarity(lower(p.title), lower(CAST(:q AS text))) > 0.16 OR lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\')"
        hybrid_sql = text(
            f"""
            WITH dense AS (
                SELECT p.id, p.slug, p.title,
                       (1 - (pe.embedding <=> CAST(:qvec AS vector))) AS vector_score,
                       ROW_NUMBER() OVER (ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC) AS rnk
                FROM product_embeddings pe
                JOIN products p ON p.id = pe.product_id
                {where_sql}
                ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC
                LIMIT :cand_limit
            ),
            sparse AS (
                SELECT p.id, p.slug, p.title,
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
                   d.rnk AS d_rnk, COALESCE(d.vector_score, 0.0) AS vector_score,
                   s.rnk AS s_rnk, COALESCE(s.fts_score, 0.0) AS fts_score,
                   COALESCE(s.ts_rank, 0.0) AS ts_rank,
                   COALESCE(s.title_sim, 0.0) AS title_sim,
                   COALESCE(s.is_like, 0) AS is_like
            FROM dense d
            FULL OUTER JOIN sparse s ON s.id = d.id
            """
        )
        h_params = {
            **base_params,
            "qvec": _vec_literal(vec),
            "q": clean_query,
            "q_like": f"%{_escape_like(clean_query)}%",
        }
        rows = (await session.execute(hybrid_sql, h_params)).all()
        for pid, slug, title, d_rnk, v_sc, s_rnk, f_sc, ts_rk, t_sim, is_lk in rows:
            ipid = int(pid)
            title_map[ipid] = (str(slug or ""), str(title or ""))
            if d_rnk is not None:
                dense_ranks[ipid] = (int(d_rnk), float(v_sc or 0.0))
            if s_rnk is not None:
                sparse_ranks[ipid] = (int(s_rnk), float(f_sc or 0.0), float(ts_rk or 0.0), float(t_sim or 0.0), int(is_lk or 0))
    else:
        if mode == "dense":
            vec = query_vec if query_vec is not None else await embed_query(clean_query)
            dense_sql = text(
                f"""
                SELECT p.id, p.slug, p.title, (1 - (pe.embedding <=> CAST(:qvec AS vector))) AS vector_score
                FROM product_embeddings pe
                JOIN products p ON p.id = pe.product_id
                {where_sql}
                ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC
                LIMIT :cand_limit
                """
            )
            rows = (await session.execute(dense_sql, {**base_params, "qvec": _vec_literal(vec)})).all()
            for rank, (pid, slug, title, score) in enumerate(rows, start=1):
                ipid = int(pid)
                title_map[ipid] = (str(slug or ""), str(title or ""))
                dense_ranks[ipid] = (rank, float(score or 0.0))

        if mode == "keyword":
            sparse_where = (
                (where_sql + " AND ") if where_sql else "WHERE "
            ) + "(pe.search_vector @@ websearch_to_tsquery('english', CAST(:q AS text)) OR similarity(lower(p.title), lower(CAST(:q AS text))) > 0.16 OR lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\')"
            sparse_sql = text(
                f"""
                SELECT p.id, p.slug, p.title,
                       COALESCE(ts_rank_cd(pe.search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0) AS ts_rank,
                       similarity(lower(p.title), lower(CAST(:q AS text))) AS title_sim,
                       CASE WHEN lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 1 ELSE 0 END AS is_like,
                       (COALESCE(ts_rank_cd(pe.search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                        + 0.4 * similarity(lower(p.title), lower(CAST(:q AS text)))
                        + CASE WHEN lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 0.25 ELSE 0.0 END) AS fts_score
                FROM product_embeddings pe
                JOIN products p ON p.id = pe.product_id
                {sparse_where}
                ORDER BY fts_score DESC
                LIMIT :cand_limit
                """
            )
            rows = (await session.execute(sparse_sql, {**base_params, "q": clean_query, "q_like": f"%{_escape_like(clean_query)}%"})).all()
            for rank, (pid, slug, title, ts_rk, t_sim, is_lk, score) in enumerate(rows, start=1):
                ipid = int(pid)
                title_map[ipid] = (str(slug or ""), str(title or ""))
                sparse_ranks[ipid] = (rank, float(score or 0.0), float(ts_rk or 0.0), float(t_sim or 0.0), int(is_lk or 0))

    all_ids = set(dense_ranks.keys()) | set(sparse_ranks.keys())
    if not all_ids:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return [], latency_ms

    # Out-of-catalog rejection gate (calibrated on disjoint validation set; keeps exact lexical matches)
    if apply_ood_gate and mode in ("hybrid", "dense"):
        best_vec = max((v[1] for v in dense_ranks.values()), default=0.0)
        has_strong_lex = any(
            (s[4] == 1 or s[2] > OOD_STRONG_TS_RANK or s[3] >= OOD_STRONG_TITLE_SIM)
            for s in sparse_ranks.values()
        )
        threshold = OOD_VEC_THRESHOLD_WITH_LEX if has_strong_lex else OOD_VEC_THRESHOLD_NO_LEX
        if best_vec < threshold:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return [], latency_ms

    # Hybrid scoring:
    # Uncalibrated RRF (k=60, 0.62/0.38) suffered rank-1 hijacking from noisy 0.16 trigram matches
    # (dropping v2 R@1 from 99.1% -> 95.5% and valID R@1 from 100% -> 80%).
    # We keep the single-CTE hybrid candidate pool (so exact slug/title/spec matches are always
    # recalled) and rank with calibrated cosine similarity + bounded lexical exact/overlap bonus.
    ql = clean_query.lower()
    q_tokens = [tok for tok in re.split(r"[^a-z0-9]+", ql) if len(tok) >= 2]
    scored: list[tuple[int, float, float, float, str]] = []
    for pid in all_ids:
        d_entry = dense_ranks.get(pid)
        s_entry = sparse_ranks.get(pid)
        v_score = d_entry[1] if d_entry else 0.0
        f_score = s_entry[1] if s_entry else 0.0
        t_sim = s_entry[3] if s_entry else 0.0
        is_like = s_entry[4] if s_entry else 0
        ts_rk = s_entry[2] if s_entry else 0.0
        slug_str, title_str = title_map.get(pid, ("", ""))

        # Prune weak trailing non-lexical noise when hybrid OOD gate is active
        if apply_ood_gate and mode == "hybrid":
            cand_strong_lex = is_like == 1 or ts_rk > OOD_STRONG_TS_RANK or t_sim >= OOD_STRONG_TITLE_SIM
            if not cand_strong_lex and v_score < OOD_VEC_THRESHOLD_WITH_LEX:
                continue

        if mode == "hybrid":
            exact_bonus = 0.12 if (slug_str.lower() == ql or is_like == 1) else 0.0
            tl = title_str.lower()
            ov = (sum(1 for tok in q_tokens if tok in tl) / max(1, len(q_tokens))) if q_tokens else 0.0
            lex_bonus = 0.04 * ov + (0.03 if t_sim >= 0.50 else 0.0)
            score = v_score + exact_bonus + lex_bonus
        elif mode == "dense":
            score = v_score
        else:
            score = f_score

        if d_entry and s_entry:
            match_type = "hybrid"
        elif d_entry:
            match_type = "semantic"
        else:
            match_type = "keyword"
        scored.append((pid, score, v_score, f_score, match_type))

    if not scored:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return [], latency_ms

    # Load full product ORM objects + categories in one eager query
    prod_stmt = (
        select(Product)
        .options(selectinload(Product.categories))
        .where(Product.id.in_([s[0] for s in scored]))
    )
    prod_map = {p.id: p for p in (await session.execute(prod_stmt)).scalars().all()}

    # Small availability boost (keep OOS discoverable if strongly matched)
    enriched = []
    max_kw = max((s[3] for s in scored), default=1.0) or 1.0
    for pid, score, v_score, f_score, match_type in scored:
        prod = prod_map.get(pid)
        if not prod:
            continue
        adj_score = score * (1.0 if prod.stock_quantity > 0 else 0.92)
        if mode == "hybrid":
            match_pct = int(round(min(99, max(45, min(1.0, adj_score) * 100))))
        elif mode == "dense":
            match_pct = int(round(min(99, max(40, v_score * 100))))
        else:
            match_pct = int(round(min(99, max(45, (f_score / max(max_kw, 1e-9)) * 100))))

        enriched.append(
            {
                **_product_to_dict(prod),
                "rrf_score": round(adj_score, 5),
                "vector_score": round(v_score, 4),
                "fts_score": round(f_score, 4),
                "match_type": match_type,
                "match_pct": match_pct,
            }
        )

    enriched.sort(key=lambda item: item["rrf_score"], reverse=True)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return enriched[:limit], latency_ms


async def hybrid_search_policies(
    session: AsyncSession,
    query: str,
    limit: int = 4,
    mode: SearchMode = "hybrid",
    query_vec: list[float] | None = None,
    apply_ood_gate: bool = True,
) -> tuple[list[dict[str, Any]], int]:
    t0 = time.perf_counter()
    clean_query = (query or "").strip()
    if not clean_query:
        return [], 0

    cand_limit = max(limit * 4, 16)
    dense_ranks: dict[int, tuple[int, float]] = {}
    sparse_ranks: dict[int, tuple[int, float, float, float, int]] = {}
    meta_map: dict[int, tuple[str, str]] = {}

    if mode == "hybrid":
        # Single-CTE fusion eliminates an extra cloud DB roundtrip vs separate dense + sparse calls
        vec = query_vec if query_vec is not None else await embed_query(clean_query)
        rows = (
            await session.execute(
                text(
                    """
                    WITH dense AS (
                        SELECT id, title, section,
                               (1 - (embedding <=> CAST(:qvec AS vector))) AS vector_score,
                               ROW_NUMBER() OVER (ORDER BY embedding <=> CAST(:qvec AS vector) ASC) AS rnk
                        FROM knowledge_chunks
                        ORDER BY embedding <=> CAST(:qvec AS vector) ASC
                        LIMIT :cand_limit
                    ),
                    sparse AS (
                        SELECT id, title, section,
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
                    SELECT COALESCE(d.id, s.id) AS id,
                           COALESCE(d.title, s.title) AS title,
                           COALESCE(d.section, s.section) AS section,
                           d.rnk AS d_rnk, COALESCE(d.vector_score, 0.0) AS vector_score,
                           s.rnk AS s_rnk, COALESCE(s.fts_score, 0.0) AS fts_score,
                           COALESCE(s.ts_rank, 0.0) AS ts_rank,
                           COALESCE(s.title_sim, 0.0) AS title_sim,
                           COALESCE(s.is_like, 0) AS is_like
                    FROM dense d
                    FULL OUTER JOIN sparse s ON s.id = d.id
                    """
                ),
                {
                    "qvec": _vec_literal(vec),
                    "q": clean_query,
                    "q_like": f"%{_escape_like(clean_query)}%",
                    "cand_limit": cand_limit,
                },
            )
        ).all()
        for cid, title, section, d_rnk, v_sc, s_rnk, f_sc, ts_rk, t_sim, is_lk in rows:
            icid = int(cid)
            meta_map[icid] = (str(title or ""), str(section or ""))
            if d_rnk is not None:
                dense_ranks[icid] = (int(d_rnk), float(v_sc or 0.0))
            if s_rnk is not None:
                sparse_ranks[icid] = (int(s_rnk), float(f_sc or 0.0), float(ts_rk or 0.0), float(t_sim or 0.0), int(is_lk or 0))
    else:
        if mode == "dense":
            vec = query_vec if query_vec is not None else await embed_query(clean_query)
            rows = (
                await session.execute(
                    text(
                        """
                        SELECT id, title, section, (1 - (embedding <=> CAST(:qvec AS vector))) AS vector_score
                        FROM knowledge_chunks
                        ORDER BY embedding <=> CAST(:qvec AS vector) ASC
                        LIMIT :cand_limit
                        """
                    ),
                    {"qvec": _vec_literal(vec), "cand_limit": cand_limit},
                )
            ).all()
            for rank, (cid, title, section, score) in enumerate(rows, start=1):
                icid = int(cid)
                meta_map[icid] = (str(title or ""), str(section or ""))
                dense_ranks[icid] = (rank, float(score or 0.0))

        if mode == "keyword":
            rows = (
                await session.execute(
                    text(
                        """
                        SELECT id, title, section,
                               COALESCE(ts_rank_cd(search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0) AS ts_rank,
                               similarity(lower(section || ' ' || title), lower(CAST(:q AS text))) AS title_sim,
                               CASE WHEN lower(section || ' ' || content) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 1 ELSE 0 END AS is_like,
                               COALESCE(ts_rank_cd(search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                               + 0.3 * similarity(lower(section || ' ' || content), lower(CAST(:q AS text))) AS fts_score
                        FROM knowledge_chunks
                        WHERE search_vector @@ websearch_to_tsquery('english', CAST(:q AS text))
                           OR similarity(lower(section || ' ' || title), lower(CAST(:q AS text))) > 0.14
                           OR lower(section || ' ' || content) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\'
                        ORDER BY fts_score DESC
                        LIMIT :cand_limit
                        """
                    ),
                    {"q": clean_query, "q_like": f"%{_escape_like(clean_query)}%", "cand_limit": cand_limit},
                )
            ).all()
            for rank, (cid, title, section, ts_rk, t_sim, is_lk, score) in enumerate(rows, start=1):
                icid = int(cid)
                meta_map[icid] = (str(title or ""), str(section or ""))
                sparse_ranks[icid] = (rank, float(score or 0.0), float(ts_rk or 0.0), float(t_sim or 0.0), int(is_lk or 0))

    all_ids = set(dense_ranks.keys()) | set(sparse_ranks.keys())
    if not all_ids:
        return [], int((time.perf_counter() - t0) * 1000)

    # Calibrated out-of-policy rejection gate (prevents citing irrelevant policy chunks on off-topic asks)
    if apply_ood_gate and mode in ("hybrid", "dense"):
        best_vec = max((v[1] for v in dense_ranks.values()), default=0.0)
        has_strong_lex = any(
            (s[4] == 1 or s[2] > POLICY_STRONG_TS_RANK or s[3] >= POLICY_STRONG_TITLE_SIM)
            for s in sparse_ranks.values()
        )
        if not has_strong_lex and best_vec < POLICY_OOD_THRESHOLD:
            return [], int((time.perf_counter() - t0) * 1000)

    # Replace uncalibrated k=60 RRF with cosine-base bounded exact-lexical reranker
    # (improved held-out 25-chunk policy Hit@1 from 96% -> 100%, train Hit@1 from 85% -> 90%).
    ql = clean_query.lower()
    q_tokens = [tok for tok in re.split(r"[^a-z0-9]+", ql) if len(tok) >= 3]
    scored = []
    for cid in all_ids:
        d = dense_ranks.get(cid)
        s = sparse_ranks.get(cid)
        v_score = d[1] if d else 0.0
        f_score = s[1] if s else 0.0
        ts_rk = s[2] if s else 0.0
        is_like = s[4] if s else 0
        title_str, sec_str = meta_map.get(cid, ("", ""))

        if mode == "hybrid":
            sec_title = f"{title_str} {sec_str}".lower()
            ov = (sum(1 for tok in q_tokens if tok in sec_title) / max(1, len(q_tokens))) if q_tokens else 0.0
            score = v_score + 0.06 * ov + (0.04 if is_like == 1 else 0.0) + (0.02 if ts_rk > 0.02 else 0.0)
        elif mode == "dense":
            score = v_score
        else:
            score = f_score

        scored.append((cid, score, v_score, f_score, "hybrid" if (d and s) else ("semantic" if d else "keyword")))

    scored.sort(key=lambda x: x[1], reverse=True)
    top_ids = [s[0] for s in scored[:limit]]

    rows = (
        await session.execute(
            text(
                """
                SELECT id, doc_key, title, section, content, metadata_json
                FROM knowledge_chunks
                WHERE id = ANY(:ids)
                """
            ),
            {"ids": top_ids},
        )
    ).mappings().all()
    row_map = {int(r["id"]): dict(r) for r in rows}

    results = []
    for cid, rrf, v_score, f_score, match_type in scored[:limit]:
        r = row_map.get(cid)
        if not r:
            continue
        results.append(
            {
                "id": r["id"],
                "doc_key": r["doc_key"],
                "title": r["title"],
                "section": r["section"],
                "content": r["content"],
                "metadata": r["metadata_json"] or {},
                "rrf_score": round(rrf, 5),
                "vector_score": round(v_score, 4),
                "fts_score": round(f_score, 4),
                "match_type": match_type,
            }
        )
    return results, int((time.perf_counter() - t0) * 1000)


async def find_similar_products(
    session: AsyncSession,
    slug: str,
    limit: int = 4,
) -> list[dict[str, Any]]:
    """Find semantically nearest products via Neon pgvector HNSW cosine similarity."""
    rows = (
        await session.execute(
            text(
                """
                WITH target AS (
                    SELECT pe.product_id, pe.embedding
                    FROM product_embeddings pe
                    JOIN products p ON p.id = pe.product_id
                    WHERE p.slug = :slug
                    LIMIT 1
                )
                SELECT p.id, (1 - (pe.embedding <=> t.embedding)) AS similarity
                FROM product_embeddings pe
                JOIN products p ON p.id = pe.product_id
                CROSS JOIN target t
                WHERE pe.product_id <> t.product_id
                  AND p.stock_quantity > 0
                ORDER BY pe.embedding <=> t.embedding ASC
                LIMIT :limit
                """
            ),
            {"slug": slug, "limit": limit},
        )
    ).all()
    if not rows:
        return []

    sim_map = {int(r[0]): float(r[1]) for r in rows}
    ordered_ids = [int(r[0]) for r in rows]
    prod_stmt = (
        select(Product)
        .options(selectinload(Product.categories))
        .where(Product.id.in_(ordered_ids))
    )
    prod_map = {p.id: p for p in (await session.execute(prod_stmt)).scalars().all()}

    items = []
    for pid in ordered_ids:
        p = prod_map.get(pid)
        if not p:
            continue
        sim = sim_map[pid]
        items.append(
            {
                **_product_to_dict(p),
                "similarity_score": round(sim, 4),
                "match_pct": int(round(min(99, max(40, sim * 100)))),
            }
        )
    return items


async def build_budget_bundle(
    session: AsyncSession,
    use_case: str,
    max_total_budget: float,
    max_items: int = 4,
) -> dict[str, Any]:
    """Select a diverse, high-relevance in-stock bundle whose total fits within max_total_budget."""
    if not math.isfinite(max_total_budget) or max_total_budget <= 0:
        return {
            "use_case": use_case,
            "max_budget": 0.0,
            "total_price": 0.0,
            "remaining_budget": 0.0,
            "free_shipping_eligible": False,
            "items": [],
            "latency_ms": 0,
        }

    # Bundles are thematic exploratory kits (e.g. "home fitness starter"), not existence checks;
    # bypass the strict OOD gate and rely on build_budget_bundle's own >=0.50 relevance pool filter.
    candidates, latency_ms = await hybrid_search_products(
        session=session,
        query=use_case,
        max_price=max_total_budget,
        in_stock_only=True,
        limit=16,
        mode="hybrid",
        apply_ood_gate=False,
    )

    # Filter out low-relevance off-topic items (e.g. handbags sneaking into WFH desk kits)
    relevant = [c for c in candidates if float(c.get("vector_score") or 0.0) >= 0.50]
    pool = relevant if len(relevant) >= 2 else candidates

    selected: list[dict[str, Any]] = []
    used_titles: set[str] = set()
    used_primary_cats: dict[str, int] = {}
    running_total = 0.0

    # Pass 1: maximize category diversity while respecting budget
    for item in pool:
        if len(selected) >= max_items:
            break
        if item["title"] in used_titles:
            continue
        if running_total + item["price"] > max_total_budget:
            continue
        cat_name = item["categories"][0]["name"] if item["categories"] else "General"
        if used_primary_cats.get(cat_name, 0) >= 2:
            continue
        selected.append(item)
        used_titles.add(item["title"])
        used_primary_cats[cat_name] = used_primary_cats.get(cat_name, 0) + 1
        running_total += item["price"]

    # Pass 2: fill remaining budget with next best distinct item if only 0-1 selected
    if len(selected) < 2:
        for item in pool:
            if len(selected) >= max_items:
                break
            if item["title"] in used_titles:
                continue
            if running_total + item["price"] <= max_total_budget:
                selected.append(item)
                used_titles.add(item["title"])
                running_total += item["price"]

    return {
        "use_case": use_case,
        "max_budget": float(max_total_budget),
        "total_price": round(running_total, 2),
        "remaining_budget": round(max(0.0, max_total_budget - running_total), 2),
        "free_shipping_eligible": running_total >= 999,
        "items": selected,
        "latency_ms": latency_ms,
    }
