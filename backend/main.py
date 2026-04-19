"""
DocMind — RAG Pipeline Backend
FastAPI application entry point.
"""
from __future__ import annotations
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

import store
from config import settings
from routes.upload import router as upload_router
from routes.chat import router as chat_router
from routes.documents import router as documents_router

# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="DocMind RAG Pipeline",
    description="AI-powered document assistant with streaming RAG",
    version="1.0.0",
    docs_url="/api/docs" if settings.is_development else None,
    redoc_url=None,
)

# ── CORS ──────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.is_development else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API routes ────────────────────────────────────────────────────────────────

app.include_router(upload_router,    prefix="/api/upload",    tags=["upload"])
app.include_router(chat_router,      prefix="/api/chat",      tags=["chat"])
app.include_router(documents_router, prefix="/api/documents", tags=["documents"])

# ── Global error handler ──────────────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    print(f"[Error] {request.method} {request.url.path} — {exc}")
    return JSONResponse(
        status_code=500,
        content={"success": False, "error": {"message": str(exc)}},
    )

# ── Serve frontend static files ───────────────────────────────────────────────

_FRONTEND = Path(__file__).parent.parent / "frontend"

if _FRONTEND.exists():
    # Mount CSS and JS as static directories
    app.mount("/css", StaticFiles(directory=str(_FRONTEND / "css")), name="css")
    app.mount("/js",  StaticFiles(directory=str(_FRONTEND / "js")),  name="js")

    @app.get("/", include_in_schema=False)
    async def serve_index():
        return FileResponse(str(_FRONTEND / "index.html"))

    # SPA catch-all: any non-API path serves index.html
    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        index = _FRONTEND / "index.html"
        return FileResponse(str(index))

# ── Startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def on_startup():
    # Ensure required directories exist
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.CHROMA_DB_PATH).mkdir(parents=True, exist_ok=True)
    Path("./data").mkdir(parents=True, exist_ok=True)

    # Restore persisted document registry
    store.load_from_disk()

    print(f"\n🚀 DocMind RAG API running")
    print(f"   Environment  : {settings.ENV}")
    print(f"   OpenAI key   : {'✓ configured' if settings.has_openai else '✗ not set'}")
    print(f"   Gemini key   : {'✓ configured (fallback)' if settings.has_gemini else '✗ not set'}")
    print(f"   ChromaDB     : {settings.CHROMA_DB_PATH} (local persistent)")
    print(f"   API docs     : http://localhost:{settings.PORT}/api/docs\n")


# ── Dev entrypoint ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=settings.is_development,
        log_level="info",
    )
