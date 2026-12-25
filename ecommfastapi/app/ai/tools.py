import contextlib
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from google.genai import types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.account.models import User
from app.ai.retriever import (
    build_budget_bundle,
    find_similar_products,
    hybrid_search_policies,
    hybrid_search_products,
)
from app.cart.models import CartItem
from app.cart.schemas import CartItemCreate
from app.cart.services import add_to_cart, delete_cart_item, list_user_cart
from app.order.models import Order, OrderItem
from app.order.services import cancel_order, checkout
from app.payment.schemas import PaymentCreate
from app.product.models import Product
from app.shipping.models import ShippingAddress
from app.shipping.schemas import ShippingAddressCreate
from app.shipping.services import create_shipping_address, list_user_shipping_addresses

TOOL_DECLARATIONS: list[types.FunctionDeclaration] = [
    types.FunctionDeclaration(
        name="hybrid_search_products",
        description=(
            "Search NexCart's live product catalog using Hybrid RAG (pgvector semantic similarity + "
            "Postgres full-text search fused with Reciprocal Rank Fusion). Use for ANY product discovery, "
            "recommendation, gift idea, category, or price-filtered request."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "query": types.Schema(
                    type=types.Type.STRING,
                    description="Semantic natural language search query describing what the user wants.",
                ),
                "category": types.Schema(
                    type=types.Type.STRING,
                    description="Optional category name filter (e.g., Audio, Electronics, Workspaces, Fitness & Outdoors, Home & Living, Accessories).",
                ),
                "min_price": types.Schema(
                    type=types.Type.NUMBER,
                    description="Optional minimum price in INR.",
                ),
                "max_price": types.Schema(
                    type=types.Type.NUMBER,
                    description="Optional maximum price in INR.",
                ),
                "in_stock_only": types.Schema(
                    type=types.Type.BOOLEAN,
                    description="If true, only return products currently in stock.",
                ),
                "limit": types.Schema(
                    type=types.Type.INTEGER,
                    description="Max results to return (1-8, default 5).",
                ),
            },
            required=["query"],
        ),
    ),
    types.FunctionDeclaration(
        name="compare_products",
        description=(
            "Compare 2 to 4 products side by side on price, availability, categories, and key specifications. "
            "Pass product names, keywords, or slugs."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "product_queries": types.Schema(
                    type=types.Type.ARRAY,
                    items=types.Schema(type=types.Type.STRING),
                    description="List of 2 to 4 product names or slugs to compare.",
                ),
            },
            required=["product_queries"],
        ),
    ),
    types.FunctionDeclaration(
        name="build_budget_bundle",
        description=(
            "Assemble a complementary multi-item bundle from in-stock NexCart products that fits strictly "
            "within the shopper's total INR budget (e.g., WFH desk setup under ₹15000)."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "use_case": types.Schema(
                    type=types.Type.STRING,
                    description="Use case or theme for the bundle (e.g., 'work from home coding setup', 'travel audio kit', 'home fitness starter').",
                ),
                "max_total_budget": types.Schema(
                    type=types.Type.NUMBER,
                    description="Maximum total budget in INR for all items combined.",
                ),
                "max_items": types.Schema(
                    type=types.Type.INTEGER,
                    description="Maximum number of items in the bundle (2-5, default 4).",
                ),
            },
            required=["use_case", "max_total_budget"],
        ),
    ),
    types.FunctionDeclaration(
        name="search_store_policies",
        description=(
            "Search NexCart's authoritative policy and help-center knowledge base (shipping, delivery, "
            "14-day returns, refunds, warranty, payments, failed checkout rollback, cancellation rules, privacy, care)."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "query": types.Schema(
                    type=types.Type.STRING,
                    description="Natural language question about store policies or guidance.",
                ),
            },
            required=["query"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_cart_summary",
        description="Read the authenticated shopper's live shopping cart items, quantities, and total INR price.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="find_similar_products",
        description=(
            "Find semantically similar in-stock alternatives to a specific product (by slug or product name). "
            "Great for 'show me alternatives', 'something similar', or replacing an out-of-stock item."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "product_slug": types.Schema(
                    type=types.Type.STRING,
                    description="Exact product slug if known.",
                ),
                "product_name": types.Schema(
                    type=types.Type.STRING,
                    description="Product title or description if slug is unknown.",
                ),
                "limit": types.Schema(
                    type=types.Type.INTEGER,
                    description="Max alternatives to return (1-6, default 4).",
                ),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="add_to_cart",
        description=(
            "Add a specific product to the authenticated shopper's cart. Accept either numeric product_id "
            "OR product_name/slug (automatically resolved from catalog). Always verifies stock atomically."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "product_id": types.Schema(
                    type=types.Type.INTEGER,
                    description="Numeric product ID from catalog search results (optional if product_name given).",
                ),
                "product_name": types.Schema(
                    type=types.Type.STRING,
                    description="Product title or slug if product_id is not already known.",
                ),
                "quantity": types.Schema(
                    type=types.Type.INTEGER,
                    description="Quantity to add (1-20, default 1).",
                ),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="update_cart_quantity",
        description=(
            "Set the exact quantity (0-20) of an item already in the authenticated shopper's cart. "
            "Passing quantity=0 removes the item. Accepts product_id OR product_name."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "product_id": types.Schema(
                    type=types.Type.INTEGER,
                    description="Numeric product ID in cart (optional if product_name given).",
                ),
                "product_name": types.Schema(
                    type=types.Type.STRING,
                    description="Product name in cart if product_id is not known.",
                ),
                "quantity": types.Schema(
                    type=types.Type.INTEGER,
                    description="New exact quantity (0 removes item; max 20).",
                ),
            },
            required=["quantity"],
        ),
    ),
    types.FunctionDeclaration(
        name="remove_from_cart",
        description="Remove a product from the authenticated shopper's cart by product_id OR product_name.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "product_id": types.Schema(
                    type=types.Type.INTEGER,
                    description="Numeric product ID to remove from cart.",
                ),
                "product_name": types.Schema(
                    type=types.Type.STRING,
                    description="Product title in cart if product_id is not known.",
                ),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="get_my_addresses",
        description="List all saved shipping addresses for the authenticated shopper (including address_id).",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="add_shipping_address",
        description="Save a new shipping address for the authenticated shopper for checkout.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "name": types.Schema(type=types.Type.STRING, description="Recipient full name."),
                "address_line1": types.Schema(type=types.Type.STRING, description="Street address / building / flat."),
                "address_line2": types.Schema(type=types.Type.STRING, description="Landmark or area (optional)."),
                "city": types.Schema(type=types.Type.STRING, description="City name."),
                "state": types.Schema(type=types.Type.STRING, description="State name."),
                "pin_code": types.Schema(type=types.Type.STRING, description="6-digit Indian pin code."),
                "country": types.Schema(type=types.Type.STRING, description="Country (default 'India')."),
            },
            required=["name", "address_line1", "city", "state", "pin_code"],
        ),
    ),
    types.FunctionDeclaration(
        name="place_order",
        description=(
            "Place an atomic checkout order for the authenticated shopper's current cart using the demo Mock Payment Gateway. "
            "SAFETY: ALWAYS call with confirm=false FIRST to preview items, total INR, shipping address, and mock payment notice. "
            "ONLY call with confirm=true after the shopper explicitly confirms placing the order in a subsequent message."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "shipping_address_id": types.Schema(
                    type=types.Type.INTEGER,
                    description="Optional saved shipping_address_id. If omitted, uses the shopper's default saved address.",
                ),
                "confirm": types.Schema(
                    type=types.Type.BOOLEAN,
                    description="false (default) previews order without charging/mutating; true executes atomic checkout.",
                ),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="get_my_orders",
        description=(
            "Look up the authenticated shopper's own placed orders, items, payment status, and live shipping status. "
            "Optionally filter by a specific order_id."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "order_id": types.Schema(
                    type=types.Type.INTEGER,
                    description="Optional specific order ID to inspect.",
                ),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="cancel_my_order",
        description=(
            "Cancel one of the authenticated shopper's orders ONLY if its shipping status is 'pending'. "
            "Always confirm order_id is owned by the current user."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "order_id": types.Schema(
                    type=types.Type.INTEGER,
                    description="Numeric order ID to cancel.",
                ),
            },
            required=["order_id"],
        ),
    ),
]

GEMINI_TOOLS = [types.Tool(function_declarations=TOOL_DECLARATIONS)]


@dataclass
class ExecutionState:
    products: list[dict[str, Any]] = field(default_factory=list)
    seen_product_ids: set[int] = field(default_factory=set)
    comparison: list[dict[str, Any]] = field(default_factory=list)
    bundle: dict[str, Any] | None = None
    orders: list[dict[str, Any]] = field(default_factory=list)
    cart: dict[str, Any] | None = None
    citations: list[dict[str, Any]] = field(default_factory=list)
    tool_traces: list[dict[str, Any]] = field(default_factory=list)
    retrieval_latency_ms: int = 0
    top_similarity_score: float | None = None
    retrieved_prices: set[int] = field(default_factory=set)
    valid_citations: set[str] = field(default_factory=set)
    cart_updated: bool = False
    order_placed: bool = False
    product_tag_counter: int = 0
    policy_tag_counter: int = 0

    def register_product(self, item: dict[str, Any]) -> str:
        pid = int(item["id"])
        self.retrieved_prices.add(int(round(float(item["price"]))))
        if pid in self.seen_product_ids:
            for existing in self.products:
                if existing["id"] == pid:
                    return existing.get("cite_tag", "P1")
        self.product_tag_counter += 1
        tag = f"P{self.product_tag_counter}"
        self.valid_citations.add(tag)
        self.seen_product_ids.add(pid)
        enriched = {**item, "cite_tag": tag}
        self.products.append(enriched)
        self.citations.append(
            {
                "tag": tag,
                "kind": "product",
                "title": item["title"],
                "slug": item["slug"],
                "snippet": (item.get("description") or "")[:180],
                "price": item["price"],
                "rrf_score": item.get("rrf_score"),
                "vector_score": item.get("vector_score"),
                "fts_score": item.get("fts_score"),
                "match_type": item.get("match_type"),
            }
        )
        return tag

    def register_policy(self, chunk: dict[str, Any]) -> str:
        for existing in self.citations:
            if existing.get("kind") == "policy" and existing.get("chunk_id") == chunk["id"]:
                return existing["tag"]
        self.policy_tag_counter += 1
        tag = f"S{self.policy_tag_counter}"
        self.valid_citations.add(tag)
        self.citations.append(
            {
                "tag": tag,
                "kind": "policy",
                "chunk_id": chunk["id"],
                "title": chunk["title"],
                "section": chunk["section"],
                "snippet": chunk["content"][:220],
                "rrf_score": chunk.get("rrf_score"),
                "vector_score": chunk.get("vector_score"),
                "fts_score": chunk.get("fts_score"),
                "match_type": chunk.get("match_type"),
            }
        )
        return tag

    def cards_payload(self) -> dict[str, Any]:
        # Only render inline discovery product cards when searching directly
        # (never duplicate bundle/comparison tables, cart updates, or order lookups!)
        suppress_products = (
            self.cart_updated
            or self.cart is not None
            or self.bundle is not None
            or len(self.comparison) >= 2
            or len(self.orders) > 0
        )
        return {
            "products": [] if suppress_products else self.products[:4],
            "comparison": self.comparison[:4] if len(self.comparison) >= 2 else [],
            "bundle": self.bundle,
            "orders": self.orders[:5],
            "cart": self.cart,
        }

    def has_evidence(self) -> bool:
        return bool(self.citations or self.orders or self.cart or self.bundle)


def _friendly_tool_summary(name: str, result: dict[str, Any]) -> str:
    if result.get("error"):
        return result["error"][:100]
    if name == "hybrid_search_products":
        return f"Found {len(result.get('items', []))} matching products"
    if name == "find_similar_products":
        return f"Found {len(result.get('items', []))} similar alternatives"
    if name == "compare_products":
        return f"Comparing {len(result.get('products', []))} products side by side"
    if name == "build_budget_bundle":
        return f"Built {len(result.get('items', []))}-item bundle (₹{int(result.get('total_price', 0)):,})"
    if name == "search_store_policies":
        return f"Retrieved {len(result.get('chunks', []))} policy citations"
    if name == "get_cart_summary":
        return f"Cart has {result.get('total_quantity', 0)} item(s)"
    if name == "add_to_cart":
        return f"Added {result.get('quantity', 1)}× {result.get('product_title', 'item')} to cart"
    if name == "update_cart_quantity":
        return "Updated cart item quantity"
    if name == "remove_from_cart":
        return "Removed item from cart"
    if name == "get_my_addresses":
        return f"Loaded {len(result.get('addresses', []))} saved address(es)"
    if name == "add_shipping_address":
        return "Saved new shipping address"
    if name == "place_order":
        if result.get("confirmation_required"):
            return "Prepared checkout preview (awaiting confirmation)"
        return f"Placed order #{result.get('order_id', '')} (₹{int(result.get('total_price_inr', 0)):,})"
    if name == "get_my_orders":
        return f"Loaded {len(result.get('orders', []))} order(s)"
    if name == "cancel_my_order":
        return f"Cancelled order #{result.get('order_id', '')}"
    return "Done"


def _serialize_address(addr: ShippingAddress) -> dict[str, Any]:
    return {
        "id": addr.id,
        "name": addr.name,
        "address_line1": addr.address_line1,
        "address_line2": addr.address_line2,
        "city": addr.city,
        "state": addr.state,
        "pin_code": addr.pin_code,
        "country": addr.country,
    }


async def _resolve_product_id(
    session: AsyncSession,
    product_id: Any,
    product_name: Any,
) -> tuple[int | None, str | None]:
    if product_id is not None and str(product_id).strip() != "":
        try:
            return int(product_id), None
        except (TypeError, ValueError):
            return None, f"Invalid product_id: {product_id}"
    name = str(product_name or "").strip()
    if not name:
        return None, "Please specify which product (product_id or product_name)."
    # Exact slug check first
    exact = (await session.execute(select(Product).where(Product.slug == name))).scalar_one_or_none()
    if exact:
        return int(exact.id), None
    hits, _ = await hybrid_search_products(session=session, query=name, limit=1, mode="hybrid", apply_ood_gate=True)
    if not hits:
        return None, f"No matching product found in NexCart catalog for '{name}'."
    return int(hits[0]["id"]), None


async def _find_user_cart_item(
    session: AsyncSession,
    user_id: int,
    product_id: Any,
    product_name: Any,
) -> tuple[CartItem | None, str | None]:
    if product_id is not None and str(product_id).strip() != "":
        try:
            pid = int(product_id)
        except (TypeError, ValueError):
            return None, f"Invalid product_id: {product_id}"
        stmt = (
            select(CartItem)
            .where(CartItem.user_id == user_id, CartItem.product_id == pid)
            .options(selectinload(CartItem.product))
        )
        ci = (await session.execute(stmt)).scalar_one_or_none()
        return (ci, None) if ci else (None, f"Product #{pid} is not in your cart.")
    name = str(product_name or "").strip().lower()
    if not name:
        return None, "Please specify which cart item (product_id or product_name)."
    stmt = (
        select(CartItem)
        .where(CartItem.user_id == user_id)
        .options(selectinload(CartItem.product))
    )
    items = list((await session.execute(stmt)).scalars().all())
    for ci in items:
        if not ci.product:
            continue
        if name in ci.product.title.lower() or name == ci.product.slug.lower():
            return ci, None
    tokens = [t for t in name.split() if len(t) >= 3]
    if tokens:
        best = max(
            items,
            key=lambda ci: sum(1 for t in tokens if ci.product and t in ci.product.title.lower()),
            default=None,
        )
        if best and best.product and sum(1 for t in tokens if t in best.product.title.lower()) > 0:
            return best, None
    return None, f"Could not find '{product_name}' in your cart."


async def execute_tool(
    name: str,
    args: dict[str, Any],
    session: AsyncSession,
    user: Optional[User],
    state: ExecutionState,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    ok = True
    result: dict[str, Any] = {}
    result_count = 0

    try:
        if name == "hybrid_search_products":
            q = str(args.get("query", "")).strip()
            limit = max(1, min(8, int(args.get("limit") or 5)))
            items, ret_ms = await hybrid_search_products(
                session=session,
                query=q,
                category=args.get("category") or None,
                min_price=float(args["min_price"]) if args.get("min_price") is not None else None,
                max_price=float(args["max_price"]) if args.get("max_price") is not None else None,
                in_stock_only=bool(args.get("in_stock_only", False)),
                limit=limit,
                mode="hybrid",
            )
            state.retrieval_latency_ms += ret_ms
            compact_items = []
            for item in items:
                tag = state.register_product(item)
                if item.get("vector_score") is not None:
                    cur_top = state.top_similarity_score or 0.0
                    state.top_similarity_score = max(cur_top, float(item["vector_score"]))
                compact_items.append(
                    {
                        "cite_tag": tag,
                        "product_id": item["id"],
                        "title": item["title"],
                        "slug": item["slug"],
                        "price_inr": int(round(item["price"])),
                        "stock_quantity": item["stock_quantity"],
                        "categories": [c["name"] for c in item["categories"]],
                        "description": item["description"][:280],
                        "match_type": item["match_type"],
                        "match_pct": item["match_pct"],
                        "vector_score": item["vector_score"],
                        "fts_score": item["fts_score"],
                        "rrf_score": item["rrf_score"],
                    }
                )
            result_count = len(compact_items)
            result = {"items": compact_items, "retrieval_ms": ret_ms}

        elif name == "compare_products":
            queries = [str(q).strip() for q in (args.get("product_queries") or []) if str(q).strip()][:4]
            compared: list[dict[str, Any]] = []
            seen_ids: set[int] = set()
            for q in queries:
                # Try exact slug match first
                stmt = select(Product).options(selectinload(Product.categories)).where(Product.slug == q)
                exact = (await session.execute(stmt)).scalar_one_or_none()
                if exact:
                    cand = {
                        "id": exact.id,
                        "title": exact.title,
                        "slug": exact.slug,
                        "description": exact.description or "",
                        "price": float(exact.price),
                        "stock_quantity": int(exact.stock_quantity),
                        "image_url": exact.image_url,
                        "categories": [{"id": c.id, "name": c.name} for c in exact.categories],
                        "match_type": "keyword",
                        "match_pct": 99,
                        "rrf_score": 0.016,
                        "vector_score": 1.0,
                        "fts_score": 1.0,
                    }
                else:
                    hits, ret_ms = await hybrid_search_products(session=session, query=q, limit=2)
                    state.retrieval_latency_ms += ret_ms
                    cand = next((h for h in hits if h["id"] not in seen_ids), None)
                if cand and cand["id"] not in seen_ids:
                    seen_ids.add(cand["id"])
                    tag = state.register_product(cand)
                    compared.append({**cand, "cite_tag": tag})

            state.comparison = compared
            result_count = len(compared)
            result = {
                "products": [
                    {
                        "cite_tag": p["cite_tag"],
                        "product_id": p["id"],
                        "title": p["title"],
                        "slug": p["slug"],
                        "price_inr": int(round(p["price"])),
                        "stock_quantity": p["stock_quantity"],
                        "categories": [c["name"] for c in p["categories"]],
                        "description": p["description"][:300],
                    }
                    for p in compared
                ]
            }

        elif name == "build_budget_bundle":
            use_case = str(args.get("use_case", "essentials")).strip()
            max_budget = float(args.get("max_total_budget") or 10000)
            max_items = max(2, min(5, int(args.get("max_items") or 4)))
            bundle = await build_budget_bundle(session, use_case, max_budget, max_items=max_items)
            state.retrieval_latency_ms += bundle.get("latency_ms", 0)
            for item in bundle["items"]:
                item["cite_tag"] = state.register_product(item)
            state.retrieved_prices.add(int(round(bundle["total_price"])))
            state.retrieved_prices.add(int(round(bundle["remaining_budget"])))
            state.retrieved_prices.add(int(round(bundle["max_budget"])))
            state.bundle = bundle
            result_count = len(bundle["items"])
            result = {
                "use_case": bundle["use_case"],
                "max_budget_inr": int(round(bundle["max_budget"])),
                "total_price_inr": int(round(bundle["total_price"])),
                "remaining_budget_inr": int(round(bundle["remaining_budget"])),
                "free_shipping_eligible": bundle["free_shipping_eligible"],
                "items": [
                    {
                        "cite_tag": i["cite_tag"],
                        "product_id": i["id"],
                        "title": i["title"],
                        "slug": i["slug"],
                        "price_inr": int(round(i["price"])),
                        "categories": [c["name"] for c in i["categories"]],
                        "stock_quantity": i["stock_quantity"],
                    }
                    for i in bundle["items"]
                ],
            }

        elif name == "search_store_policies":
            q = str(args.get("query", "")).strip()
            chunks, ret_ms = await hybrid_search_policies(session, q, limit=4, mode="hybrid")
            state.retrieval_latency_ms += ret_ms
            compact_chunks = []
            for ch in chunks:
                tag = state.register_policy(ch)
                if ch.get("vector_score") is not None:
                    cur_top = state.top_similarity_score or 0.0
                    state.top_similarity_score = max(cur_top, float(ch["vector_score"]))
                compact_chunks.append(
                    {
                        "cite_tag": tag,
                        "title": ch["title"],
                        "section": ch["section"],
                        "content": ch["content"],
                        "match_type": ch["match_type"],
                        "vector_score": ch["vector_score"],
                    }
                )
            result_count = len(compact_chunks)
            result = {"chunks": compact_chunks, "retrieval_ms": ret_ms}

        elif name == "find_similar_products":
            slug = str(args.get("product_slug") or "").strip()
            limit = max(1, min(6, int(args.get("limit") or 4)))
            if not slug:
                pname = str(args.get("product_name") or "").strip()
                if not pname:
                    ok = False
                    result = {"error": "Provide product_slug or product_name."}
                else:
                    hits, ret_ms = await hybrid_search_products(session=session, query=pname, limit=1, mode="hybrid")
                    state.retrieval_latency_ms += ret_ms
                    if hits:
                        slug = hits[0]["slug"]
                    else:
                        result = {"items": [], "message": f"No product found matching '{pname}'."}
            if slug:
                items = await find_similar_products(session, slug, limit=limit)
                compact_items = []
                for item in items:
                    tag = state.register_product(item)
                    if item.get("similarity_score") is not None:
                        cur_top = state.top_similarity_score or 0.0
                        state.top_similarity_score = max(cur_top, float(item["similarity_score"]))
                    compact_items.append(
                        {
                            "cite_tag": tag,
                            "product_id": item["id"],
                            "title": item["title"],
                            "slug": item["slug"],
                            "price_inr": int(round(item["price"])),
                            "stock_quantity": item["stock_quantity"],
                            "categories": [c["name"] for c in item["categories"]],
                            "similarity_score": item.get("similarity_score"),
                        }
                    )
                result_count = len(compact_items)
                result = {"source_slug": slug, "items": compact_items}

        elif name in (
            "get_cart_summary",
            "add_to_cart",
            "update_cart_quantity",
            "remove_from_cart",
            "get_my_addresses",
            "add_shipping_address",
            "place_order",
            "get_my_orders",
            "cancel_my_order",
        ):
            if user is None:
                ok = False
                result = {
                    "error": "AUTHENTICATION_REQUIRED: Please sign in to your NexCart account to access your cart, addresses, or orders.",
                }
            elif name == "get_cart_summary":
                summary = await list_user_cart(session, user.id)
                cart_dict = summary.model_dump()
                state.cart = cart_dict
                state.retrieved_prices.add(int(round(summary.total_price)))
                for it in summary.items:
                    state.retrieved_prices.add(int(round(it.price)))
                    state.retrieved_prices.add(int(round(it.total)))
                result_count = len(summary.items)
                result = cart_dict

            elif name == "add_to_cart":
                pid, err = await _resolve_product_id(session, args.get("product_id"), args.get("product_name"))
                if err or pid is None:
                    ok = False
                    result = {"error": err or "Product not found."}
                else:
                    qty = max(1, min(20, int(args.get("quantity") or 1)))
                    added = await add_to_cart(
                        session, CartItemCreate(product_id=pid, quantity=qty), user.id
                    )
                    summary = await list_user_cart(session, user.id)
                    state.cart = summary.model_dump()
                    state.cart_updated = True
                    state.retrieved_prices.add(int(round(added.price)))
                    state.retrieved_prices.add(int(round(added.total)))
                    state.retrieved_prices.add(int(round(summary.total_price)))
                    result_count = qty
                    result = {
                        "product_id": added.product_id,
                        "product_title": added.product_title,
                        "quantity": added.quantity,
                        "unit_price_inr": int(round(added.price)),
                        "line_total_inr": int(round(added.total)),
                        "cart_total_quantity": summary.total_quantity,
                        "cart_total_price_inr": int(round(summary.total_price)),
                    }

            elif name == "update_cart_quantity":
                target_qty = int(args["quantity"])
                if target_qty < 0 or target_qty > 20:
                    ok = False
                    result = {"error": "Quantity must be between 0 and 20."}
                else:
                    cart_item, err = await _find_user_cart_item(
                        session, user.id, args.get("product_id"), args.get("product_name")
                    )
                    if err or not cart_item:
                        ok = False
                        result = {"error": err or "Item not found in your cart."}
                    elif target_qty == 0:
                        removed_title = cart_item.product.title if cart_item.product else f"#{cart_item.product_id}"
                        await delete_cart_item(session, cart_item.id, user.id)
                        summary = await list_user_cart(session, user.id)
                        state.cart = summary.model_dump()
                        state.cart_updated = True
                        state.retrieved_prices.add(int(round(summary.total_price)))
                        result_count = 1
                        result = {"removed_product": removed_title, "cart": state.cart}
                    else:
                        prod_stmt = select(Product).where(Product.id == cart_item.product_id).with_for_update()
                        product = (await session.execute(prod_stmt)).scalar_one_or_none()
                        if not product or product.stock_quantity < target_qty:
                            ok = False
                            avail = product.stock_quantity if product else 0
                            result = {"error": f"Insufficient stock. Only {avail} unit(s) available."}
                        else:
                            cart_item.quantity = target_qty
                            cart_item.price = product.price
                            await session.commit()
                            summary = await list_user_cart(session, user.id)
                            state.cart = summary.model_dump()
                            state.cart_updated = True
                            state.retrieved_prices.add(int(round(product.price)))
                            state.retrieved_prices.add(int(round(product.price * target_qty)))
                            state.retrieved_prices.add(int(round(summary.total_price)))
                            result_count = target_qty
                            result = {
                                "product_id": product.id,
                                "product_title": product.title,
                                "quantity": target_qty,
                                "line_total_inr": int(round(product.price * target_qty)),
                                "cart_total_quantity": summary.total_quantity,
                                "cart_total_price_inr": int(round(summary.total_price)),
                            }

            elif name == "remove_from_cart":
                cart_item, err = await _find_user_cart_item(
                    session, user.id, args.get("product_id"), args.get("product_name")
                )
                if err or not cart_item:
                    ok = False
                    result = {"error": err or "Item is not in your cart."}
                else:
                    pid = cart_item.product_id
                    title = cart_item.product.title if cart_item.product else f"#{pid}"
                    await delete_cart_item(session, cart_item.id, user.id)
                    summary = await list_user_cart(session, user.id)
                    state.cart = summary.model_dump()
                    state.cart_updated = True
                    state.retrieved_prices.add(int(round(summary.total_price)))
                    result = {"removed_product_id": pid, "removed_product_title": title, "cart": state.cart}
                    result_count = 1

            elif name == "get_my_addresses":
                addrs = list(await list_user_shipping_addresses(session, user.id))
                result_count = len(addrs)
                result = {"addresses": [_serialize_address(a) for a in addrs]}

            elif name == "add_shipping_address":
                payload = ShippingAddressCreate(
                    name=str(args.get("name", "")).strip(),
                    address_line1=str(args.get("address_line1", "")).strip(),
                    address_line2=str(args.get("address_line2", "")).strip() or None,
                    city=str(args.get("city", "")).strip(),
                    state=str(args.get("state", "")).strip(),
                    pin_code=str(args.get("pin_code", "")).strip(),
                    country=str(args.get("country") or "India").strip(),
                )
                if not all([payload.name, payload.address_line1, payload.city, payload.state, payload.pin_code]):
                    ok = False
                    result = {"error": "Name, address_line1, city, state, and pin_code are required."}
                else:
                    saved = await create_shipping_address(session, user.id, payload)
                    result_count = 1
                    result = {"address": _serialize_address(saved)}

            elif name == "place_order":
                summary = await list_user_cart(session, user.id)
                if not summary.items:
                    ok = False
                    result = {"error": "Your cart is empty. Add an item before placing an order."}
                else:
                    addrs = list(await list_user_shipping_addresses(session, user.id))
                    req_aid = args.get("shipping_address_id")
                    chosen_addr = None
                    if req_aid is not None and str(req_aid).strip() != "":
                        chosen_addr = next((a for a in addrs if a.id == int(req_aid)), None)
                        if not chosen_addr:
                            ok = False
                            result = {"error": f"Shipping address #{req_aid} was not found on your account."}
                    elif addrs:
                        chosen_addr = addrs[-1]
                    else:
                        ok = False
                        result = {
                            "error": "NO_SHIPPING_ADDRESS: Please add a shipping address first (tell me your name, street, city, state, and 6-digit pin code)."
                        }

                    if chosen_addr is not None:
                        confirm = bool(args.get("confirm", False))
                        total_inr = int(round(summary.total_price))
                        state.retrieved_prices.add(total_inr)
                        for it in summary.items:
                            state.retrieved_prices.add(int(round(it.price)))
                            state.retrieved_prices.add(int(round(it.total)))

                        if not confirm:
                            state.cart = summary.model_dump()
                            result_count = len(summary.items)
                            result = {
                                "confirmation_required": True,
                                "items": [
                                    {
                                        "title": it.product_title,
                                        "quantity": it.quantity,
                                        "unit_price_inr": int(round(it.price)),
                                        "line_total_inr": int(round(it.total)),
                                    }
                                    for it in summary.items
                                ],
                                "order_total_inr": total_inr,
                                "free_shipping_eligible": total_inr >= 999,
                                "shipping_address": _serialize_address(chosen_addr),
                                "payment_method": "Demo Mock Payment (no real money charged)",
                                "message": "Ask the shopper to explicitly confirm before calling place_order with confirm=true.",
                            }
                        else:
                            created = await checkout(
                                session,
                                user.id,
                                PaymentCreate(
                                    amount=total_inr,
                                    shipping_address_id=chosen_addr.id,
                                    gateway="mock",
                                    simulate_success=True,
                                ),
                            )
                            state.cart = {"items": [], "total_quantity": 0, "total_price": 0.0}
                            state.cart_updated = True
                            state.order_placed = True
                            state.orders = [
                                {
                                    "id": created.id,
                                    "status": created.status.value if hasattr(created.status, "value") else str(created.status),
                                    "shipping_status": "pending",
                                    "total_price": float(created.total_price),
                                    "created_at": created.created_at.isoformat() if created.created_at else None,
                                    "items": [
                                        {
                                            "title": it.product_title,
                                            "quantity": it.quantity,
                                            "price": float(it.price),
                                        }
                                        for it in summary.items
                                    ],
                                }
                            ]
                            state.retrieved_prices.add(int(round(created.total_price)))
                            result_count = 1
                            result = {
                                "order_id": created.id,
                                "status": created.status.value if hasattr(created.status, "value") else str(created.status),
                                "shipping_status": "pending",
                                "total_price_inr": int(round(created.total_price)),
                                "payment_method": "Demo Mock Payment",
                                "shipping_address": _serialize_address(chosen_addr),
                                "order_url": f"/user/order/{created.id}",
                            }

            elif name == "get_my_orders":
                order_id = args.get("order_id")
                stmt = (
                    select(Order)
                    .where(Order.user_id == user.id)
                    .options(
                        selectinload(Order.orderitems).selectinload(OrderItem.product),
                        selectinload(Order.shipping_status),
                    )
                    .order_by(Order.created_at.desc())
                )
                if order_id is not None:
                    stmt = stmt.where(Order.id == int(order_id))
                orders = list((await session.execute(stmt)).scalars().all())
                serialized = []
                for o in orders[:5]:
                    state.retrieved_prices.add(int(round(o.total_price)))
                    ship_status = (
                        o.shipping_status.status.value
                        if o.shipping_status and hasattr(o.shipping_status.status, "value")
                        else (str(o.shipping_status.status) if o.shipping_status else "unknown")
                    )
                    serialized.append(
                        {
                            "id": o.id,
                            "status": o.status.value if hasattr(o.status, "value") else str(o.status),
                            "shipping_status": ship_status,
                            "total_price": float(o.total_price),
                            "created_at": o.created_at.isoformat() if o.created_at else None,
                            "items": [
                                {
                                    "title": oi.product.title if oi.product else "Product",
                                    "quantity": oi.quantity,
                                    "price": float(oi.price),
                                }
                                for oi in o.orderitems
                            ],
                        }
                    )
                state.orders = serialized
                result_count = len(serialized)
                result = {"orders": serialized}

            elif name == "cancel_my_order":
                oid = int(args["order_id"])
                cancelled = await cancel_order(session, user.id, oid)
                state.orders = [
                    {
                        "id": cancelled.id,
                        "status": cancelled.status.value if hasattr(cancelled.status, "value") else str(cancelled.status),
                        "shipping_status": "cancelled",
                        "total_price": float(cancelled.total_price),
                        "created_at": cancelled.created_at.isoformat() if cancelled.created_at else None,
                        "items": [],
                    }
                ]
                result_count = 1
                result = {"order_id": cancelled.id, "status": "cancelled", "shipping_status": "cancelled"}
        else:
            ok = False
            result = {"error": f"Unknown tool: {name}"}

    except Exception as exc:
        ok = False
        with contextlib.suppress(Exception):
            await session.rollback()
        detail = getattr(exc, "detail", str(exc))
        result = {"error": str(detail)}

    latency_ms = int((time.perf_counter() - t0) * 1000)
    state.tool_traces.append(
        {
            "tool": name,
            "args": args,
            "latency_ms": latency_ms,
            "result_count": result_count,
            "ok": ok,
            "summary": _friendly_tool_summary(name, result),
        }
    )
    return result
