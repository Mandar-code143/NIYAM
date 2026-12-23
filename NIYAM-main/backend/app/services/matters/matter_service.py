from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database.models import (
    Document,
    Matter,
    MatterMember,
    Thread,
    User,
    utc_now,
)
from app.database.schemas import MatterMemberResponse, MatterSummary


class MatterError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def user_can_access_matter(session: Session, matter_id: str, user_id: str) -> bool:
    matter = session.get(Matter, matter_id)
    if matter is None:
        return False
    if matter.owner_user_id == user_id:
        return True
    member = session.scalar(
        select(MatterMember).where(
            MatterMember.matter_id == matter_id,
            MatterMember.user_id == user_id,
        )
    )
    return member is not None


def user_can_access_thread(session: Session, thread: Thread, user_id: str) -> bool:
    if thread.owner_user_id == user_id:
        return True
    if thread.matter_id is not None and user_can_access_matter(session, thread.matter_id, user_id):
        return True
    return False


def get_accessible_document_ids(session: Session, user_id: str | None) -> list[str] | None:
    """
    When user_id is None (internal/eval benchmark), return None (unfiltered corpus + non-private).
    When user_id is provided, restrict to shared corpus docs plus that user's private uploads.
    """
    if user_id is None:
        rows = session.scalars(select(Document.id).where(Document.visibility == "corpus")).all()
        return list(rows)
    rows = session.scalars(
        select(Document.id).where(
            or_(
                Document.visibility == "corpus",
                Document.uploaded_by_user_id == user_id,
            )
        )
    ).all()
    return list(rows)


def _to_matter_summary(session: Session, matter: Matter) -> MatterSummary:
    thread_count = int(
        session.scalar(select(func.count(Thread.id)).where(Thread.matter_id == matter.id)) or 0
    )
    return MatterSummary(
        id=matter.id,
        name=matter.name,
        reference_code=matter.reference_code,
        description=matter.description,
        owner_user_id=matter.owner_user_id,
        thread_count=thread_count,
        created_at=matter.created_at,
        updated_at=matter.updated_at,
    )


def create_matter(
    session: Session,
    *,
    owner_user: User,
    name: str,
    reference_code: str | None = None,
    description: str | None = None,
) -> MatterSummary:
    clean_name = " ".join(name.strip().split())
    if not clean_name or len(clean_name) > 240:
        raise MatterError("invalid_matter_name", "Matter name must be 1-240 characters.", 422)
    clean_ref = " ".join(reference_code.strip().split())[:80] if reference_code and reference_code.strip() else None
    clean_desc = description.strip()[:2000] if description and description.strip() else None

    now = utc_now()
    matter = Matter(
        id=str(uuid.uuid4()),
        name=clean_name,
        reference_code=clean_ref,
        description=clean_desc,
        owner_user_id=owner_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(matter)
    session.flush()
    session.add(
        MatterMember(
            id=str(uuid.uuid4()),
            matter_id=matter.id,
            user_id=owner_user.id,
            role="owner",
            created_at=now,
        )
    )
    session.commit()
    session.refresh(matter)
    return _to_matter_summary(session, matter)


def list_user_matters(session: Session, user_id: str) -> list[MatterSummary]:
    member_matter_ids = select(MatterMember.matter_id).where(MatterMember.user_id == user_id)
    matters = session.scalars(
        select(Matter)
        .where(or_(Matter.owner_user_id == user_id, Matter.id.in_(member_matter_ids)))
        .order_by(Matter.updated_at.desc(), Matter.created_at.desc())
    ).all()
    return [_to_matter_summary(session, m) for m in matters]


def get_matter_for_user(session: Session, matter_id: str, user_id: str) -> MatterSummary:
    matter = session.get(Matter, matter_id)
    if matter is None:
        raise MatterError("matter_not_found", f"Matter '{matter_id}' not found.", 404)
    if not user_can_access_matter(session, matter_id, user_id):
        raise MatterError("matter_access_denied", "You do not have access to this matter.", 403)
    return _to_matter_summary(session, matter)


def update_matter_for_user(
    session: Session,
    *,
    matter_id: str,
    user_id: str,
    name: str | None = None,
    reference_code: str | None = None,
    description: str | None = None,
) -> MatterSummary:
    matter = session.get(Matter, matter_id)
    if matter is None:
        raise MatterError("matter_not_found", f"Matter '{matter_id}' not found.", 404)
    if matter.owner_user_id != user_id:
        raise MatterError("matter_access_denied", "Only the matter owner can modify matter details.", 403)
    if name is not None:
        clean = " ".join(name.strip().split())
        if not clean or len(clean) > 240:
            raise MatterError("invalid_matter_name", "Matter name must be 1-240 characters.", 422)
        matter.name = clean
    if reference_code is not None:
        matter.reference_code = " ".join(reference_code.strip().split())[:80] or None
    if description is not None:
        matter.description = description.strip()[:2000] or None
    matter.updated_at = utc_now()
    session.commit()
    session.refresh(matter)
    return _to_matter_summary(session, matter)


def add_matter_member(
    session: Session,
    *,
    matter_id: str,
    acting_user: User,
    target_user_id: str,
    role: str = "contributor",
) -> MatterMemberResponse:
    matter = session.get(Matter, matter_id)
    if matter is None:
        raise MatterError("matter_not_found", f"Matter '{matter_id}' not found.", 404)
    if matter.owner_user_id != acting_user.id and acting_user.role != "administrator":
        raise MatterError("matter_access_denied", "Only matter owners or administrators can add members.", 403)
    target = session.get(User, target_user_id)
    if target is None or not target.is_active:
        raise MatterError("user_not_found", "Target active user account not found.", 404)

    existing = session.scalar(
        select(MatterMember).where(MatterMember.matter_id == matter_id, MatterMember.user_id == target.id)
    )
    if existing is None:
        existing = MatterMember(
            id=str(uuid.uuid4()),
            matter_id=matter_id,
            user_id=target.id,
            role=role,
            created_at=utc_now(),
        )
        session.add(existing)
    else:
        existing.role = role
    session.commit()
    return MatterMemberResponse(
        user_id=target.id,
        username=target.username,
        full_name=target.full_name,
        email=target.email,
        role=existing.role,
    )
