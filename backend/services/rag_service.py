"""
RAG orchestration service.
Coordinates: file parsing → chunking → embedding → vector store → retrieval → LLM.
"""
from __future__ import annotations
import asyncio
from typing import AsyncGenerator

from config import settings
from services.file_parser import parse_file
from services.text_splitter import split_document
from services.embedding_service import generate_embeddings, generate_query_embedding
from services.vector_store import (
    add_chunks,
    similarity_search,
    get_embedding_provider,
    delete_collection,
)
from services.llm_service import stream_answer


# ── Ingest ────────────────────────────────────────────────────────────────────

async def ingest_document(
    document_id: str,
    file_path: str,
    file_name: str,
) -> dict:
    """
    Full ingestion pipeline:
      1. Parse file → text
      2. Split into overlapping chunks
      3. Embed chunks (OpenAI → Gemini fallback)
      4. Store in ChromaDB

    Returns dict with chunk_count, embedding_provider, character_count, metadata.
    """
    print(f"[RAG] Ingesting: {file_name} ({document_id})")

    # 1. Parse
    text, file_metadata = await asyncio.to_thread(parse_file, file_path)

    if not text or not text.strip():
        raise ValueError("No text could be extracted from the document.")

    # 2. Split
    chunks = split_document(
        text,
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        metadata={"document_id": document_id, "file_name": file_name},
    )

    if not chunks:
        raise ValueError("Document produced no text chunks after splitting.")

    print(f"[RAG] Split into {len(chunks)} chunks")

    # 3. Embed
    texts = [c.text for c in chunks]
    result = await generate_embeddings(texts)

    print(f"[RAG] Embedded {len(chunks)} chunks via {result.provider}")

    # 4. Store
    metadatas = [c.metadata for c in chunks]
    await asyncio.to_thread(
        add_chunks,
        document_id,
        texts,
        result.embeddings,
        metadatas,
        result.provider,
    )

    return {
        "chunk_count": len(chunks),
        "embedding_provider": result.provider,
        "character_count": len(text),
        "metadata": file_metadata,
    }


# ── Retrieve ──────────────────────────────────────────────────────────────────

async def retrieve_chunks(
    document_id: str,
    query: str,
    top_k: int | None = None,
) -> list[dict]:
    """Return the most relevant chunks for a query."""
    provider = await asyncio.to_thread(get_embedding_provider, document_id)
    query_embedding = await generate_query_embedding(query, provider)

    k = top_k or settings.TOP_K
    results = await asyncio.to_thread(similarity_search, document_id, query_embedding, k)

    # Filter by similarity threshold
    return [r for r in results if r["similarity"] >= settings.SIMILARITY_THRESHOLD]


def _build_context(chunks: list[dict]) -> str:
    if not chunks:
        return "No relevant context was found in the document for this question."
    return "\n\n---\n\n".join(
        f"[Excerpt {i + 1}]:\n{c['text']}"
        for i, c in enumerate(chunks)
    )


# ── Query (streaming) ─────────────────────────────────────────────────────────

async def query_document(
    document_id: str,
    question: str,
    history: list[dict],
) -> AsyncGenerator[str, None]:
    """
    Retrieve context for the question then stream an LLM answer.
    Returns an async generator of SSE strings.
    """
    chunks = await retrieve_chunks(document_id, question)
    context = _build_context(chunks)

    print(f"[RAG] Retrieved {len(chunks)} chunks for query")

    async for chunk in stream_answer(context, question, history):
        yield chunk


# ── Delete ────────────────────────────────────────────────────────────────────

async def remove_document(document_id: str) -> None:
    await asyncio.to_thread(delete_collection, document_id)
