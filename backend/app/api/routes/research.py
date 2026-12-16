from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.schemas import ResearchAsk, ResearchResponse
from app.services.research_pipeline import run_research_query

router = APIRouter(prefix="/research", tags=["research"])


@router.post("/ask", response_model=ResearchResponse)
def ask_research_question(payload: ResearchAsk, db: Session = Depends(get_db)) -> ResearchResponse:
    try:
        return run_research_query(
            session=db,
            question=payload.question,
            thread_id=payload.thread_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_research_request", "message": str(exc)},
        ) from exc
