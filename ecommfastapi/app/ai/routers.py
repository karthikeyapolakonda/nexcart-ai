import asyncio
import math
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func, select

from app.account.deps import get_optional_user, require_admin
from app.account.models import User
from app.ai.agent import run_chat_turn, stream_chat_turn
from app.ai.config import ai_settings
from app.ai.guardrails import SlidingWindowRateLimiter
from app.ai.indexer import get_index_stats, reindex_all
from app.ai.models import AIConversation, AIEvalRun, AIMessage, AITrace
from app.ai.retriever import find_similar_products, hybrid_search_products
from app.ai.schemas import (
    ChatFeedbackRequest,
    ChatRequest,
    ChatResponse,
    ConversationDetailOut,
    ConversationOut,
    EvalRunOut,
    ReindexResponse,
    SemanticSearchResponse,
)
from app.db.config import SessionDep

router = APIRouter()
rate_limiter = SlidingWindowRateLimiter(max_requests=ai_settings.rate_limit_per_min, window_seconds=60)
_reindex_lock = asyncio.Lock()
_eval_lock = asyncio.Lock()


def _client_key(request: Request, user: Optional[User], guest_id: str | None) -> str:
    if user:
        return f"user:{user.id}"
    # Key unauthenticated callers by IP so rotating guest_session_id cannot bypass rate limits
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    host = fwd or (request.client.host if request.client else "unknown")
    return f"ip:{host}"


def _enforce_rate_limit(key: str) -> None:
    allowed, retry_after = rate_limiter.allow(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"AI rate limit reached. Please retry in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


@router.get("/health")
async def ai_health(session: SessionDep):
    stats = await get_index_stats(session)
    return {
        "status": "ready" if stats["indexed_products"] > 0 else "needs_indexing",
        "model": ai_settings.gemini_model,
        "fallback_model": ai_settings.gemini_fallback_model,
        "gemini_configured": bool(ai_settings.gemini_api_key),
        "index": stats,
    }


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    session: SessionDep,
    user: Optional[User] = Depends(get_optional_user),
):
    _enforce_rate_limit(_client_key(request, user, payload.guest_session_id))
    generator = stream_chat_turn(
        session=session,
        message=payload.message,
        user=user,
        conversation_id=payload.conversation_id,
        guest_session_id=payload.guest_session_id,
        current_product_slug=payload.current_product_slug,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat", response_model=ChatResponse)
async def chat_sync(
    payload: ChatRequest,
    request: Request,
    session: SessionDep,
    user: Optional[User] = Depends(get_optional_user),
):
    _enforce_rate_limit(_client_key(request, user, payload.guest_session_id))
    return await run_chat_turn(
        session=session,
        message=payload.message,
        user=user,
        conversation_id=payload.conversation_id,
        guest_session_id=payload.guest_session_id,
        current_product_slug=payload.current_product_slug,
    )


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    session: SessionDep,
    guest_session_id: str | None = Query(default=None, max_length=64),
    user: Optional[User] = Depends(get_optional_user),
):
    if not user and not guest_session_id:
        return []
    stmt = (
        select(AIConversation, func.count(AIMessage.id).label("msg_count"))
        .outerjoin(AIMessage, AIMessage.conversation_id == AIConversation.id)
        .group_by(AIConversation.id)
        .order_by(desc(AIConversation.updated_at))
        .limit(30)
    )
    if user:
        stmt = stmt.where(AIConversation.user_id == user.id)
    else:
        stmt = stmt.where(
            AIConversation.user_id.is_(None),
            AIConversation.guest_session_id == guest_session_id,
        )
    rows = (await session.execute(stmt)).all()
    return [
        ConversationOut(
            id=conv.id,
            title=conv.title,
            summary=conv.summary,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=int(cnt or 0),
        )
        for conv, cnt in rows
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
async def get_conversation(
    conversation_id: uuid.UUID,
    session: SessionDep,
    guest_session_id: str | None = Query(default=None, max_length=64),
    user: Optional[User] = Depends(get_optional_user),
):
    conv = await session.get(AIConversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    allowed = (user and conv.user_id == user.id) or (
        not user
        and guest_session_id
        and conv.user_id is None
        and conv.guest_session_id == guest_session_id
    )
    if not allowed and not (user and user.is_admin):
        raise HTTPException(status_code=403, detail="Not authorized to view this conversation")

    msgs = list(
        (
            await session.execute(
                select(AIMessage)
                .where(AIMessage.conversation_id == conv.id)
                .order_by(AIMessage.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return ConversationDetailOut(
        id=conv.id,
        title=conv.title,
        summary=conv.summary,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=msgs,
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    session: SessionDep,
    guest_session_id: str | None = Query(default=None, max_length=64),
    user: Optional[User] = Depends(get_optional_user),
):
    conv = await session.get(AIConversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    allowed = (user and conv.user_id == user.id) or (
        not user
        and guest_session_id
        and conv.user_id is None
        and conv.guest_session_id == guest_session_id
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="Not authorized to delete this conversation")

    await session.delete(conv)
    await session.commit()


@router.post("/messages/{message_id}/feedback")
async def submit_feedback(
    message_id: uuid.UUID,
    payload: ChatFeedbackRequest,
    session: SessionDep,
    guest_session_id: str | None = Query(default=None, max_length=64),
    user: Optional[User] = Depends(get_optional_user),
):
    msg = await session.get(AIMessage, message_id)
    if not msg or msg.role != "assistant":
        raise HTTPException(status_code=404, detail="Assistant message not found")
    conv = await session.get(AIConversation, msg.conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    allowed = (user and conv.user_id == user.id) or (
        not user
        and guest_session_id
        and conv.user_id is None
        and conv.guest_session_id == guest_session_id
    )
    if not allowed and not (user and user.is_admin):
        raise HTTPException(status_code=403, detail="Not authorized")

    msg.rating = payload.rating
    msg.feedback_note = payload.note
    await session.commit()
    return {"message_id": str(msg.id), "rating": msg.rating, "status": "saved"}


@router.get("/search", response_model=SemanticSearchResponse)
async def semantic_search(
    session: SessionDep,
    q: str = Query(min_length=1, max_length=240),
    category: str | None = Query(default=None, max_length=60),
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    in_stock_only: bool = Query(default=False),
    mode: str = Query(default="hybrid", pattern="^(hybrid|dense|keyword)$"),
    limit: int = Query(default=9, ge=1, le=30),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=400, detail="min_price cannot exceed max_price")
    items, latency_ms = await hybrid_search_products(
        session=session,
        query=q,
        category=category,
        min_price=min_price,
        max_price=max_price,
        in_stock_only=in_stock_only,
        limit=limit,
        mode=mode,  # type: ignore[arg-type]
    )
    return SemanticSearchResponse(
        query=q,
        mode=mode,
        latency_ms=latency_ms,
        total=len(items),
        items=items,
    )


@router.get("/products/{slug}/similar")
async def similar_products(
    slug: str,
    session: SessionDep,
    limit: int = Query(default=4, ge=1, le=8),
):
    items = await find_similar_products(session, slug, limit=limit)
    return {"slug": slug, "items": items}


# ==================== Admin LLMOps & Evaluation ====================

@router.post("/reindex", response_model=ReindexResponse)
async def admin_reindex(
    session: SessionDep,
    force: bool = Query(default=False),
    admin_user: User = Depends(require_admin),
):
    if _reindex_lock.locked():
        raise HTTPException(status_code=409, detail="Re-indexing job is already running")
    async with _reindex_lock:
        return await reindex_all(session, force=force)


@router.get("/analytics/overview")
async def admin_ai_overview(
    session: SessionDep,
    admin_user: User = Depends(require_admin),
):
    index_stats = await get_index_stats(session)

    total_conversations = (
        await session.execute(select(func.count(AIConversation.id)))
    ).scalar() or 0
    total_messages = (
        await session.execute(select(func.count(AIMessage.id)))
    ).scalar() or 0

    traces = list(
        (
            await session.execute(
                select(AITrace).order_by(desc(AITrace.created_at)).limit(500)
            )
        )
        .scalars()
        .all()
    )

    latencies = sorted([t.total_latency_ms for t in traces if t.total_latency_ms is not None])
    ttfts = [t.ttft_ms for t in traces if t.ttft_ms is not None]
    groundings = [t.grounding_score for t in traces if t.grounding_score is not None]

    def percentile(vals: list[int], pct: float) -> float:
        if not vals:
            return 0.0
        idx = min(len(vals) - 1, max(0, int(math.ceil(pct * len(vals))) - 1))
        return float(vals[idx])

    intent_counts: dict[str, int] = {}
    total_tokens = 0
    total_cost = 0.0
    fallback_count = 0
    guardrail_count = 0
    error_count = 0
    for t in traces:
        intent_counts[t.intent] = intent_counts.get(t.intent, 0) + 1
        total_tokens += t.total_tokens or 0
        total_cost += t.estimated_cost_usd or 0.0
        if t.fallback_triggered:
            fallback_count += 1
        if t.guardrail_triggered:
            guardrail_count += 1
        if t.error_message:
            error_count += 1

    rated_rows = (
        await session.execute(
            select(AIMessage.rating).where(AIMessage.rating.is_not(None))
        )
    ).scalars().all()
    thumbs_up = sum(1 for r in rated_rows if r == 1)
    thumbs_down = sum(1 for r in rated_rows if r == -1)
    satisfaction_pct = round((thumbs_up / len(rated_rows)) * 100, 1) if rated_rows else None

    latest_eval = (
        await session.execute(select(AIEvalRun).order_by(desc(AIEvalRun.created_at)).limit(1))
    ).scalar_one_or_none()

    n_traces = len(traces)
    return {
        "index": index_stats,
        "model": ai_settings.gemini_model,
        "fallback_model": ai_settings.gemini_fallback_model,
        "metrics": {
            "total_conversations": int(total_conversations),
            "total_messages": int(total_messages),
            "total_traces": n_traces,
            "avg_latency_ms": round(sum(latencies) / n_traces, 1) if n_traces else 0.0,
            "p50_latency_ms": percentile(latencies, 0.50),
            "p95_latency_ms": percentile(latencies, 0.95),
            "avg_ttft_ms": round(sum(ttfts) / len(ttfts), 1) if ttfts else 0.0,
            "total_tokens": int(total_tokens),
            "total_cost_usd": round(total_cost, 6),
            "fallback_rate_pct": round((fallback_count / n_traces) * 100, 1) if n_traces else 0.0,
            "guardrail_blocks": guardrail_count,
            "error_count": error_count,
            "avg_grounding_score": round(sum(groundings) / len(groundings), 3) if groundings else 0.0,
            "thumbs_up": thumbs_up,
            "thumbs_down": thumbs_down,
            "satisfaction_pct": satisfaction_pct,
        },
        "intent_distribution": [
            {"intent": k, "count": v}
            for k, v in sorted(intent_counts.items(), key=lambda x: x[1], reverse=True)
        ],
        "latest_eval": (
            EvalRunOut.model_validate(latest_eval).model_dump() if latest_eval else None
        ),
        "recent_traces": [
            {
                "id": str(t.id),
                "query_preview": t.query_preview,
                "intent": t.intent,
                "retrieval_mode": t.retrieval_mode,
                "num_retrieved": t.num_retrieved,
                "top_similarity_score": t.top_similarity_score,
                "tool_names": t.tool_names_json or [],
                "retrieval_latency_ms": t.retrieval_latency_ms,
                "llm_latency_ms": t.llm_latency_ms,
                "ttft_ms": t.ttft_ms,
                "total_latency_ms": t.total_latency_ms,
                "prompt_tokens": t.prompt_tokens,
                "output_tokens": t.output_tokens,
                "estimated_cost_usd": t.estimated_cost_usd,
                "model_used": t.model_used,
                "fallback_triggered": t.fallback_triggered,
                "guardrail_triggered": t.guardrail_triggered,
                "guardrail_reason": t.guardrail_reason,
                "grounding_score": t.grounding_score,
                "error_message": t.error_message,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in traces[:25]
        ],
    }


@router.get("/evals", response_model=list[EvalRunOut])
async def list_eval_runs(
    session: SessionDep,
    admin_user: User = Depends(require_admin),
):
    rows = (
        await session.execute(select(AIEvalRun).order_by(desc(AIEvalRun.created_at)).limit(15))
    ).scalars().all()
    return list(rows)


@router.post("/evals/run", response_model=EvalRunOut)
async def trigger_eval_run(
    session: SessionDep,
    admin_user: User = Depends(require_admin),
):
    if _eval_lock.locked():
        raise HTTPException(status_code=409, detail="Evaluation suite is already running")
    async with _eval_lock:
        from evals.run_eval import run_evaluation_suite

        eval_row = await run_evaluation_suite(session, run_name="Admin Console Live Eval")
        return eval_row
