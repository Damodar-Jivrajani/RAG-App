"""
ChromaDB vector store — runs locally as an embedded database.
No Docker, no server, no external process needed.
Data is persisted to CHROMA_DB_PATH on disk.
"""
from __future__ import annotations
import re
from typing import Optional

import chromadb
from chromadb.config import Settings

from config import settings as app_settings

# ── Client singleton ──────────────────────────────────────────────────────────

_client: Optional[chromadb.PersistentClient] = None


def _get_client() -> chromadb.PersistentClient:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path=app_settings.CHROMA_DB_PATH,
            settings=Settings(anonymized_telemetry=False),
        )
    return _client


# ── Helpers ───────────────────────────────────────────────────────────────────

def _collection_name(document_id: str) -> str:
    """Sanitise to valid ChromaDB collection name (3-63 alphanumeric + hyphens)."""
    safe = re.sub(r"[^a-z0-9]", "_", document_id.lower())
    return f"doc_{safe}"[:63]


# ── Public API ────────────────────────────────────────────────────────────────

def add_chunks(
    document_id: str,
    chunk_texts: list[str],
    embeddings: list[list[float]],
    metadatas: list[dict],
    embedding_provider: str,
) -> None:
    """
    Upsert document chunks + their precomputed embeddings into ChromaDB.
    Creates the collection if it doesn't exist.
    """
    client = _get_client()
    col = client.get_or_create_collection(
        name=_collection_name(document_id),
        metadata={
            "document_id": document_id,
            "embedding_provider": embedding_provider,
        },
    )

    ids = [f"{document_id}_chunk_{i}" for i in range(len(chunk_texts))]
    # ChromaDB metadata values must be str/int/float/bool — stringify nested dicts
    flat_metas = [
        {
            k: (str(v) if not isinstance(v, (str, int, float, bool)) else v)
            for k, v in m.items()
        }
        for m in metadatas
    ]

    col.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=chunk_texts,
        metadatas=flat_metas,
    )


def similarity_search(
    document_id: str,
    query_embedding: list[float],
    top_k: int = 5,
) -> list[dict]:
    """
    Return the top-k most similar chunks for a query embedding.
    Each result: {"text": str, "metadata": dict, "similarity": float}
    """
    client = _get_client()
    col = client.get_collection(name=_collection_name(document_id))
    count = col.count()
    if count == 0:
        return []

    n = min(top_k, count)
    results = col.query(
        query_embeddings=[query_embedding],
        n_results=n,
        include=["documents", "metadatas", "distances"],
    )

    docs      = results["documents"][0] or []
    metas     = results["metadatas"][0] or []
    distances = results["distances"][0] or []

    return [
        {
            "text": doc,
            "metadata": meta,
            # ChromaDB returns L2 distance; convert to 0-1 cosine-like score
            "similarity": max(0.0, 1.0 - dist / 2.0),
        }
        for doc, meta, dist in zip(docs, metas, distances)
    ]


def get_embedding_provider(document_id: str) -> str:
    """Return the provider used when the document was indexed."""
    client = _get_client()
    col = client.get_collection(name=_collection_name(document_id))
    return col.metadata.get("embedding_provider", "openai")


def delete_collection(document_id: str) -> None:
    """Delete a document's ChromaDB collection."""
    client = _get_client()
    name = _collection_name(document_id)
    try:
        client.delete_collection(name=name)
    except Exception:
        pass  # collection may not exist


def health_check() -> bool:
    """Verify ChromaDB is responsive."""
    client = _get_client()
    client.heartbeat()
    return True
