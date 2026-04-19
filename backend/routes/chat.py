"""
Chat route — streams a RAG-powered answer via Server-Sent Events.
POST /api/chat
"""
from __future__ import annotations
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

import store
from services.rag_service import query_document

router = APIRouter()


class ChatRequest(BaseModel):
    documentId: str
    message: str = Field(..., min_length=1, max_length=4096)
    history: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("history")
    @classmethod
    def validate_history(cls, v: list) -> list:
        valid = []
        for m in v:
            if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str):
                valid.append({"role": m["role"], "content": m["content"]})
        return valid[-20:]  # cap to last 20 turns


@router.post("")
async def chat(req: ChatRequest):
    doc = store.get_document(req.documentId)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc["status"] == "processing":
        raise HTTPException(status_code=409, detail="Document is still being processed. Please wait.")
    if doc["status"] == "error":
        raise HTTPException(status_code=422, detail=f"Document ingestion failed: {doc.get('error')}")

    async def event_stream():
        async for chunk in query_document(req.documentId, req.message, req.history):
            yield chunk

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
