"""
Embedding service with OpenAI → Gemini automatic fallback.
Returns embeddings + the provider used (must match at query time).
"""
from __future__ import annotations
import asyncio
from dataclasses import dataclass
from typing import Literal

from config import settings

Provider = Literal["openai", "gemini"]

OPENAI_BATCH_SIZE = 96              # OpenAI supports true batching in one HTTP call
GEMINI_MAX_CONCURRENCY = 16         # parallel in-flight Gemini requests (per-text API)


@dataclass
class EmbeddingResult:
    embeddings: list[list[float]]
    provider: Provider
    dimensions: int


# ── OpenAI ────────────────────────────────────────────────────────────────────

async def _embed_openai(texts: list[str]) -> list[list[float]]:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    response = await client.embeddings.create(
        model=settings.OPENAI_EMBED_MODEL,
        input=texts,
    )
    return [item.embedding for item in response.data]


# ── Gemini ────────────────────────────────────────────────────────────────────

async def _embed_gemini(texts: list[str]) -> list[list[float]]:
    """
    Gemini's embed_content is one-text-per-call for embedding-001.
    We parallelize calls with a semaphore so N chunks take roughly
    N / concurrency wall-clock time instead of N * latency.
    """
    import google.generativeai as genai

    genai.configure(api_key=settings.GEMINI_API_KEY)
    sem = asyncio.Semaphore(GEMINI_MAX_CONCURRENCY)

    def _sync_one(text: str) -> list[float]:
        result = genai.embed_content(
            model=settings.GEMINI_EMBED_MODEL,
            content=text,
            task_type="retrieval_document",
        )
        return result["embedding"]

    async def _one(text: str) -> list[float]:
        async with sem:
            return await asyncio.to_thread(_sync_one, text)

    return await asyncio.gather(*(_one(t) for t in texts))


async def _embed_gemini_query(text: str) -> list[float]:
    import google.generativeai as genai

    genai.configure(api_key=settings.GEMINI_API_KEY)

    def _sync():
        result = genai.embed_content(
            model=settings.GEMINI_EMBED_MODEL,
            content=text,
            task_type="retrieval_query",
        )
        return result["embedding"]

    return await asyncio.to_thread(_sync)


# ── Public API ────────────────────────────────────────────────────────────────

async def generate_embeddings(texts: list[str]) -> EmbeddingResult:
    """
    Embed a list of texts.  Tries OpenAI first, falls back to Gemini.
    Processes in batches to respect API limits.
    """
    # Truncate inputs to safe length
    sanitized = [t[:8192] for t in texts]
    all_embeddings: list[list[float]] = []

    # Try OpenAI first (only if key is valid). OpenAI supports true batch
    # calls, and we fire those batches concurrently for further speedup.
    if settings.has_openai:
        try:
            print("[Embeddings] Trying OpenAI (text-embedding-3-small)...")
            batches = [
                sanitized[i : i + OPENAI_BATCH_SIZE]
                for i in range(0, len(sanitized), OPENAI_BATCH_SIZE)
            ]
            results = await asyncio.gather(*(_embed_openai(b) for b in batches))
            for r in results:
                all_embeddings.extend(r)
            print(f"[Embeddings] OpenAI ok ({len(all_embeddings)} vectors)")
            return EmbeddingResult(
                embeddings=all_embeddings,
                provider="openai",
                dimensions=settings.OPENAI_EMBED_DIMS,
            )
        except Exception as exc:
            print(f"[Embeddings] OpenAI failed: {type(exc).__name__}: {str(exc)[:120]}")
            all_embeddings = []

    # Fallback to Gemini — parallelized via semaphore inside _embed_gemini.
    if settings.has_gemini:
        try:
            print(f"[Embeddings] Falling back to Gemini ({settings.GEMINI_EMBED_MODEL})...")
            all_embeddings = await _embed_gemini(sanitized)
            print(f"[Embeddings] Gemini ok ({len(all_embeddings)} vectors)")
            return EmbeddingResult(
                embeddings=all_embeddings,
                provider="gemini",
                dimensions=settings.GEMINI_EMBED_DIMS,
            )
        except Exception as exc:
            print(f"[Embeddings] ⚠️  Gemini also failed: {type(exc).__name__}: {str(exc)[:100]}")

    # Both failed or neither is configured
    available = []
    if not settings.has_openai:
        available.append("OPENAI_API_KEY (not configured)")
    if not settings.has_gemini:
        available.append("GEMINI_API_KEY (not configured)")

    error_msg = (
        "❌ No embedding provider available!\n"
        f"   Missing: {', '.join(available) if available else 'Both providers'}\n"
        f"   OpenAI configured: {settings.has_openai}\n"
        f"   Gemini configured: {settings.has_gemini}\n"
        "   Please add at least one valid API key to .env"
    )
    print(error_msg)
    raise RuntimeError(error_msg)


async def generate_query_embedding(text: str, provider: Provider) -> list[float]:
    """
    Embed a single query using the specified provider.
    The provider MUST match the one used during document indexing.
    Falls back if the provider fails.
    """
    sanitized = text[:8192]

    if provider == "openai":
        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            response = await client.embeddings.create(
                model=settings.OPENAI_EMBED_MODEL,
                input=[sanitized],
            )
            return response.data[0].embedding
        except Exception as exc:
            print(f"[Query Embedding] OpenAI failed: {exc}, trying Gemini fallback...")
            if settings.has_gemini:
                try:
                    return await _embed_gemini_query(sanitized)
                except Exception as e2:
                    print(f"[Query Embedding] Gemini fallback also failed: {e2}")
                    raise
            raise

    if provider == "gemini":
        try:
            return await _embed_gemini_query(sanitized)
        except Exception as exc:
            print(f"[Query Embedding] Gemini failed: {exc}, trying OpenAI fallback...")
            if settings.has_openai:
                try:
                    from openai import AsyncOpenAI
                    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
                    response = await client.embeddings.create(
                        model=settings.OPENAI_EMBED_MODEL,
                        input=[sanitized],
                    )
                    return response.data[0].embedding
                except Exception as e2:
                    print(f"[Query Embedding] OpenAI fallback also failed: {e2}")
                    raise
            raise

    raise ValueError(f"Unknown provider: {provider}")
