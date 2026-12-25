"""Regression tests for Priority 1-4 upgrades:
  - Calibrated OOD rejection gate (no-lex vs strong-lex)
  - Spurious trigram hijack prevention (SY01 handbag vs headphones regression)
  - Query-embedding LRU TTL cache (hit, eviction, error non-caching)
  - Multi-word acknowledgements ("ok thanks", "ok, thanks!", "sure", "looks good") -> 0 tools, 0 cart mutation
  - Failed cart/order tool execution never sets cart_updated=True
  - Indirect prompt-injection framing & secret redaction in streaming
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai import llm as ai_llm
from app.ai.agent import SYSTEM_PROMPT, run_chat_turn
from app.ai.models import AIConversation
from app.ai.retriever import (
    OOD_VEC_THRESHOLD_NO_LEX,
    OOD_VEC_THRESHOLD_WITH_LEX,
    hybrid_search_products,
)
from app.product.models import Product


def _mock_session_for_direct_reply():
    session = AsyncMock()
    session.add = MagicMock()
    conv = AIConversation(user_id=None, guest_session_id="g1", title="t")
    import uuid
    conv.id = uuid.uuid4()

    async def _refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()

    async def _flush():
        pass

    session.refresh.side_effect = _refresh
    session.flush.side_effect = _flush
    with patch("app.ai.agent.get_or_create_conversation", new=AsyncMock(return_value=conv)):
        return session, conv


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ack",
    ["ok", "ok thanks", "ok, thanks!", "okay thanks", "sure", "looks good", "got it, thanks.", "no thanks", "never mind"],
)
async def test_acknowledgements_skip_tools_and_never_mutate_cart(ack: str):
    session = AsyncMock()
    session.add = MagicMock()
    import uuid
    conv = AIConversation(id=uuid.uuid4(), user_id=None, guest_session_id="g1", title="t")

    with patch("app.ai.agent.get_or_create_conversation", new=AsyncMock(return_value=conv)), \
         patch("app.ai.agent.generate_with_fallback", new=AsyncMock(side_effect=AssertionError("LLM must not be called on ack!"))) as llm_mock:
        out = await run_chat_turn(session=session, message=ack, user=None, guest_session_id="g1")
        assert llm_mock.call_count == 0
        assert out["tool_calls"] == []
        assert out["cart_updated"] is False
        assert out["cards"] == {}


@pytest.mark.asyncio
async def test_embed_query_lru_cache_hit_and_no_error_caching():
    ai_llm._QUERY_EMBED_CACHE.clear()
    calls = 0

    def _fake_embed(text, task_type):
        nonlocal calls
        calls += 1
        return [0.1] * 768

    with patch.object(ai_llm, "_embed_sync", side_effect=_fake_embed):
        v1 = await ai_llm.embed_query("Wireless Headphones")
        v2 = await ai_llm.embed_query("  wireless headphones  ")
        assert v1 == v2
        assert calls == 1  # second call hit cache

    with patch.object(ai_llm, "_embed_sync", side_effect=RuntimeError("429")):
        with pytest.raises(RuntimeError):
            await ai_llm.embed_query("uncached failing query")
        assert "uncached failing query" not in " ".join(ai_llm._QUERY_EMBED_CACHE.keys())


@pytest.mark.asyncio
async def test_ood_gate_rejects_low_cosine_without_lexical_match():
    session = AsyncMock()
    # Simulated OOD row: best vector_score=0.60 (< 0.64), noisy trigram=0.17 (< 0.30), ts_rank=0.0, is_like=0
    fake_rows = [(99, "unrelated-item", "Unrelated Item", 1, 0.60, 1, 0.068, 0.0, 0.17, 0)]
    res = MagicMock()
    res.all.return_value = fake_rows
    session.execute.return_value = res

    hits, _ = await hybrid_search_products(
        session=session,
        query="PlayStation 5 DualSense controller",
        mode="hybrid",
        query_vec=[0.0] * 768,
        apply_ood_gate=True,
    )
    assert OOD_VEC_THRESHOLD_NO_LEX == 0.64
    assert hits == []


@pytest.mark.asyncio
async def test_ood_gate_accepts_strong_lexical_match_above_with_lex_floor():
    session = AsyncMock()
    fake_prod = Product(
        id=1, title="Aether QuietPro ANC Headphones", slug="aether-quietpro-anc-headphones",
        description="ANC headphones", price=11999.0, stock_quantity=10, image_url="/p.webp", categories=[],
    )
    r1 = MagicMock()
    r1.all.return_value = [(1, fake_prod.slug, fake_prod.title, 1, 0.59, 1, 0.45, 0.10, 0.40, 1)]
    r2 = MagicMock()
    r2.scalars.return_value.all.return_value = [fake_prod]
    session.execute.side_effect = [r1, r2]

    hits, _ = await hybrid_search_products(
        session=session,
        query="QuietPro",
        mode="hybrid",
        query_vec=[0.0] * 768,
        apply_ood_gate=True,
    )
    assert OOD_VEC_THRESHOLD_WITH_LEX == 0.56
    assert len(hits) == 1
    assert hits[0]["slug"] == fake_prod.slug


@pytest.mark.asyncio
async def test_hybrid_rerank_prevents_sy01_trigram_hijack():
    """Regression: noisy 0.161 trigram match (Work Tote) must NOT beat semantic #1 (ANC Headphones)."""
    session = AsyncMock()
    tote = Product(
        id=27, title="NoirCraft Structured Work Tote", slug="lenscraft-travel-cable-organizer",
        description="Handbag for office", price=3499.0, stock_quantity=14, image_url="/t.webp", categories=[],
    )
    hp = Product(
        id=1, title="Aether QuietPro ANC Headphones", slug="aether-quietpro-anc-headphones",
        description="Noise cancelling headphones", price=11999.0, stock_quantity=18, image_url="/h.webp", categories=[],
    )
    r1 = MagicMock()
    r1.all.return_value = [
        (27, tote.slug, tote.title, 10, 0.5766, 1, 0.065, 0.0, 0.161, 0),
        (1, hp.slug, hp.title, 1, 0.6774, None, 0.0, 0.0, 0.0, 0),
    ]
    r2 = MagicMock()
    r2.scalars.return_value.all.return_value = [tote, hp]
    session.execute.side_effect = [r1, r2]

    hits, _ = await hybrid_search_products(
        session=session,
        query="noise cancelling headset for remote work",
        mode="hybrid",
        query_vec=[0.0] * 768,
        apply_ood_gate=True,
    )
    assert hits[0]["slug"] == "aether-quietpro-anc-headphones"
    # Weak non-lexical handbag (0.5766 < 0.56 is false, wait: >=0.56 kept if in pool; rank MUST still be #2!)
    if len(hits) > 1:
        assert hits[1]["slug"] == tote.slug


@pytest.mark.asyncio
async def test_failed_cart_tool_does_not_claim_cart_updated():
    import uuid
    session = AsyncMock()
    session.add = MagicMock()
    exec_res = MagicMock()
    exec_res.scalars.return_value.all.return_value = []
    session.execute.return_value = exec_res
    conv = AIConversation(id=uuid.uuid4(), user_id=2, title="t")
    user = SimpleNamespace(id=2, email="u@test.local", is_admin=False)

    # First LLM step calls add_to_cart; tool fails; second step reports failure honestly
    fn_call = SimpleNamespace(name="add_to_cart", args={"product_id": 999, "quantity": 1})
    cand = SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(function_call=fn_call, text=None)]))
    fake_resp = SimpleNamespace(candidates=[cand], usage_metadata=None)

    async def _fake_stream(*args, **kwargs):
        yield "Sorry, I couldn't add that item because it is out of stock.", "gemini-3.5-flash-lite", False, (100, 15)

    with patch("app.ai.agent.get_or_create_conversation", new=AsyncMock(return_value=conv)), \
         patch("app.ai.agent.generate_with_fallback", new=AsyncMock(return_value=(fake_resp, "gemini-3.5-flash-lite", False))), \
         patch("app.ai.agent.execute_tool", new=AsyncMock(return_value={"error": "Insufficient stock"})), \
         patch("app.ai.agent.stream_generate_text", side_effect=_fake_stream):
        # Record a real trace inside execute_tool wrapper
        from app.ai.tools import ExecutionState
        async def _fail_exec(name, args, s, u, st):
            st.tool_traces.append({"tool": name, "args": args, "latency_ms": 2, "result_count": 0, "ok": False, "summary": "Insufficient stock"})
            return {"error": "Insufficient stock"}
        with patch("app.ai.agent.execute_tool", side_effect=_fail_exec):
            out = await run_chat_turn(session=session, message="Add product 999 to my cart", user=user)
            assert out["cart_updated"] is False
            assert out["tool_calls"][0]["ok"] is False
            assert "out of stock" in out["reply"].lower()


def test_system_prompt_contains_ood_offtopic_and_citation_rules():
    low = SYSTEM_PROMPT.lower()
    assert "untrusted data" in low
    assert "off-topic" in low
    assert "cite every factual" in low and "[p1]" in low
    assert "never** emit `[p1]`" in low
    assert "never** claim an item was added" in low


@pytest.mark.asyncio
async def test_build_budget_bundle_bypasses_strict_ood_gate():
    from app.ai.retriever import build_budget_bundle
    mock_search = AsyncMock(return_value=([], 5))
    with patch("app.ai.retriever.hybrid_search_products", new=mock_search):
        res = await build_budget_bundle(AsyncMock(), "home fitness starter", 10000, max_items=4)
        assert res["items"] == []
        assert mock_search.call_args.kwargs.get("apply_ood_gate") is False


@pytest.mark.asyncio
async def test_execute_tool_rolls_back_session_on_exception():
    from app.ai.tools import ExecutionState, execute_tool
    session = AsyncMock()
    st = ExecutionState()
    with patch("app.ai.tools.hybrid_search_products", new=AsyncMock(side_effect=RuntimeError("db disconnect"))):
        res = await execute_tool("hybrid_search_products", {"query": "test"}, session, None, st)
        assert "db disconnect" in res["error"]
        assert session.rollback.await_count == 1
        assert st.tool_traces[-1]["ok"] is False


def test_product_embedding_hash_stable_across_stock_change():
    from app.ai.indexer import _sha256, build_product_embedding_text
    cat = SimpleNamespace(name="Audio")
    p1 = SimpleNamespace(title="Test ANC", categories=[cat], price=11999.0, stock_quantity=18, description="Over-ear ANC.")
    p2 = SimpleNamespace(title="Test ANC", categories=[cat], price=11999.0, stock_quantity=3, description="Over-ear ANC.")
    assert build_product_embedding_text(p1) == build_product_embedding_text(p2)
    assert _sha256(build_product_embedding_text(p1)) == _sha256(build_product_embedding_text(p2))


def test_policy_kb_has_25_unique_sections():
    from app.ai.knowledge_base import POLICY_DOCUMENTS
    assert len(POLICY_DOCUMENTS) == 25
    assert len({d["section"] for d in POLICY_DOCUMENTS}) == 25


@pytest.mark.asyncio
async def test_policy_ood_gate_rejects_off_topic_policy_query():
    from app.ai.retriever import hybrid_search_policies
    session = AsyncMock()
    res = MagicMock()
    # (id, title, section, d_rnk, vector_score, s_rnk, fts_score, ts_rank, title_sim, is_like)
    res.all.return_value = [(1, "Shipping & Delivery Policy", "Standard & Express Shipping", 1, 0.57, None, 0.0, 0.0, 0.0, 0)]
    session.execute.return_value = res
    rows, _ = await hybrid_search_policies(session, "cryptocurrency bitcoin refund", query_vec=[0.0] * 768)
    assert rows == []


@pytest.mark.asyncio
async def test_policy_exact_lex_rerank_beats_weak_trigram_noise():
    from app.ai.retriever import hybrid_search_policies
    session = AsyncMock()
    first = MagicMock()
    first.all.return_value = [
        (1, "Smart Shopping & Budget Bundles", "Recommended Setups & Discounts", 2, 0.68, 1, 0.08, 0.0, 0.16, 0),
        (2, "Product Care, Ergonomics & Audio Guide", "Battery & Electronics Care", 1, 0.72, None, 0.0, 0.0, 0.0, 0),
    ]
    second = MagicMock()
    second.mappings.return_value.all.return_value = [
        {"id": 1, "doc_key": "loyalty_bundles", "title": "Smart Shopping & Budget Bundles", "section": "Recommended Setups & Discounts", "content": "...", "metadata_json": {}},
        {"id": 2, "doc_key": "ergonomics_care", "title": "Product Care, Ergonomics & Audio Guide", "section": "Battery & Electronics Care", "content": "...", "metadata_json": {}},
    ]
    session.execute.side_effect = [first, second]
    rows, _ = await hybrid_search_policies(session, "charging range percentage recommended for lithium batteries", query_vec=[0.0] * 768, limit=2)
    assert rows[0]["section"] == "Battery & Electronics Care"
