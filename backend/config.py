"""
Central configuration — reads from .env file.
All other modules import from here instead of os.getenv directly.
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # Server
    PORT: int = int(os.getenv("PORT", "8000"))
    ENV: str = os.getenv("ENV", "development")

    # AI providers
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_EMBED_MODEL: str = "text-embedding-3-small"
    OPENAI_CHAT_MODEL: str = "gpt-4o"
    OPENAI_EMBED_DIMS: int = 1536

    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_EMBED_MODEL: str = "models/gemini-embedding-001"
    GEMINI_CHAT_MODEL: str = "gemini-1.5-pro"
    GEMINI_EMBED_DIMS: int = 768

    # ChromaDB — local persistent (no Docker)
    CHROMA_DB_PATH: str = os.getenv("CHROMA_DB_PATH", "./chroma_db")

    # File upload
    UPLOAD_DIR: str = "./uploads"
    MAX_FILE_SIZE_MB: int = 50
    ALLOWED_EXTENSIONS: set = {
        ".pdf", ".txt", ".docx", ".doc",
        ".xlsx", ".xls", ".pptx", ".ppt", ".csv",
    }

    # RAG tuning
    CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "1500"))
    CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "150"))
    TOP_K: int = int(os.getenv("TOP_K", "5"))
    SIMILARITY_THRESHOLD: float = 0.3

    @property
    def is_development(self) -> bool:
        return self.ENV == "development"

    @property
    def has_openai(self) -> bool:
        """Check if OpenAI key is actually configured (not empty, not just spaces)."""
        key = (self.OPENAI_API_KEY or "").strip()
        return bool(key and key.startswith("sk-"))

    @property
    def has_gemini(self) -> bool:
        """Check if Gemini key is actually configured (not empty, not just spaces)."""
        key = (self.GEMINI_API_KEY or "").strip()
        return bool(key and key.startswith("AIza"))


settings = Settings()
