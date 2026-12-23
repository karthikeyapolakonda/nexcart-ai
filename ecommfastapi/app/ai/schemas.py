from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None
    guest_session_id: str | None = Field(default=None, max_length=64)
    current_product_slug: str | None = Field(default=None, max_length=255)


class ChatFeedbackRequest(BaseModel):
    rating: Literal[-1, 1]
    note: str | None = Field(default=None, max_length=500)


class MessageOut(BaseModel):
    id: UUID
    role: str
    content: str
    citations_json: list[dict[str, Any]] | None = None
    tool_calls_json: list[dict[str, Any]] | None = None
    cards_json: dict[str, Any] | None = None
    latency_ms: int | None = None
    ttft_ms: int | None = None
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    model_name: str | None = None
    rating: int | None = None
    feedback_note: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    id: UUID
    title: str
    summary: str | None = None
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    model_config = {"from_attributes": True}


class ConversationDetailOut(BaseModel):
    id: UUID
    title: str
    summary: str | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut]


class ChatResponse(BaseModel):
    conversation_id: UUID
    message_id: UUID
    trace_id: UUID
    intent: str
    reply: str
    citations: list[dict[str, Any]]
    tool_calls: list[dict[str, Any]]
    cards: dict[str, Any]
    latency_ms: int
    ttft_ms: int | None
    prompt_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    model_used: str
    fallback_triggered: bool
    guardrail_triggered: bool
    grounding_score: float
    cart_updated: bool = False
    suggested_followups: list[str] = []


class SemanticSearchItem(BaseModel):
    id: int
    title: str
    slug: str
    description: str | None = None
    price: float
    stock_quantity: int
    image_url: str | None = None
    categories: list[dict[str, Any]] = []
    rrf_score: float
    vector_score: float
    fts_score: float
    match_type: Literal["hybrid", "semantic", "keyword"]
    match_pct: int


class SemanticSearchResponse(BaseModel):
    query: str
    mode: str
    latency_ms: int
    total: int
    items: list[SemanticSearchItem]


class ReindexResponse(BaseModel):
    products_total: int
    products_embedded: int
    products_skipped: int
    policies_total: int
    policies_embedded: int
    policies_skipped: int
    elapsed_ms: int
    embedding_model: str
    dimensions: int


class EvalRunOut(BaseModel):
    id: UUID
    run_name: str
    model_name: str
    embedding_model: str
    dataset_size: int
    recall_at_5: float
    mrr: float
    ndcg_at_5: float
    tool_accuracy: float
    faithfulness_avg: float
    guardrail_block_rate: float
    avg_latency_ms: float
    p95_latency_ms: float
    ablation_json: dict[str, Any] | None = None
    details_json: list[dict[str, Any]] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
