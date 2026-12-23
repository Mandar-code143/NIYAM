from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.database import get_db
from app.database.models import User
from app.database.schemas import (
    ThreadCreate,
    ThreadDetailResponse,
    ThreadListResponse,
    ThreadPinCreate,
    ThreadPinResponse,
    ThreadRename,
    ThreadSummary,
)
from app.services.threads.thread_service import (
    PinNotFoundError,
    PinValidationError,
    ThreadAccessDeniedError,
    ThreadNotFoundError,
    create_thread,
    create_thread_pin,
    delete_thread_pin,
    get_thread_detail,
    list_thread_pins,
    list_threads,
    rename_thread,
)

router = APIRouter(prefix="/threads", tags=["threads"])


@router.get("", response_model=ThreadListResponse)
def get_threads(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    matter_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadListResponse:
    return list_threads(db, limit=limit, offset=offset, user_id=current_user.id, matter_id=matter_id)


@router.post("", response_model=ThreadSummary, status_code=201)
def create_research_thread(
    payload: ThreadCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadSummary:
    try:
        return create_thread(
            db,
            payload.title,
            user_id=current_user.id,
            matter_id=payload.matter_id,
        )
    except ThreadAccessDeniedError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "thread_access_denied", "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_thread_title", "message": str(exc)},
        ) from exc


@router.get("/{thread_id}", response_model=ThreadDetailResponse)
def get_research_thread(
    thread_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadDetailResponse:
    try:
        return get_thread_detail(db, thread_id, user_id=current_user.id)
    except ThreadNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "thread_not_found", "message": str(exc)},
        ) from exc
    except ThreadAccessDeniedError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "thread_access_denied", "message": str(exc)},
        ) from exc


@router.patch("/{thread_id}", response_model=ThreadSummary)
def rename_research_thread(
    thread_id: str,
    payload: ThreadRename,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadSummary:
    try:
        return rename_thread(db, thread_id, payload.title, user_id=current_user.id)
    except ThreadNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "thread_not_found", "message": str(exc)},
        ) from exc
    except ThreadAccessDeniedError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "thread_access_denied", "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_thread_title", "message": str(exc)},
        ) from exc


@router.get("/{thread_id}/pins", response_model=list[ThreadPinResponse])
def get_thread_pins(
    thread_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ThreadPinResponse]:
    try:
        return list_thread_pins(db, thread_id, user_id=current_user.id)
    except ThreadNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "thread_not_found", "message": str(exc)},
        ) from exc
    except ThreadAccessDeniedError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "thread_access_denied", "message": str(exc)},
        ) from exc


@router.post("/{thread_id}/pins", response_model=ThreadPinResponse, status_code=201)
def add_thread_pin(
    thread_id: str,
    payload: ThreadPinCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadPinResponse:
    try:
        return create_thread_pin(db, thread_id, payload, user_id=current_user.id)
    except ThreadNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "thread_not_found", "message": str(exc)},
        ) from exc
    except ThreadAccessDeniedError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "thread_access_denied", "message": str(exc)},
        ) from exc
    except PinValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_pin_target", "message": str(exc)},
        ) from exc


@router.delete("/{thread_id}/pins/{pin_id}", status_code=204)
def remove_thread_pin(
    thread_id: str,
    pin_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    try:
        delete_thread_pin(db, thread_id, pin_id, user_id=current_user.id)
        return Response(status_code=204)
    except ThreadNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "thread_not_found", "message": str(exc)},
        ) from exc
    except ThreadAccessDeniedError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "thread_access_denied", "message": str(exc)},
        ) from exc
    except PinNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "pin_not_found", "message": str(exc)},
        ) from exc
