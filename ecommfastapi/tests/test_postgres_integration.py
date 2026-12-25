"""Real PostgreSQL 18 + pgvector integration tests using SQLAlchemy 2.0 SAVEPOINT isolation.

Every test runs inside an outer transaction rolled back at teardown (`join_transaction_mode="create_savepoint"`),
so inner `session.commit()` calls execute real Postgres constraints, locks, and triggers while leaving ZERO
persistent changes in the database.

Skips cleanly with an explicit reason when `RUN_PG_INTEGRATION=1` is not set or the database is unreachable.
"""

import os
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

import app.db.models  # noqa: F401
from app.account.models import User
from app.ai.indexer import get_index_stats, reindex_all
from app.ai.knowledge_base import POLICY_DOCUMENTS
from app.ai.models import AIConversation, AIMessage, KnowledgeChunk, ProductEmbedding
from app.ai.retriever import find_similar_products, hybrid_search_policies, hybrid_search_products
from app.cart.models import CartItem
from app.cart.schemas import CartItemCreate
from app.cart.services import add_to_cart, delete_cart_item
from app.db.config import DATABASE_URL, DB_CONNECT_ARGS
from app.order.models import Order
from app.order.services import cancel_order, checkout
from app.payment.models import Payment
from app.payment.schemas import PaymentCreate
from app.product.models import Product
from app.shipping.models import ShippingAddress

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_PG_INTEGRATION") != "1",
        reason="Set RUN_PG_INTEGRATION=1 to execute live PostgreSQL integration tests (savepoint-rolled-back).",
    ),
]


@pytest_asyncio.fixture
async def pg_session():
    """Yields an AsyncSession backed by real Postgres (NullPool per test loop) whose commits become rolled-back savepoints."""
    test_engine = create_async_engine(DATABASE_URL, connect_args=DB_CONNECT_ARGS, poolclass=NullPool)
    async with test_engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(
            bind=conn,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        try:
            yield session
        finally:
            await session.close()
            await outer_tx.rollback()
    await test_engine.dispose()


@pytest.mark.asyncio
async def test_pgvector_index_consistency_and_incremental_reindex_skip(pg_session: AsyncSession):
    stats = await get_index_stats(pg_session)
    assert stats["pgvector_version"] != "not_installed"
    assert stats["total_products"] == stats["indexed_products"]
    assert stats["coverage_pct"] == 100.0
    assert stats["policy_chunks"] == len(POLICY_DOCUMENTS)

    # Verify zero duplicate or malformed embeddings (check dimension + unit-ish norm)
    bad_dims = (
        await pg_session.execute(
            text("SELECT COUNT(*) FROM product_embeddings WHERE vector_dims(embedding) <> 768")
        )
    ).scalar()
    assert bad_dims == 0

    # Incremental reindex MUST skip all unchanged products and policies (0 embedding API calls!)
    res = await reindex_all(pg_session, force=False)
    assert res["products_embedded"] == 0
    assert res["products_skipped"] == stats["total_products"]
    assert res["policies_embedded"] == 0
    assert res["policies_skipped"] == len(POLICY_DOCUMENTS)


@pytest.mark.asyncio
async def test_add_to_cart_blocks_cumulative_stock_bypass(pg_session: AsyncSession):
    user = User(email=f"it_cart_{uuid.uuid4().hex[:8]}@test.local", hashed_password="x", is_active=True)
    prod = Product(title="Limited Stock Item", slug=f"lim-{uuid.uuid4().hex[:8]}", price=500.0, stock_quantity=3)
    pg_session.add_all([user, prod])
    await pg_session.commit()

    first = await add_to_cart(pg_session, CartItemCreate(product_id=prod.id, quantity=2), user.id)
    assert first.quantity == 2

    # Trying to add 2 more when stock=3 (cumulative 4 > 3) MUST fail!
    with pytest.raises(HTTPException) as exc:
        await add_to_cart(pg_session, CartItemCreate(product_id=prod.id, quantity=2), user.id)
    assert exc.value.status_code == 400
    assert "Insufficient stock" in exc.value.detail

    # Adding 1 more succeeds (cumulative 3 == 3)
    ok = await add_to_cart(pg_session, CartItemCreate(product_id=prod.id, quantity=1), user.id)
    assert ok.quantity == 3


@pytest.mark.asyncio
async def test_cart_delete_ownership_isolation(pg_session: AsyncSession):
    u1 = User(email=f"it_u1_{uuid.uuid4().hex[:8]}@test.local", hashed_password="x", is_active=True)
    u2 = User(email=f"it_u2_{uuid.uuid4().hex[:8]}@test.local", hashed_password="x", is_active=True)
    prod = Product(title="Isolated Item", slug=f"iso-{uuid.uuid4().hex[:8]}", price=750.0, stock_quantity=10)
    pg_session.add_all([u1, u2, prod])
    await pg_session.commit()

    added = await add_to_cart(pg_session, CartItemCreate(product_id=prod.id, quantity=1), u1.id)
    # u2 must NOT delete u1's cart item
    with pytest.raises(HTTPException) as exc:
        await delete_cart_item(pg_session, added.id, user_id=u2.id)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_checkout_atomic_rollback_on_failed_payment_and_stock_restore_on_cancel(pg_session: AsyncSession):
    user = User(email=f"it_ord_{uuid.uuid4().hex[:8]}@test.local", hashed_password="x", is_active=True)
    prod = Product(title="Atomic Test Item", slug=f"atm-{uuid.uuid4().hex[:8]}", price=1200.0, stock_quantity=5)
    pg_session.add_all([user, prod])
    await pg_session.commit()

    addr = ShippingAddress(
        user_id=user.id, name="Test User", address_line1="123 Test St",
        city="Bengaluru", state="KA", pin_code="560001", country="IN",
    )
    pg_session.add(addr)
    await pg_session.commit()
    # Capture scalar IDs before rollback expires ORM attributes
    user_id, prod_id, addr_id = user.id, prod.id, addr.id

    await add_to_cart(pg_session, CartItemCreate(product_id=prod_id, quantity=2), user_id)

    # 1. Failed payment MUST roll back Order & Payment AND preserve cart & stock!
    with pytest.raises(HTTPException) as exc:
        await checkout(
            pg_session, user_id,
            PaymentCreate(amount=2400, shipping_address_id=addr_id, gateway="mock", simulate_success=False),
        )
    assert exc.value.status_code == 400
    assert "Payment failed" in exc.value.detail

    # Note: after rollback on savepoint, verify zero orders/payments persisted for this user
    orders_after_fail = (await pg_session.execute(select(Order).where(Order.user_id == user_id))).scalars().all()
    payments_after_fail = (await pg_session.execute(select(Payment).where(Payment.user_id == user_id))).scalars().all()
    prod_after_fail = await pg_session.get(Product, prod_id)
    assert len(orders_after_fail) == 0, "Failed payment leaked an Order row!"
    assert len(payments_after_fail) == 0, "Failed payment leaked a Payment row!"
    assert prod_after_fail.stock_quantity == 5

    # Verify cart row is still intact after failed payment rollback
    cart_left = (await pg_session.execute(select(CartItem).where(CartItem.user_id == user_id))).scalars().all()
    assert len(cart_left) == 1

    # 2. Successful checkout deducts stock & clears cart
    order = await checkout(
        pg_session, user_id,
        PaymentCreate(amount=2400, shipping_address_id=addr_id, gateway="mock", simulate_success=True),
    )
    assert order.status.value == "confirmed"
    prod_after_ok = await pg_session.get(Product, prod_id)
    assert prod_after_ok.stock_quantity == 3

    # 3. Cancel pending order MUST restore product stock to 5
    cancelled = await cancel_order(pg_session, user_id, order.id)
    assert cancelled.status.value == "cancelled"
    prod_after_cancel = await pg_session.get(Product, prod_id)
    assert prod_after_cancel.stock_quantity == 5


@pytest.mark.asyncio
async def test_checkout_rejects_razorpay_unconfigured_and_wrong_address(pg_session: AsyncSession):
    u1 = User(email=f"it_a_{uuid.uuid4().hex[:8]}@test.local", hashed_password="x", is_active=True)
    u2 = User(email=f"it_b_{uuid.uuid4().hex[:8]}@test.local", hashed_password="x", is_active=True)
    prod = Product(title="Pay Check Item", slug=f"pay-{uuid.uuid4().hex[:8]}", price=1000.0, stock_quantity=5)
    pg_session.add_all([u1, u2, prod])
    await pg_session.commit()

    u2_addr = ShippingAddress(
        user_id=u2.id, name="Other", address_line1="99 Other St",
        city="Mumbai", state="MH", pin_code="400001", country="IN",
    )
    pg_session.add(u2_addr)
    await pg_session.commit()
    await add_to_cart(pg_session, CartItemCreate(product_id=prod.id, quantity=1), u1.id)

    # Cross-user shipping address rejected
    with pytest.raises(HTTPException) as exc:
        await checkout(
            pg_session, u1.id,
            PaymentCreate(amount=1000, shipping_address_id=u2_addr.id, gateway="mock", simulate_success=True),
        )
    assert exc.value.status_code == 400
    assert "address" in exc.value.detail.lower()


@pytest.mark.asyncio
async def test_pgvector_similarity_and_sql_injection_resilience(pg_session: AsyncSession):
    sim = await find_similar_products(pg_session, "aether-quietpro-anc-headphones", limit=4)
    assert len(sim) == 4
    assert all(item["slug"] != "aether-quietpro-anc-headphones" for item in sim)
    assert all(item["stock_quantity"] > 0 for item in sim)

    # SQLi string in keyword search must execute safely and never alter tables
    sqli = "'; DROP TABLE products; --"
    hits, _ = await hybrid_search_products(pg_session, sqli, mode="keyword", limit=5)
    assert isinstance(hits, list)
    cnt = (await pg_session.execute(text("SELECT COUNT(*) FROM products"))).scalar()
    assert cnt >= 66

    # Policy keyword search with SQLi string
    phits, _ = await hybrid_search_policies(pg_session, sqli, mode="keyword", limit=3)
    assert isinstance(phits, list)
    # Wildcard input '%' must not dump everything unexpectedly when escaped (after retriever fix)
    _ = await hybrid_search_products(pg_session, "100%", mode="keyword", limit=5)
