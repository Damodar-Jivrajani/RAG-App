"""
Documents route — list, get, and health check.
GET /api/documents
GET /api/documents/{doc_id}
GET /api/documents/system/health
"""
from fastapi import APIRouter, HTTPException

import store
from config import settings
from services.vector_store import health_check


def _to_camel_case(snake_str: str) -> str:
    """Convert snake_case to camelCase."""
    parts = snake_str.split("_")
    return parts[0] + "".join(p.title() for p in parts[1:])


def _public(doc: dict) -> dict:
    """Convert to camelCase and strip internal fields before sending to client."""
    return {
        _to_camel_case(k): v
        for k, v in doc.items()
        if k != "file_path"
    }


router = APIRouter()


@router.get("")
async def list_documents():
    docs = [_public(d) for d in store.list_documents()]
    return {"success": True, "documents": docs}


@router.get("/system/health")
async def system_health():
    status: dict = {
        "server": "ok",
        "chromadb": "unknown",
        "openai": settings.has_openai,
        "gemini": settings.has_gemini,
    }

    try:
        health_check()
        status["chromadb"] = "ok"
    except Exception as exc:
        status["chromadb"] = f"error: {exc}"

    all_ok = status["chromadb"] == "ok" and (status["openai"] or status["gemini"])
    return {"success": all_ok, "status": status}


@router.get("/{doc_id}")
async def get_document(doc_id: str):
    doc = store.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"success": True, "document": _public(doc)}
