from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import get_settings
from app.database.database import get_db
from app.database.models import User
from app.database.schemas import LlmSettingsResponse
from app.services.generation.llm_provider import validate_llm_configuration
from app.services.usage_service import get_usage_summary

router = APIRouter(tags=["settings_and_usage"])


@router.get("/settings/llm", response_model=LlmSettingsResponse)
def get_llm_settings(_user: User = Depends(get_current_user)) -> LlmSettingsResponse:
    status = validate_llm_configuration(get_settings())
    return LlmSettingsResponse(
        provider=status.provider,
        model=status.model,
        base_url=status.base_url,
        timeout_seconds=status.timeout_seconds,
        configured=status.configured,
        masked_api_key=status.masked_api_key,
        config_valid=status.config_valid,
        config_error=status.config_error,
    )


@router.get("/usage")
def get_usage_logs(
    matter_id: str | None = Query(default=None, max_length=64),
    user_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return get_usage_summary(
        db,
        current_user=current_user,
        matter_id=matter_id,
        user_id=user_id,
        limit=limit,
    )
