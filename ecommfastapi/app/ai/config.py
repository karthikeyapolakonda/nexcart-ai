from dataclasses import dataclass

from decouple import config


@dataclass(frozen=True)
class AISettings:
    gemini_api_key: str
    gemini_model: str
    gemini_fallback_model: str
    gemini_embedding_model: str
    gemini_embedding_dim: int
    rate_limit_per_min: int
    max_tool_steps: int
    memory_window_messages: int
    memory_summarize_threshold: int


ai_settings = AISettings(
    gemini_api_key=config("GEMINI_API_KEY", default=""),
    gemini_model=config("GEMINI_MODEL", default="gemini-3.5-flash-lite"),
    gemini_fallback_model=config("GEMINI_FALLBACK_MODEL", default="gemini-3.1-flash-lite"),
    gemini_embedding_model=config("GEMINI_EMBEDDING_MODEL", default="gemini-embedding-001"),
    gemini_embedding_dim=config("GEMINI_EMBEDDING_DIM", default=768, cast=int),
    rate_limit_per_min=config("AI_RATE_LIMIT_PER_MIN", default=30, cast=int),
    max_tool_steps=config("AI_MAX_TOOL_STEPS", default=4, cast=int),
    memory_window_messages=10,
    memory_summarize_threshold=12,
)

# Indicative USD per 1M token pricing for LLMOps cost tracking (Flash-Lite tier estimates)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.075, 0.30),
    "gemini-flash-lite-latest": (0.10, 0.40),
    "gemini-embedding-001": (0.02, 0.0),
}


def estimate_cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (0.10, 0.40))
    return round(
        (max(0, prompt_tokens) * in_rate + max(0, output_tokens) * out_rate) / 1_000_000.0,
        6,
    )
