"""
Upload route — handles file ingestion and status polling.
POST  /api/upload
GET   /api/upload/status/{doc_id}
DELETE /api/upload/{doc_id}
"""
from __future__ import annotations
import asyncio
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse

import aiofiles

import store
from config import settings
from services.rag_service import ingest_document, remove_document

router = APIRouter()

_UPLOAD_DIR = Path(settings.UPLOAD_DIR)
_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ── Helpers ───────────────────────────────────────────────────────────────────

_FILE_ICONS = {
    ".pdf": "📕", ".docx": "📘", ".doc": "📘",
    ".xlsx": "📗", ".xls": "📗",
    ".pptx": "📙", ".ppt": "📙",
    ".txt": "📄", ".csv": "📊",
}


def _ext(filename: str) -> str:
    return Path(filename).suffix.lower()


def _safe_filename(original: str, doc_id: str) -> str:
    stem = Path(original).stem
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in stem)[:60]
    return f"{doc_id[:8]}_{safe}{_ext(original)}"


def _format_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 ** 2:
        return f"{n/1024:.1f} KB"
    return f"{n/1024**2:.1f} MB"


# ── Background ingestion ──────────────────────────────────────────────────────

async def _ingest_background(doc_id: str, file_path: str, original_name: str) -> None:
    try:
        result = await ingest_document(doc_id, file_path, original_name)
        store.update_document(
            doc_id,
            status="ready",
            chunk_count=result["chunk_count"],
            embedding_provider=result["embedding_provider"],
            character_count=result["character_count"],
        )
        print(f"[Upload] Ready: {original_name} ({doc_id})")
    except Exception as exc:
        print(f"[Upload] Ingestion failed for {doc_id}: {exc}")
        store.update_document(doc_id, status="error", error=str(exc))


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("")
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    """Upload a document and start background ingestion."""
    ext = _ext(file.filename or "")
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"File type '{ext}' is not supported. "
                   f"Allowed: {', '.join(sorted(settings.ALLOWED_EXTENSIONS))}",
        )

    # Check content length (files >50MB rejected)
    content = await file.read()
    if len(content) > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {settings.MAX_FILE_SIZE_MB} MB limit",
        )

    doc_id = str(uuid.uuid4())
    saved_name = _safe_filename(file.filename or "upload", doc_id)
    file_path = str(_UPLOAD_DIR / saved_name)

    async with aiofiles.open(file_path, "wb") as f:
        await f.write(content)

    doc = {
        "id": doc_id,
        "name": file.filename or saved_name,
        "filename": saved_name,
        "size": len(content),
        "size_human": _format_bytes(len(content)),
        "content_type": file.content_type or "application/octet-stream",
        "file_path": file_path,
        "status": "processing",
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "chunk_count": 0,
        "embedding_provider": None,
        "character_count": 0,
        "error": None,
    }
    store.set_document(doc_id, doc)

    background_tasks.add_task(_ingest_background, doc_id, file_path, file.filename or saved_name)

    return JSONResponse(status_code=202, content={"success": True, "document": _public(doc)})


@router.get("/status/{doc_id}")
async def get_status(doc_id: str):
    doc = store.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"success": True, "document": _public(doc)}


@router.delete("/{doc_id}")
async def delete_document(doc_id: str):
    doc = store.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    await remove_document(doc_id)

    # Delete uploaded file
    fp = doc.get("file_path", "")
    if fp and os.path.exists(fp):
        os.remove(fp)

    store.delete_document(doc_id)
    return {"success": True, "message": "Document deleted"}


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
