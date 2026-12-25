import hashlib
import logging
import time

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.config import ai_settings
from app.ai.knowledge_base import POLICY_DOCUMENTS
from app.ai.llm import embed_document, embed_documents_batch
from app.ai.models import KnowledgeChunk, ProductEmbedding
from app.product.models import Product

logger = logging.getLogger(__name__)


def _sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _vec_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.7f}" for v in vec) + "]"


def build_product_embedding_text(product: Product) -> str:
    """Build deterministic semantic embedding text WITHOUT volatile numeric stock counts
    so normal order/cart stock decrements do not invalidate SHA-256 hashes or waste embed quota.
    """
    categories = ", ".join(c.name for c in (product.categories or [])) or "General"
    price_val = int(round(product.price))
    if price_val < 2000:
        tier = "Budget friendly"
    elif price_val < 7000:
        tier = "Mid-range"
    elif price_val < 20000:
        tier = "Premium"
    else:
        tier = "Flagship"

    return (
        f"Product: {product.title}\n"
        f"Categories: {categories}\n"
        f"Price: INR {price_val} ({tier})\n"
        f"Description: {product.description or 'No description provided.'}"
    )


async def upsert_product_embedding(
    session: AsyncSession,
    product: Product,
    force: bool = False,
) -> bool:
    """Incrementally embed and upsert a single product. Returns True if newly embedded."""
    content_text = build_product_embedding_text(product)
    content_hash = _sha256(f"{ai_settings.gemini_embedding_model}|{content_text}")

    existing = await session.get(ProductEmbedding, product.id)
    if existing and existing.content_hash == content_hash and not force:
        return False

    vector = await embed_document(content_text)
    categories_text = " ".join(c.name for c in (product.categories or []))

    await session.execute(
        text(
            """
            INSERT INTO product_embeddings (
                product_id, content_text, content_hash, embedding,
                search_vector, embedding_model, updated_at
            )
            VALUES (
                :product_id, :content_text, :content_hash, CAST(:embedding AS vector),
                setweight(to_tsvector('english', coalesce(:title, '')), 'A') ||
                setweight(to_tsvector('english', coalesce(:categories, '')), 'A') ||
                setweight(to_tsvector('english', coalesce(:description, '')), 'B'),
                :embedding_model, NOW()
            )
            ON CONFLICT (product_id) DO UPDATE SET
                content_text = EXCLUDED.content_text,
                content_hash = EXCLUDED.content_hash,
                embedding = EXCLUDED.embedding,
                search_vector = EXCLUDED.search_vector,
                embedding_model = EXCLUDED.embedding_model,
                updated_at = NOW()
            """
        ),
        {
            "product_id": product.id,
            "content_text": content_text,
            "content_hash": content_hash,
            "embedding": _vec_literal(vector),
            "title": product.title,
            "categories": categories_text,
            "description": product.description or "",
            "embedding_model": ai_settings.gemini_embedding_model,
        },
    )
    await session.commit()
    return True


async def reindex_all(session: AsyncSession, force: bool = False) -> dict:
    """Incrementally index all products and store policy KB chunks into Neon pgvector."""
    t0 = time.perf_counter()

    # 1. Products
    prod_stmt = select(Product).options(selectinload(Product.categories)).order_by(Product.id)
    products = list((await session.execute(prod_stmt)).scalars().all())

    existing_prod_rows = await session.execute(
        select(ProductEmbedding.product_id, ProductEmbedding.content_hash)
    )
    existing_prod_hashes = {row[0]: row[1] for row in existing_prod_rows.all()}

    to_embed_products: list[tuple[Product, str, str]] = []
    products_skipped = 0
    for p in products:
        content_text = build_product_embedding_text(p)
        chash = _sha256(f"{ai_settings.gemini_embedding_model}|{content_text}")
        if not force and existing_prod_hashes.get(p.id) == chash:
            products_skipped += 1
        else:
            to_embed_products.append((p, content_text, chash))

    if to_embed_products:
        vectors = await embed_documents_batch([item[1] for item in to_embed_products])
        for (p, content_text, chash), vec in zip(to_embed_products, vectors):
            categories_text = " ".join(c.name for c in (p.categories or []))
            await session.execute(
                text(
                    """
                    INSERT INTO product_embeddings (
                        product_id, content_text, content_hash, embedding,
                        search_vector, embedding_model, updated_at
                    )
                    VALUES (
                        :product_id, :content_text, :content_hash, CAST(:embedding AS vector),
                        setweight(to_tsvector('english', coalesce(:title, '')), 'A') ||
                        setweight(to_tsvector('english', coalesce(:categories, '')), 'A') ||
                        setweight(to_tsvector('english', coalesce(:description, '')), 'B'),
                        :embedding_model, NOW()
                    )
                    ON CONFLICT (product_id) DO UPDATE SET
                        content_text = EXCLUDED.content_text,
                        content_hash = EXCLUDED.content_hash,
                        embedding = EXCLUDED.embedding,
                        search_vector = EXCLUDED.search_vector,
                        embedding_model = EXCLUDED.embedding_model,
                        updated_at = NOW()
                    """
                ),
                {
                    "product_id": p.id,
                    "content_text": content_text,
                    "content_hash": chash,
                    "embedding": _vec_literal(vec),
                    "title": p.title,
                    "categories": categories_text,
                    "description": p.description or "",
                    "embedding_model": ai_settings.gemini_embedding_model,
                },
            )
        await session.commit()

    # 2. Policy Knowledge Base chunks
    existing_kb_rows = await session.execute(select(KnowledgeChunk.content_hash))
    existing_kb_hashes = {row[0] for row in existing_kb_rows.all()}

    to_embed_kb: list[tuple[int, dict, str, str]] = []
    desired_kb_hashes: set[str] = set()
    policies_skipped = 0
    for idx, doc in enumerate(POLICY_DOCUMENTS):
        full_text = f"{doc['title']} - {doc['section']}\n{doc['content']}"
        chash = _sha256(f"{ai_settings.gemini_embedding_model}|{full_text}")
        desired_kb_hashes.add(chash)
        if not force and chash in existing_kb_hashes:
            policies_skipped += 1
        else:
            to_embed_kb.append((idx, doc, full_text, chash))

    if to_embed_kb:
        vectors = await embed_documents_batch([item[2] for item in to_embed_kb])
        import json

        for (idx, doc, full_text, chash), vec in zip(to_embed_kb, vectors):
            await session.execute(
                text(
                    """
                    INSERT INTO knowledge_chunks (
                        doc_key, title, section, chunk_index, content,
                        content_hash, embedding, search_vector, metadata_json, updated_at
                    )
                    VALUES (
                        :doc_key, :title, :section, :chunk_index, :content,
                        :content_hash, CAST(:embedding AS vector),
                        setweight(to_tsvector('english', coalesce(CAST(:title_tsv AS text), '')), 'A') ||
                        setweight(to_tsvector('english', coalesce(CAST(:section_tsv AS text), '')), 'A') ||
                        setweight(to_tsvector('english', coalesce(CAST(:content_tsv AS text), '')), 'B'),
                        CAST(:metadata_json AS jsonb), NOW()
                    )
                    ON CONFLICT (content_hash) DO UPDATE SET
                        embedding = EXCLUDED.embedding,
                        search_vector = EXCLUDED.search_vector,
                        metadata_json = EXCLUDED.metadata_json,
                        updated_at = NOW()
                    """
                ),
                {
                    "doc_key": doc["doc_key"],
                    "title": doc["title"],
                    "section": doc["section"],
                    "title_tsv": doc["title"],
                    "section_tsv": doc["section"],
                    "content_tsv": doc["content"],
                    "chunk_index": idx,
                    "content": doc["content"],
                    "content_hash": chash,
                    "embedding": _vec_literal(vec),
                    "metadata_json": json.dumps(doc.get("metadata") or {}),
                },
            )
        await session.commit()

    # Prune orphaned policy chunks no longer present in POLICY_DOCUMENTS (avoids zombie RAG chunks)
    stale_hashes = existing_kb_hashes - desired_kb_hashes
    policies_pruned = 0
    if stale_hashes:
        del_res = await session.execute(
            text("DELETE FROM knowledge_chunks WHERE content_hash = ANY(:hashes)"),
            {"hashes": list(stale_hashes)},
        )
        policies_pruned = int(del_res.rowcount or 0)
        await session.commit()

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "products_total": len(products),
        "products_embedded": len(to_embed_products),
        "products_skipped": products_skipped,
        "policies_total": len(POLICY_DOCUMENTS),
        "policies_embedded": len(to_embed_kb),
        "policies_skipped": policies_skipped,
        "policies_pruned": policies_pruned,
        "elapsed_ms": elapsed_ms,
        "embedding_model": ai_settings.gemini_embedding_model,
        "dimensions": ai_settings.gemini_embedding_dim,
    }


async def get_index_stats(session: AsyncSession) -> dict:
    total_products = (await session.execute(text("SELECT COUNT(*) FROM products"))).scalar() or 0
    indexed_products = (
        await session.execute(text("SELECT COUNT(*) FROM product_embeddings"))
    ).scalar() or 0
    policy_chunks = (
        await session.execute(text("SELECT COUNT(*) FROM knowledge_chunks"))
    ).scalar() or 0
    vector_ver = (
        await session.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
    ).scalar_one_or_none()

    return {
        "total_products": int(total_products),
        "indexed_products": int(indexed_products),
        "coverage_pct": round((indexed_products / total_products) * 100, 1) if total_products else 100.0,
        "policy_chunks": int(policy_chunks),
        "embedding_model": ai_settings.gemini_embedding_model,
        "dimensions": ai_settings.gemini_embedding_dim,
        "pgvector_version": vector_ver or "not_installed",
    }
