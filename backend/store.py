"""
In-memory document registry with JSON-file persistence.
Survives server restarts — documents stay registered between sessions.
"""
import json
import os
import threading
from typing import Dict, Optional

_REGISTRY_FILE = "./data/documents.json"
_lock = threading.Lock()

# In-memory store: { document_id: { ...doc fields } }
_documents: Dict[str, dict] = {}


def _ensure_dir() -> None:
    os.makedirs(os.path.dirname(_REGISTRY_FILE), exist_ok=True)


def _persist() -> None:
    """Write current registry to disk (called after every mutation)."""
    try:
        _ensure_dir()
        with open(_REGISTRY_FILE, "w", encoding="utf-8") as f:
            json.dump(_documents, f, ensure_ascii=False, indent=2, default=str)
    except Exception as exc:
        print(f"[store] Warning: could not persist registry: {exc}")


def load_from_disk() -> None:
    """Call once at startup to restore persisted registry."""
    global _documents
    try:
        if os.path.exists(_REGISTRY_FILE):
            with open(_REGISTRY_FILE, "r", encoding="utf-8") as f:
                _documents = json.load(f)
            print(f"[store] Loaded {len(_documents)} document(s) from disk")
    except Exception as exc:
        print(f"[store] Warning: could not load registry: {exc}")
        _documents = {}


# ── CRUD ──────────────────────────────────────────────────────────────────────

def set_document(doc_id: str, doc: dict) -> None:
    with _lock:
        _documents[doc_id] = doc
        _persist()


def get_document(doc_id: str) -> Optional[dict]:
    return _documents.get(doc_id)


def delete_document(doc_id: str) -> bool:
    with _lock:
        if doc_id in _documents:
            del _documents[doc_id]
            _persist()
            return True
        return False


def list_documents() -> list[dict]:
    return sorted(
        list(_documents.values()),
        key=lambda d: d.get("uploaded_at", ""),
        reverse=True,
    )


def update_document(doc_id: str, **fields) -> Optional[dict]:
    with _lock:
        if doc_id not in _documents:
            return None
        _documents[doc_id].update(fields)
        _persist()
        return _documents[doc_id]
