from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "backend" / ".env")

DEFAULT_DB_PATH = PROJECT_ROOT / "storage" / "niyam.db"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000,"
    "http://127.0.0.1:3000,"
    "http://localhost:5173,"
    "http://127.0.0.1:5173"
)


def resolve_database_url(raw_url: str | None = None) -> str:
    """Resolve database URL anchored to PROJECT_ROOT for relative SQLite paths."""
    candidate = (raw_url or "").strip()
    if not candidate:
        return f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    if candidate.startswith("sqlite:///./"):
        relative = candidate.removeprefix("sqlite:///./")
        resolved = (PROJECT_ROOT / relative).resolve()
        return f"sqlite:///{resolved.as_posix()}"
    return candidate


@dataclass(frozen=True)
class Settings:
    database_url: str
    gemini_api_key: str | None
    gemini_model: str
    cors_origins: tuple[str, ...]
    max_question_chars: int = 2_000
    max_retrieval_results: int = 8


def get_settings() -> Settings:
    origins = os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    return Settings(
        database_url=resolve_database_url(os.getenv("DATABASE_URL")),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        cors_origins=tuple(item.strip() for item in origins.split(",") if item.strip()),
        max_question_chars=int(os.getenv("MAX_QUESTION_CHARS", "2000")),
        max_retrieval_results=int(os.getenv("MAX_RETRIEVAL_RESULTS", "8")),
    )
