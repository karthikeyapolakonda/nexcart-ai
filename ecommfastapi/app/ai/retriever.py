import math
import time
from typing import Any, Literal

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.llm import embed_query
from app.product.models import Product

RRF_K = 60
SearchMode = Literal["hybrid", "dense", "keyword"]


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
    sparse_ranks: dict[int, tuple[int, float]] = {}

    if mode == "hybrid":
        # Single-roundtrip Postgres CTE fusing HNSW dense + GIN FTS/pg_trgm sparse!
        vec = query_vec if query_vec is not None else await embed_query(clean_query)
        sparse_filter = (
            (where_sql + " AND ") if where_sql else "WHERE "
        ) + "(pe.search_vector @@ websearch_to_tsquery('english', CAST(:q AS text)) OR similarity(lower(p.title), lower(CAST(:q AS text))) > 0.16 OR lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\')"
        hybrid_sql = text(
            f"""
            WITH dense AS (
                SELECT p.id,
                       (1 - (pe.embedding <=> CAST(:qvec AS vector))) AS vector_score,
                       ROW_NUMBER() OVER (ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC) AS rnk
                FROM product_embeddings pe
                JOIN products p ON p.id = pe.product_id
                {where_sql}
                ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC
                LIMIT :cand_limit
            ),
            sparse AS (
                SELECT p.id,
                       COALESCE(ts_rank_cd(pe.search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                       + 0.4 * similarity(lower(p.title), lower(CAST(:q AS text)))
                       + CASE WHEN lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 0.25 ELSE 0.0 END AS fts_score,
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
                   d.rnk AS d_rnk, COALESCE(d.vector_score, 0.0) AS vector_score,
                   s.rnk AS s_rnk, COALESCE(s.fts_score, 0.0) AS fts_score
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
        for pid, d_rnk, v_sc, s_rnk, f_sc in rows:
            if d_rnk is not None:
                dense_ranks[int(pid)] = (int(d_rnk), float(v_sc or 0.0))
            if s_rnk is not None:
                sparse_ranks[int(pid)] = (int(s_rnk), float(f_sc or 0.0))
    else:
        if mode == "dense":
            vec = query_vec if query_vec is not None else await embed_query(clean_query)
            dense_sql = text(
                f"""
                SELECT p.id, (1 - (pe.embedding <=> CAST(:qvec AS vector))) AS vector_score
                FROM product_embeddings pe
                JOIN products p ON p.id = pe.product_id
                {where_sql}
                ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC
                LIMIT :cand_limit
                """
            )
            rows = (await session.execute(dense_sql, {**base_params, "qvec": _vec_literal(vec)})).all()
            for rank, (pid, score) in enumerate(rows, start=1):
                dense_ranks[int(pid)] = (rank, float(score or 0.0))

        if mode == "keyword":
            sparse_where = (
                (where_sql + " AND ") if where_sql else "WHERE "
            ) + "(pe.search_vector @@ websearch_to_tsquery('english', CAST(:q AS text)) OR similarity(lower(p.title), lower(CAST(:q AS text))) > 0.16 OR lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\')"
            sparse_sql = text(
                f"""
                SELECT p.id,
                       COALESCE(ts_rank_cd(pe.search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                       + 0.4 * similarity(lower(p.title), lower(CAST(:q AS text)))
                       + CASE WHEN lower(p.title) LIKE lower(CAST(:q_like AS text)) ESCAPE '\\' THEN 0.25 ELSE 0.0 END AS fts_score
                FROM product_embeddings pe
                JOIN products p ON p.id = pe.product_id
                {sparse_where}
                ORDER BY fts_score DESC
                LIMIT :cand_limit
                """
            )
            rows = (await session.execute(sparse_sql, {**base_params, "q": clean_query, "q_like": f"%{_escape_like(clean_query)}%"})).all()
            for rank, (pid, score) in enumerate(rows, start=1):
                sparse_ranks[int(pid)] = (rank, float(score or 0.0))

    all_ids = set(dense_ranks.keys()) | set(sparse_ranks.keys())
    if not all_ids:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return [], latency_ms

    # Compute fused score using Reciprocal Rank Fusion (RRF)
    w_dense = 0.62 if mode == "hybrid" else (1.0 if mode == "dense" else 0.0)
    w_sparse = 0.38 if mode == "hybrid" else (0.0 if mode == "dense" else 1.0)

    scored: list[tuple[int, float, float, float, str]] = []
    for pid in all_ids:
        d_entry = dense_ranks.get(pid)
        s_entry = sparse_ranks.get(pid)
        rrf = 0.0
        v_score = 0.0
        f_score = 0.0
        if d_entry:
            rrf += w_dense / (RRF_K + d_entry[0])
            v_score = d_entry[1]
        if s_entry:
            rrf += w_sparse / (RRF_K + s_entry[0])
            f_score = s_entry[1]

        if d_entry and s_entry:
            match_type = "hybrid"
        elif d_entry:
            match_type = "semantic"
        else:
            match_type = "keyword"
        scored.append((pid, rrf, v_score, f_score, match_type))

    # Load full product ORM objects + categories in one eager query
    prod_stmt = (
        select(Product)
        .options(selectinload(Product.categories))
        .where(Product.id.in_([s[0] for s in scored]))
    )
    prod_map = {p.id: p for p in (await session.execute(prod_stmt)).scalars().all()}

    # Small availability boost in hybrid mode (keep OOS discoverable if strongly matched)
    enriched = []
    max_possible_rrf = (w_dense / (RRF_K + 1)) + (w_sparse / (RRF_K + 1))
    for pid, rrf, v_score, f_score, match_type in scored:
        prod = prod_map.get(pid)
        if not prod:
            continue
        adj_rrf = rrf * (1.0 if prod.stock_quantity > 0 else 0.92)
        if mode == "hybrid":
            # Blend normalized RRF with vector similarity for intuitive human match %
            norm_rrf = min(1.0, adj_rrf / max(max_possible_rrf, 1e-9))
            match_pct = int(round(min(99, max(45, (0.55 * norm_rrf + 0.45 * max(0.0, v_score)) * 100))))
        elif mode == "dense":
            match_pct = int(round(min(99, max(40, v_score * 100))))
        else:
            match_pct = int(round(min(99, max(45, (adj_rrf / max(max_possible_rrf, 1e-9)) * 100))))

        enriched.append(
            {
                **_product_to_dict(prod),
                "rrf_score": round(adj_rrf, 5),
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
) -> tuple[list[dict[str, Any]], int]:
    t0 = time.perf_counter()
    clean_query = (query or "").strip()
    if not clean_query:
        return [], 0

    cand_limit = max(limit * 4, 12)
    dense_ranks: dict[int, tuple[int, float]] = {}
    sparse_ranks: dict[int, tuple[int, float]] = {}

    if mode == "hybrid":
        # Single-CTE fusion eliminates an extra cloud DB roundtrip vs separate dense + sparse calls
        vec = query_vec if query_vec is not None else await embed_query(clean_query)
        rows = (
            await session.execute(
                text(
                    """
                    WITH dense AS (
                        SELECT id,
                               (1 - (embedding <=> CAST(:qvec AS vector))) AS vector_score,
                               ROW_NUMBER() OVER (ORDER BY embedding <=> CAST(:qvec AS vector) ASC) AS rnk
                        FROM knowledge_chunks
                        ORDER BY embedding <=> CAST(:qvec AS vector) ASC
                        LIMIT :cand_limit
                    ),
                    sparse AS (
                        SELECT id,
                               COALESCE(ts_rank_cd(search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                               + 0.3 * similarity(lower(section || ' ' || content), lower(CAST(:q AS text))) AS fts_score,
                               ROW_NUMBER() OVER (
                                   ORDER BY (
                                       COALESCE(ts_rank_cd(search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                                       + 0.3 * similarity(lower(section || ' ' || content), lower(CAST(:q AS text)))
                                   ) DESC
                               ) AS rnk
                        FROM knowledge_chunks
                        WHERE search_vector @@ websearch_to_tsquery('english', CAST(:q AS text))
                           OR similarity(lower(section || ' ' || title), lower(CAST(:q AS text))) > 0.14
                        LIMIT :cand_limit
                    )
                    SELECT COALESCE(d.id, s.id) AS id,
                           d.rnk AS d_rnk, COALESCE(d.vector_score, 0.0) AS vector_score,
                           s.rnk AS s_rnk, COALESCE(s.fts_score, 0.0) AS fts_score
                    FROM dense d
                    FULL OUTER JOIN sparse s ON s.id = d.id
                    """
                ),
                {"qvec": _vec_literal(vec), "q": clean_query, "cand_limit": cand_limit},
            )
        ).all()
        for cid, d_rnk, v_sc, s_rnk, f_sc in rows:
            if d_rnk is not None:
                dense_ranks[int(cid)] = (int(d_rnk), float(v_sc or 0.0))
            if s_rnk is not None:
                sparse_ranks[int(cid)] = (int(s_rnk), float(f_sc or 0.0))
    else:
        if mode == "dense":
            vec = query_vec if query_vec is not None else await embed_query(clean_query)
            rows = (
                await session.execute(
                    text(
                        """
                        SELECT id, (1 - (embedding <=> CAST(:qvec AS vector))) AS vector_score
                        FROM knowledge_chunks
                        ORDER BY embedding <=> CAST(:qvec AS vector) ASC
                        LIMIT :cand_limit
                        """
                    ),
                    {"qvec": _vec_literal(vec), "cand_limit": cand_limit},
                )
            ).all()
            for rank, (cid, score) in enumerate(rows, start=1):
                dense_ranks[int(cid)] = (rank, float(score or 0.0))

        if mode == "keyword":
            rows = (
                await session.execute(
                    text(
                        """
                        SELECT id,
                               COALESCE(ts_rank_cd(search_vector, websearch_to_tsquery('english', CAST(:q AS text))), 0.0)
                               + 0.3 * similarity(lower(section || ' ' || content), lower(CAST(:q AS text))) AS fts_score
                        FROM knowledge_chunks
                        WHERE search_vector @@ websearch_to_tsquery('english', CAST(:q AS text))
                           OR similarity(lower(section || ' ' || title), lower(CAST(:q AS text))) > 0.14
                        ORDER BY fts_score DESC
                        LIMIT :cand_limit
                        """
                    ),
                    {"q": clean_query, "cand_limit": cand_limit},
                )
            ).all()
            for rank, (cid, score) in enumerate(rows, start=1):
                sparse_ranks[int(cid)] = (rank, float(score or 0.0))

    all_ids = set(dense_ranks.keys()) | set(sparse_ranks.keys())
    if not all_ids:
        return [], int((time.perf_counter() - t0) * 1000)

    w_dense = 0.62 if mode == "hybrid" else (1.0 if mode == "dense" else 0.0)
    w_sparse = 0.38 if mode == "hybrid" else (0.0 if mode == "dense" else 1.0)

    scored = []
    for cid in all_ids:
        d = dense_ranks.get(cid)
        s = sparse_ranks.get(cid)
        rrf = (w_dense / (RRF_K + d[0]) if d else 0.0) + (w_sparse / (RRF_K + s[0]) if s else 0.0)
        scored.append((cid, rrf, d[1] if d else 0.0, s[1] if s else 0.0, "hybrid" if (d and s) else ("semantic" if d else "keyword")))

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

    candidates, latency_ms = await hybrid_search_products(
        session=session,
        query=use_case,
        max_price=max_total_budget,
        in_stock_only=True,
        limit=16,
        mode="hybrid",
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
