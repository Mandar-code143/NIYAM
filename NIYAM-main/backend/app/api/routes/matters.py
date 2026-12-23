from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.database import get_db
from app.database.models import MatterMember, User
from app.database.schemas import (
    MatterCreate,
    MatterMemberAdd,
    MatterMemberResponse,
    MatterSummary,
    MatterUpdate,
    ThreadListResponse,
)
from app.services.matters.matter_service import (
    MatterError,
    add_matter_member,
    create_matter,
    get_matter_for_user,
    list_user_matters,
    update_matter_for_user,
    user_can_access_matter,
)
from app.services.threads.thread_service import list_threads

router = APIRouter(prefix="/matters", tags=["matters"])


@router.get("", response_model=list[MatterSummary])
def get_matters(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MatterSummary]:
    return list_user_matters(db, current_user.id)


@router.post("", response_model=MatterSummary, status_code=201)
def post_matter(
    payload: MatterCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MatterSummary:
    try:
        return create_matter(
            db,
            owner_user=current_user,
            name=payload.name,
            reference_code=payload.reference_code,
            description=payload.description,
        )
    except MatterError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/{matter_id}", response_model=MatterSummary)
def get_matter(
    matter_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MatterSummary:
    try:
        return get_matter_for_user(db, matter_id, current_user.id)
    except MatterError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.patch("/{matter_id}", response_model=MatterSummary)
def patch_matter(
    matter_id: str,
    payload: MatterUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MatterSummary:
    try:
        return update_matter_for_user(
            db,
            matter_id=matter_id,
            user_id=current_user.id,
            name=payload.name,
            reference_code=payload.reference_code,
            description=payload.description,
        )
    except MatterError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/{matter_id}/threads", response_model=ThreadListResponse)
def get_matter_threads(
    matter_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadListResponse:
    try:
        get_matter_for_user(db, matter_id, current_user.id)
    except MatterError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return list_threads(db, user_id=current_user.id, matter_id=matter_id, limit=100, offset=0)


@router.get("/{matter_id}/members", response_model=list[MatterMemberResponse])
def get_matter_members(
    matter_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MatterMemberResponse]:
    if not user_can_access_matter(db, matter_id, current_user.id):
        raise HTTPException(
            status_code=403,
            detail={"code": "matter_access_denied", "message": "Access to this matter is denied."},
        )
    rows = db.scalars(select(MatterMember).where(MatterMember.matter_id == matter_id)).all()
    results: list[MatterMemberResponse] = []
    for row in rows:
        u = db.get(User, row.user_id)
        if u is not None:
            results.append(
                MatterMemberResponse(
                    user_id=u.id,
                    username=u.username,
                    full_name=u.full_name,
                    email=u.email,
                    role=row.role,
                )
            )
    return results


@router.post("/{matter_id}/members", response_model=MatterMemberResponse, status_code=201)
def post_matter_member(
    matter_id: str,
    payload: MatterMemberAdd,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MatterMemberResponse:
    try:
        return add_matter_member(
            db,
            matter_id=matter_id,
            acting_user=current_user,
            target_user_id=payload.user_id,
            role=payload.role,
        )
    except MatterError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
