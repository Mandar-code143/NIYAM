from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "backend" / ".env")

DEFAULT_DB_PATH = PROJECT_ROOT / "storage" / "niyam.db"
DEFAULT_CHROMA_DIR = PROJECT_ROOT / "storage" / "chroma"
DEFAULT_UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"
DEFAULT_EVAL_FIXTURE_PATH = PROJECT_ROOT / "storage" / "evaluation" / "day3_legal_evaluation_40.json"
APP_VERSION = "1.0.3"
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


def resolve_project_path(raw_path: str | None, default_path: Path) -> Path:
    """Resolve relative storage paths consistently against PROJECT_ROOT."""
    candidate = (raw_path or "").strip()
    if not candidate:
        return default_path
    path = Path(candidate)
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    gemini_api_key: str | None
    gemini_model: str
    cors_origins: tuple[str, ...]
    app_version: str = APP_VERSION
    llm_provider: str = "gemini"
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 45.0
    session_ttl_hours: int = 24
    cookie_secure: bool = False
    demo_mode: bool = False
    cookie_name: str = "niyam_session"
    csrf_cookie_name: str = "niyam_csrf"
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15
    upload_dir: Path = DEFAULT_UPLOAD_DIR
    max_upload_bytes: int = 26_214_400
    enable_lan_cors: bool = False
    max_question_chars: int = 2_000
    max_request_body_bytes: int = 262_144
    max_retrieval_results: int = 8
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_device: str = "cpu"
    embedding_batch_size: int = 32
    embedding_normalize: bool = True
    chroma_persist_dir: Path = DEFAULT_CHROMA_DIR
    chroma_collection_name: str = "niyam_legal_chunks_v1"
    eval_fixture_path: Path = DEFAULT_EVAL_FIXTURE_PATH
    rrf_k: int = 60
    rrf_exact_weight: float = 3.0
    rrf_lexical_weight: float = 1.0
    rrf_semantic_weight: float = 1.0
    rrf_doc_hint_weight: float = 0.35
    retrieval_candidates_per_channel: int = 20
    min_semantic_similarity_threshold: float = 0.28
    min_top_lexical_score: float = 0.30
    closest_section_min_similarity: float = 0.22


def get_settings() -> Settings:
    origins = os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip() or None
    gemini_model = (os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    provider = (os.getenv("LLM_PROVIDER") or "gemini").strip().lower()
    raw_llm_key = (os.getenv("LLM_API_KEY") or "").strip() or None
    raw_llm_model = (os.getenv("LLM_MODEL") or "").strip()
    effective_key = raw_llm_key if raw_llm_key is not None else (gemini_key if provider == "gemini" else None)
    effective_model = raw_llm_model or (gemini_model if provider == "gemini" else "")
    raw_base_url = (os.getenv("LLM_BASE_URL") or "").strip() or None
    return Settings(
        database_url=resolve_database_url(os.getenv("DATABASE_URL")),
        gemini_api_key=gemini_key,
        gemini_model=gemini_model,
        cors_origins=tuple(item.strip() for item in origins.split(",") if item.strip()),
        app_version=APP_VERSION,
        llm_provider=provider,
        llm_base_url=raw_base_url,
        llm_api_key=effective_key,
        llm_model=effective_model,
        llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "45.0")),
        session_ttl_hours=int(os.getenv("SESSION_TTL_HOURS", "24")),
        cookie_secure=_parse_bool(os.getenv("COOKIE_SECURE"), False),
        demo_mode=_parse_bool(os.getenv("NIYAM_DEMO_MODE"), False),
        login_max_attempts=int(os.getenv("LOGIN_MAX_ATTEMPTS", "5")),
        login_lockout_minutes=int(os.getenv("LOGIN_LOCKOUT_MINUTES", "15")),
        upload_dir=resolve_project_path(os.getenv("UPLOAD_DIR"), DEFAULT_UPLOAD_DIR),
        max_upload_bytes=int(os.getenv("MAX_UPLOAD_BYTES", "26214400")),
        enable_lan_cors=_parse_bool(os.getenv("ENABLE_LAN_CORS"), False),
        max_question_chars=int(os.getenv("MAX_QUESTION_CHARS", "2000")),
        max_request_body_bytes=int(os.getenv("MAX_REQUEST_BODY_BYTES", "262144")),
        max_retrieval_results=int(os.getenv("MAX_RETRIEVAL_RESULTS", "8")),
        embedding_model=os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
        embedding_device=os.getenv("EMBEDDING_DEVICE", "cpu"),
        embedding_batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "32")),
        embedding_normalize=_parse_bool(os.getenv("EMBEDDING_NORMALIZE"), True),
        chroma_persist_dir=resolve_project_path(os.getenv("CHROMA_PERSIST_DIR"), DEFAULT_CHROMA_DIR),
        chroma_collection_name=os.getenv("CHROMA_COLLECTION_NAME", "niyam_legal_chunks_v1"),
        eval_fixture_path=resolve_project_path(os.getenv("EVAL_FIXTURE_PATH"), DEFAULT_EVAL_FIXTURE_PATH),
        rrf_k=int(os.getenv("RRF_K", "60")),
        rrf_exact_weight=float(os.getenv("RRF_EXACT_WEIGHT", "3.0")),
        rrf_lexical_weight=float(os.getenv("RRF_LEXICAL_WEIGHT", "1.0")),
        rrf_semantic_weight=float(os.getenv("RRF_SEMANTIC_WEIGHT", "1.0")),
        rrf_doc_hint_weight=float(os.getenv("RRF_DOC_HINT_WEIGHT", "0.35")),
        retrieval_candidates_per_channel=int(os.getenv("RETRIEVAL_CANDIDATES_PER_CHANNEL", "20")),
        min_semantic_similarity_threshold=float(os.getenv("MIN_SEMANTIC_SIMILARITY_THRESHOLD", "0.28")),
        min_top_lexical_score=float(os.getenv("MIN_TOP_LEXICAL_SCORE", "0.30")),
        closest_section_min_similarity=float(os.getenv("CLOSEST_SECTION_MIN_SIMILARITY", "0.22")),
    )
