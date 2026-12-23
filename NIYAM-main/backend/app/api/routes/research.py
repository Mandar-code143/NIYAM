from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.database import get_db
from app.database.models import User
from app.database.schemas import ResearchAsk, ResearchResponse
from app.services.matters.matter_service import MatterError
from app.services.research_pipeline import run_research_query
from app.services.threads.thread_service import ThreadAccessDeniedError

router = APIRouter(prefix="/research", tags=["research"])


@router.post("/ask", response_model=ResearchResponse)
def ask_research_question(
    payload: ResearchAsk,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    try:
        return run_research_query(
            session=db,
            question=payload.question,
            thread_id=payload.thread_id,
            matter_id=payload.matter_id,
            user_id=current_user.id,
        )
    except (ThreadAccessDeniedError, MatterError) as exc:
        status = exc.status_code if isinstance(exc, MatterError) else 403
        code = exc.code if isinstance(exc, MatterError) else "thread_access_denied"
        raise HTTPException(
            status_code=status,
            detail={"code": code, "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_research_request", "message": str(exc)},
        ) from exc
