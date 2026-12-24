import asyncio
import logging
import math
import threading
import time
from collections import OrderedDict
from typing import Any

from google import genai
from google.genai import types

from app.ai.config import ai_settings

logger = logging.getLogger(__name__)

_client: genai.Client | None = None
_QUERY_EMBED_CACHE: OrderedDict[str, tuple[float, list[float]]] = OrderedDict()
_QUERY_EMBED_LOCK = threading.Lock()
_QUERY_EMBED_CACHE_MAX = 256
_QUERY_EMBED_CACHE_TTL_S = 600.0


def get_genai_client() -> genai.Client:
    global _client
    if _client is None:
        if not ai_settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured in environment.")
        _client = genai.Client(api_key=ai_settings.gemini_api_key)
    return _client


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return vec
    return [v / norm for v in vec]


def _embed_sync(text: str, task_type: str) -> list[float]:
    client = get_genai_client()
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            resp = client.models.embed_content(
                model=ai_settings.gemini_embedding_model,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=ai_settings.gemini_embedding_dim,
                ),
            )
            values = list(resp.embeddings[0].values)
            if len(values) != ai_settings.gemini_embedding_dim:
                raise ValueError(
                    f"Unexpected embedding dimension {len(values)} (expected {ai_settings.gemini_embedding_dim})"
                )
            return _l2_normalize(values)
        except Exception as exc:
            last_err = exc
            wait = 0.6 * (2**attempt)
            logger.warning("Embed attempt %d failed: %s; retrying in %.1fs", attempt + 1, exc, wait)
            time.sleep(wait)
    raise RuntimeError(f"Embedding request failed after retries: {last_err}")


def _embed_batch_sync(texts: list[str], task_type: str) -> list[list[float]]:
    if not texts:
        return []
    client = get_genai_client()
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            resp = client.models.embed_content(
                model=ai_settings.gemini_embedding_model,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=ai_settings.gemini_embedding_dim,
                ),
            )
            return [_l2_normalize(list(e.values)) for e in resp.embeddings]
        except Exception as exc:
            last_err = exc
            wait = 0.8 * (2**attempt)
            logger.warning("Batch embed attempt %d failed: %s; retrying in %.1fs", attempt + 1, exc, wait)
            time.sleep(wait)
    # Fallback to sequential single-item calls if batch rejected
    return [_embed_sync(t, task_type) for t in texts]


async def embed_query(text: str) -> list[float]:
    cleaned = text.strip()[:2000]
    cache_key = f"{ai_settings.gemini_embedding_model}|{ai_settings.gemini_embedding_dim}|{cleaned.lower()}"
    now = time.monotonic()
    with _QUERY_EMBED_LOCK:
        hit = _QUERY_EMBED_CACHE.get(cache_key)
        if hit and (now - hit[0]) < _QUERY_EMBED_CACHE_TTL_S:
            _QUERY_EMBED_CACHE.move_to_end(cache_key)
            return hit[1]
    vec = await asyncio.to_thread(_embed_sync, cleaned, "RETRIEVAL_QUERY")
    with _QUERY_EMBED_LOCK:
        _QUERY_EMBED_CACHE[cache_key] = (now, vec)
        _QUERY_EMBED_CACHE.move_to_end(cache_key)
        while len(_QUERY_EMBED_CACHE) > _QUERY_EMBED_CACHE_MAX:
            _QUERY_EMBED_CACHE.popitem(last=False)
    return vec


async def embed_document(text: str) -> list[float]:
    return await asyncio.to_thread(_embed_sync, text.strip()[:4000], "RETRIEVAL_DOCUMENT")


async def embed_documents_batch(texts: list[str]) -> list[list[float]]:
    chunk_size = 16
    results: list[list[float]] = []
    for i in range(0, len(texts), chunk_size):
        batch = [t.strip()[:4000] for t in texts[i : i + chunk_size]]
        vecs = await asyncio.to_thread(_embed_batch_sync, batch, "RETRIEVAL_DOCUMENT")
        results.extend(vecs)
    return results


def _generate_with_fallback_sync(
    contents: list[Any],
    config: types.GenerateContentConfig,
    models: list[str],
) -> tuple[Any, str, bool]:
    client = get_genai_client()
    last_err: Exception | None = None
    for idx, model_name in enumerate(models):
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                return resp, model_name, idx > 0
            except Exception as exc:
                last_err = exc
                logger.warning(
                    "generate_content failed (model=%s, attempt=%d): %s",
                    model_name,
                    attempt + 1,
                    exc,
                )
                if attempt == 0:
                    time.sleep(0.5)
    raise RuntimeError(f"All Gemini models failed: {last_err}")


async def generate_with_fallback(
    contents: list[Any],
    config: types.GenerateContentConfig,
) -> tuple[Any, str, bool]:
    models = [ai_settings.gemini_model]
    if ai_settings.gemini_fallback_model and ai_settings.gemini_fallback_model != ai_settings.gemini_model:
        models.append(ai_settings.gemini_fallback_model)
    return await asyncio.to_thread(_generate_with_fallback_sync, contents, config, models)


async def stream_generate_text(
    contents: list[Any],
    config: types.GenerateContentConfig,
    preferred_model: str | None = None,
):
    """Yield (chunk_text, model_used, fallback_used, usage_tuple_or_None) asynchronously."""
    models = [preferred_model or ai_settings.gemini_model]
    if ai_settings.gemini_fallback_model not in models:
        models.append(ai_settings.gemini_fallback_model)

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    cancel_event = threading.Event()

    def _producer() -> None:
        client = get_genai_client()
        last_err: Exception | None = None
        for idx, model_name in enumerate(models):
            if cancel_event.is_set():
                return
            emitted_any = False
            prompt_tokens = 0
            output_tokens = 0
            try:
                stream = client.models.generate_content_stream(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                for chunk in stream:
                    if cancel_event.is_set():
                        return
                    usage = getattr(chunk, "usage_metadata", None)
                    if usage:
                        prompt_tokens = max(prompt_tokens, getattr(usage, "prompt_token_count", 0) or 0)
                        output_tokens = max(output_tokens, getattr(usage, "candidates_token_count", 0) or 0)
                    txt = getattr(chunk, "text", None)
                    if txt:
                        emitted_any = True
                        loop.call_soon_threadsafe(
                            queue.put_nowait, ("chunk", txt, model_name, idx > 0, None)
                        )
                loop.call_soon_threadsafe(
                    queue.put_nowait,
                    ("done", "", model_name, idx > 0, (prompt_tokens, output_tokens)),
                )
                return
            except Exception as exc:
                last_err = exc
                logger.warning("Stream failed (model=%s, emitted=%s): %s", model_name, emitted_any, exc)
                if emitted_any:
                    # Don't restart a second stream mid-sentence; finish gracefully
                    loop.call_soon_threadsafe(
                        queue.put_nowait,
                        ("done", "", model_name, idx > 0, (prompt_tokens, output_tokens)),
                    )
                    return
        loop.call_soon_threadsafe(queue.put_nowait, ("error", str(last_err), models[0], True, None))

    task = loop.run_in_executor(None, _producer)
    try:
        while True:
            kind, text, model_name, fallback_used, usage = await queue.get()
            if kind == "chunk":
                yield text, model_name, fallback_used, None
            elif kind == "done":
                yield "", model_name, fallback_used, usage
                break
            elif kind == "error":
                raise RuntimeError(f"Gemini streaming failed: {text}")
    finally:
        cancel_event.set()
        await asyncio.wrap_future(task)
