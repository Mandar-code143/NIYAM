from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.database import get_db
from app.database.models import Chunk, Document, Section
from app.database.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        doc_count = int(db.scalar(select(func.count(Document.id))) or 0)
        sec_count = int(db.scalar(select(func.count(Section.id))) or 0)
        chunk_count = int(db.scalar(select(func.count(Chunk.id))) or 0)
        return HealthResponse(
            status="ok",
            database_connected=True,
            document_count=doc_count,
            section_count=sec_count,
            chunk_count=chunk_count,
            gemini_configured=bool(settings.gemini_api_key),
        )
    except SQLAlchemyError:
        return HealthResponse(
            status="degraded",
            database_connected=False,
            document_count=0,
            section_count=0,
            chunk_count=0,
            gemini_configured=bool(settings.gemini_api_key),
        )
