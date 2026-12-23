from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.database import get_db
from app.database.models import Chunk, Document, Section
from app.database.schemas import HealthResponse
from app.services.auth.auth_service import has_administrator

router = APIRouter(tags=["health"])


def _is_llm_configured() -> bool:
    settings = get_settings()
    if settings.llm_provider == "gemini":
        return bool(settings.llm_api_key or settings.gemini_api_key)
    if settings.llm_provider == "local_openai":
        return bool(settings.llm_base_url and settings.llm_model)
    return bool(settings.llm_api_key and settings.llm_model)


@router.get("/health", response_model=HealthResponse)
def get_health(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    llm_ok = _is_llm_configured()
    try:
        db.execute(text("SELECT 1"))
        doc_count = int(db.scalar(select(func.count(Document.id))) or 0)
        sec_count = int(db.scalar(select(func.count(Section.id))) or 0)
        chunk_count = int(db.scalar(select(func.count(Chunk.id))) or 0)
        auth_init = has_administrator(db)
        return HealthResponse(
            status="ok",
            database_connected=True,
            document_count=doc_count,
            section_count=sec_count,
            chunk_count=chunk_count,
            gemini_configured=bool(settings.gemini_api_key),
            llm_configured=llm_ok,
            llm_provider=settings.llm_provider,
            auth_initialized=auth_init,
            app_version=settings.app_version,
        )
    except SQLAlchemyError:
        return HealthResponse(
            status="degraded",
            database_connected=False,
            document_count=0,
            section_count=0,
            chunk_count=0,
            gemini_configured=bool(settings.gemini_api_key),
            llm_configured=llm_ok,
            llm_provider=settings.llm_provider,
            auth_initialized=False,
            app_version=settings.app_version,
        )
