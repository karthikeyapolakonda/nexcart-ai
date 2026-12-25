"""Complete 9-tool matrix unit tests for AI agent tool dispatcher (mocked DB/retrieval layer).

Note: These tests validate tool dispatch contracts, auth checks, malformed args, error recovery,
and card-suppression logic deterministically. Real PostgreSQL integration is tested separately in
tests/test_checkout_and_cart_transactions.py.
"""

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.account.models import User
from app.ai.tools import ExecutionState, TOOL_DECLARATIONS, execute_tool


def _user(uid=2):
    return User(id=uid, email="demo@nexcart.ai", hashed_password="x", is_active=True, is_admin=False, is_verified=True)


SAMPLE_PROD = {
    "id": 1,
    "title": "Aether QuietPro ANC Headphones",
    "slug": "aether-quietpro-anc-headphones",
    "description": "Over-ear ANC headphones",
    "price": 11999.0,
    "stock_quantity": 18,
    "image_url": "/products/aether-quietpro-anc-headphones.webp",
    "categories": [{"id": 1, "name": "Audio"}],
    "rrf_score": 0.016,
    "vector_score": 0.72,
    "fts_score": 1.1,
    "match_type": "hybrid",
    "match_pct": 88,
}


def test_exactly_fourteen_tools_declared():
    names = [t.name for t in TOOL_DECLARATIONS]
    assert len(names) == 14
    assert len(set(names)) == 14
    for expected in [
        "find_similar_products",
        "update_cart_quantity",
        "get_my_addresses",
        "add_shipping_address",
        "place_order",
    ]:
        assert expected in names


@pytest.mark.asyncio
async def test_all_private_tools_reject_guest_users():
    private_tools = [
        ("get_cart_summary", {}),
        ("add_to_cart", {"product_id": 1, "quantity": 1}),
        ("update_cart_quantity", {"product_id": 1, "quantity": 2}),
        ("remove_from_cart", {"product_id": 1}),
        ("get_my_addresses", {}),
        ("add_shipping_address", {"name": "A", "address_line1": "1 St", "city": "Blr", "state": "KA", "pin_code": "560001"}),
        ("place_order", {"confirm": False}),
        ("get_my_orders", {}),
        ("cancel_my_order", {"order_id": 1}),
    ]
    for name, args in private_tools:
        st = ExecutionState()
        res = await execute_tool(name, args, AsyncMock(), user=None, state=st)
        assert "AUTHENTICATION_REQUIRED" in res.get("error", "")
        assert st.tool_traces[-1]["ok"] is False


@pytest.mark.asyncio
async def test_hybrid_search_tool_valid_empty_and_failure():
    st = ExecutionState()
    with patch("app.ai.tools.hybrid_search_products", new=AsyncMock(return_value=([SAMPLE_PROD], 12))):
        res = await execute_tool("hybrid_search_products", {"query": "headphones", "limit": 99}, AsyncMock(), None, st)
        assert len(res["items"]) == 1
        assert res["items"][0]["cite_tag"] == "P1"
        assert st.tool_traces[-1]["ok"] is True

    # Empty result
    st2 = ExecutionState()
    with patch("app.ai.tools.hybrid_search_products", new=AsyncMock(return_value=([], 5))):
        res = await execute_tool("hybrid_search_products", {"query": "unobtainium"}, AsyncMock(), None, st2)
        assert res["items"] == []
        assert st2.tool_traces[-1]["ok"] is True

    # DB/provider failure recovers cleanly without raising
    st3 = ExecutionState()
    with patch("app.ai.tools.hybrid_search_products", new=AsyncMock(side_effect=RuntimeError("db timeout"))):
        res = await execute_tool("hybrid_search_products", {"query": "headphones"}, AsyncMock(), None, st3)
        assert "db timeout" in res["error"]
        assert st3.tool_traces[-1]["ok"] is False


@pytest.mark.asyncio
async def test_compare_and_bundle_and_policy_tools():
    # compare_products with fallback hybrid search
    st = ExecutionState()
    session = AsyncMock()
    no_exact = MagicMock()
    no_exact.scalar_one_or_none.return_value = None
    session.execute.return_value = no_exact

    p2 = {**SAMPLE_PROD, "id": 2, "title": "PulseBuds", "slug": "pulsebuds-air-lite-earbuds", "price": 2999.0}
    with patch("app.ai.tools.hybrid_search_products", new=AsyncMock(side_effect=[([SAMPLE_PROD], 8), ([p2], 9)])):
        res = await execute_tool("compare_products", {"product_queries": ["Aether", "PulseBuds"]}, session, None, st)
        assert len(res["products"]) == 2
        assert st.cards_payload()["products"] == []  # suppressed when comparison >= 2
        assert len(st.cards_payload()["comparison"]) == 2

    # build_budget_bundle
    st_b = ExecutionState()
    bundle_out = {
        "use_case": "WFH", "max_budget": 15000.0, "total_price": 11999.0,
        "remaining_budget": 3001.0, "free_shipping_eligible": True,
        "items": [SAMPLE_PROD], "latency_ms": 14,
    }
    with patch("app.ai.tools.build_budget_bundle", new=AsyncMock(return_value=bundle_out)):
        res = await execute_tool("build_budget_bundle", {"use_case": "WFH", "max_total_budget": 15000}, AsyncMock(), None, st_b)
        assert res["total_price_inr"] == 11999
        assert st_b.cards_payload()["products"] == []  # suppressed when bundle present

    # search_store_policies
    st_p = ExecutionState()
    chunk = {"id": 1, "doc_key": "returns_refunds", "title": "Returns", "section": "14-Day", "content": "14 days", "rrf_score": 0.016, "vector_score": 0.8, "fts_score": 0.9, "match_type": "hybrid"}
    with patch("app.ai.tools.hybrid_search_policies", new=AsyncMock(return_value=([chunk], 6))):
        res = await execute_tool("search_store_policies", {"query": "returns"}, AsyncMock(), None, st_p)
        assert res["chunks"][0]["cite_tag"] == "S1"


@pytest.mark.asyncio
async def test_cart_and_order_tools_malformed_args_and_errors():
    u = _user()
    # Missing required product_id
    st = ExecutionState()
    res = await execute_tool("add_to_cart", {}, AsyncMock(), u, st)
    assert "error" in res and not st.tool_traces[-1]["ok"]

    # Non-numeric order_id
    st2 = ExecutionState()
    res = await execute_tool("cancel_my_order", {"order_id": "abc"}, AsyncMock(), u, st2)
    assert "error" in res and not st2.tool_traces[-1]["ok"]

    # Cancel failure (already shipped) surfaces error cleanly
    st3 = ExecutionState()
    with patch("app.ai.tools.cancel_order", new=AsyncMock(side_effect=HTTPException(400, "Only orders with pending shipping status can be cancelled"))):
        res = await execute_tool("cancel_my_order", {"order_id": 5}, AsyncMock(), u, st3)
        assert "pending" in res["error"] and not st3.tool_traces[-1]["ok"]

    # Unknown tool
    st4 = ExecutionState()
    res = await execute_tool("drop_database", {}, AsyncMock(), u, st4)
    assert "Unknown tool" in res["error"] and not st4.tool_traces[-1]["ok"]


@pytest.mark.asyncio
async def test_concurrent_tool_calls_safe():
    st = ExecutionState()
    with patch("app.ai.tools.hybrid_search_products", new=AsyncMock(return_value=([SAMPLE_PROD], 5))):
        results = await asyncio.gather(
            *[execute_tool("hybrid_search_products", {"query": f"q{i}"}, AsyncMock(), None, st) for i in range(5)]
        )
        assert len(results) == 5
        assert len(st.tool_traces) == 5
        assert all(t["ok"] for t in st.tool_traces)


@pytest.mark.asyncio
async def test_add_and_remove_cart_and_order_lookup_success():
    u = _user()
    fake_added = SimpleNamespace(product_id=1, product_title="Aether", quantity=1, price=11999.0, total=11999.0)
    fake_summary = SimpleNamespace(
        items=[SimpleNamespace(price=11999.0, total=11999.0)],
        total_quantity=1, total_price=11999.0,
        model_dump=lambda: {"items": [], "total_quantity": 1, "total_price": 11999.0},
    )
    st = ExecutionState()
    with patch("app.ai.tools.add_to_cart", new=AsyncMock(return_value=fake_added)), \
         patch("app.ai.tools.list_user_cart", new=AsyncMock(return_value=fake_summary)):
        res = await execute_tool("add_to_cart", {"product_id": 1, "quantity": 1}, AsyncMock(), u, st)
        assert res["product_id"] == 1
        assert st.cart_updated is True
        assert st.cards_payload()["products"] == []

    # get_cart_summary
    st_c = ExecutionState()
    with patch("app.ai.tools.list_user_cart", new=AsyncMock(return_value=fake_summary)):
        res = await execute_tool("get_cart_summary", {}, AsyncMock(), u, st_c)
        assert res["total_quantity"] == 1

    # remove_from_cart when item not found
    st_r = ExecutionState()
    session = AsyncMock()
    empty_res = MagicMock()
    empty_res.scalar_one_or_none.return_value = None
    session.execute.return_value = empty_res
    res = await execute_tool("remove_from_cart", {"product_id": 999}, session, u, st_r)
    assert "not in your cart" in res["error"]

    # get_my_orders
    st_o = ExecutionState()
    fake_order = SimpleNamespace(
        id=10, status=SimpleNamespace(value="confirmed"),
        shipping_status=SimpleNamespace(status=SimpleNamespace(value="pending")),
        total_price=11999.0, created_at=datetime.now(timezone.utc),
        orderitems=[SimpleNamespace(product=SimpleNamespace(title="Aether"), quantity=1, price=11999.0)],
    )
    o_res = MagicMock()
    o_res.scalars.return_value.all.return_value = [fake_order]
    session.execute.return_value = o_res
    res = await execute_tool("get_my_orders", {}, session, u, st_o)
    assert len(res["orders"]) == 1
    assert res["orders"][0]["shipping_status"] == "pending"


@pytest.mark.asyncio
async def test_add_to_cart_resolves_product_by_name():
    u = _user()
    fake_added = SimpleNamespace(product_id=1, product_title="Aether QuietPro ANC Headphones", quantity=2, price=11999.0, total=23998.0)
    fake_summary = SimpleNamespace(
        items=[SimpleNamespace(price=11999.0, total=23998.0)],
        total_quantity=2, total_price=23998.0,
        model_dump=lambda: {"items": [], "total_quantity": 2, "total_price": 23998.0},
    )
    session = AsyncMock()
    no_exact = MagicMock()
    no_exact.scalar_one_or_none.return_value = None
    session.execute.return_value = no_exact

    st = ExecutionState()
    with patch("app.ai.tools.hybrid_search_products", new=AsyncMock(return_value=([SAMPLE_PROD], 10))), \
         patch("app.ai.tools.add_to_cart", new=AsyncMock(return_value=fake_added)) as mock_add, \
         patch("app.ai.tools.list_user_cart", new=AsyncMock(return_value=fake_summary)):
        res = await execute_tool("add_to_cart", {"product_name": "Aether headphones", "quantity": 2}, session, u, st)
        assert res["product_id"] == 1
        assert res["quantity"] == 2
        assert st.cart_updated is True
        assert mock_add.call_args.args[1].product_id == 1


@pytest.mark.asyncio
async def test_place_order_preview_never_mutates_and_confirm_executes_checkout():
    u = _user()
    addr = SimpleNamespace(
        id=7, user_id=u.id, name="Karthik Demo", address_line1="42 Indiranagar",
        address_line2=None, city="Bengaluru", state="Karnataka", pin_code="560038", country="India",
    )
    cart_summary = SimpleNamespace(
        items=[SimpleNamespace(product_title="Aether", quantity=1, price=11999.0, total=11999.0)],
        total_quantity=1, total_price=11999.0,
        model_dump=lambda: {"items": [{"product_title": "Aether", "quantity": 1, "price": 11999.0, "total": 11999.0}], "total_quantity": 1, "total_price": 11999.0},
    )
    created_order = SimpleNamespace(
        id=42, status=SimpleNamespace(value="confirmed"), total_price=11999.0, created_at=datetime.now(timezone.utc),
    )

    # Step 1: confirm=False MUST NOT call checkout()
    st_preview = ExecutionState()
    with patch("app.ai.tools.list_user_cart", new=AsyncMock(return_value=cart_summary)), \
         patch("app.ai.tools.list_user_shipping_addresses", new=AsyncMock(return_value=[addr])), \
         patch("app.ai.tools.checkout", new=AsyncMock(return_value=created_order)) as mock_checkout:
        prev = await execute_tool("place_order", {"confirm": False}, AsyncMock(), u, st_preview)
        assert prev["confirmation_required"] is True
        assert prev["order_total_inr"] == 11999
        assert "mock" in prev["payment_method"].lower()
        assert mock_checkout.await_count == 0
        assert st_preview.order_placed is False

    # Step 2: confirm=True executes atomic checkout() and clears cart state
    st_confirm = ExecutionState()
    with patch("app.ai.tools.list_user_cart", new=AsyncMock(return_value=cart_summary)), \
         patch("app.ai.tools.list_user_shipping_addresses", new=AsyncMock(return_value=[addr])), \
         patch("app.ai.tools.checkout", new=AsyncMock(return_value=created_order)) as mock_checkout:
        done = await execute_tool("place_order", {"confirm": True}, AsyncMock(), u, st_confirm)
        assert done["order_id"] == 42
        assert done["order_url"] == "/user/order/42"
        assert mock_checkout.await_count == 1
        assert st_confirm.order_placed is True
        assert st_confirm.cart_updated is True


@pytest.mark.asyncio
async def test_update_cart_quantity_and_address_and_similar_tools():
    u = _user()
    # update_cart_quantity rejects out-of-range
    st_bad = ExecutionState()
    r_bad = await execute_tool("update_cart_quantity", {"product_id": 1, "quantity": 25}, AsyncMock(), u, st_bad)
    assert "0 and 20" in r_bad["error"]

    # add_shipping_address saves validated address
    addr = SimpleNamespace(
        id=9, user_id=u.id, name="Demo", address_line1="10 MG Road",
        address_line2=None, city="Hyderabad", state="Telangana", pin_code="500001", country="India",
    )
    st_addr = ExecutionState()
    with patch("app.ai.tools.create_shipping_address", new=AsyncMock(return_value=addr)):
        r_addr = await execute_tool(
            "add_shipping_address",
            {"name": "Demo", "address_line1": "10 MG Road", "city": "Hyderabad", "state": "Telangana", "pin_code": "500001"},
            AsyncMock(), u, st_addr,
        )
        assert r_addr["address"]["city"] == "Hyderabad"

    # find_similar_products registers [P1]
    st_sim = ExecutionState()
    with patch("app.ai.tools.find_similar_products", new=AsyncMock(return_value=[{**SAMPLE_PROD, "similarity_score": 0.81}])):
        r_sim = await execute_tool("find_similar_products", {"product_slug": "pulsebuds-air-lite-earbuds"}, AsyncMock(), None, st_sim)
        assert r_sim["items"][0]["cite_tag"] == "P1"
        assert st_sim.products[0]["id"] == 1
