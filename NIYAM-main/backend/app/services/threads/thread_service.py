from __future__ import annotations

import json
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.database.models import (
    Answer,
    AnswerClaim,
    AnswerClaimCitation,
    Citation,
    Matter,
    MatterMember,
    Section,
    Thread,
    ThreadPin,
    utc_now,
)
from app.database.schemas import (
    CitationResponse,
    ClaimResponse,
    ClosestSectionResponse,
    ThreadAnswerResponse,
    ThreadDetailResponse,
    ThreadListResponse,
    ThreadPinCreate,
    ThreadPinResponse,
    ThreadSummary,
)
from app.services.citation_formatter import format_verified_citation


class ThreadNotFoundError(Exception):
    pass


class ThreadAccessDeniedError(Exception):
    pass


class PinNotFoundError(Exception):
    pass


class PinValidationError(Exception):
    pass


def _parse_json_dict(raw: str | None) -> dict[str, object]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _safe_canonical_citation(section: Section | None) -> str | None:
    if section is None or section.document is None:
        return None
    try:
        return format_verified_citation(section)
    except ValueError:
        return None


def _clean_title(title: str) -> str:
    cleaned = " ".join(title.strip().split())
    if not cleaned:
        raise ValueError("Thread title must not be blank.")
    if len(cleaned) > 200:
        raise ValueError("Thread title must not exceed 200 characters.")
    return cleaned


def _get_accessible_thread(session: Session, thread_id: str, user_id: str | None) -> Thread:
    thread = session.get(Thread, thread_id)
    if thread is None:
        raise ThreadNotFoundError(f"Thread '{thread_id}' not found")
    if user_id is not None:
        from app.services.matters.matter_service import user_can_access_thread

        if not user_can_access_thread(session, thread, user_id):
            raise ThreadAccessDeniedError("You do not have access to this research thread.")
    return thread


def _matter_name_for(session: Session, matter_id: str | None) -> str | None:
    if not matter_id:
        return None
    matter = session.get(Matter, matter_id)
    return matter.name if matter is not None else None


def create_thread(
    session: Session,
    title: str,
    *,
    user_id: str | None = None,
    matter_id: str | None = None,
) -> ThreadSummary:
    cleaned = _clean_title(title)
    clean_matter_id = matter_id.strip() if matter_id and matter_id.strip() else None
    if clean_matter_id is not None:
        matter = session.get(Matter, clean_matter_id)
        if matter is None:
            raise ValueError(f"Matter '{clean_matter_id}' not found.")
        if user_id is not None:
            from app.services.matters.matter_service import user_can_access_matter

            if not user_can_access_matter(session, clean_matter_id, user_id):
                raise ThreadAccessDeniedError("You do not have access to this matter.")

    now = utc_now()
    thread = Thread(
        id=str(uuid.uuid4()),
        title=cleaned,
        owner_user_id=user_id,
        matter_id=clean_matter_id,
        metadata_json=json.dumps({"created_via": "threads_api"}),
        created_at=now,
        updated_at=now,
    )
    session.add(thread)
    session.commit()
    session.refresh(thread)
    return ThreadSummary(
        id=thread.id,
        title=thread.title,
        owner_user_id=thread.owner_user_id,
        matter_id=thread.matter_id,
        matter_name=_matter_name_for(session, thread.matter_id),
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        answer_count=0,
        pin_count=0,
        latest_question=None,
    )


def list_threads(
    session: Session,
    limit: int = 25,
    offset: int = 0,
    *,
    user_id: str | None = None,
    matter_id: str | None = None,
) -> ThreadListResponse:
    base_stmt = select(Thread)
    count_stmt = select(func.count(Thread.id))

    if user_id is not None:
        accessible_matters = select(Matter.id).where(
            or_(
                Matter.owner_user_id == user_id,
                Matter.id.in_(
                    select(MatterMember.matter_id).where(MatterMember.user_id == user_id)
                ),
            )
        )
        access_cond = or_(
            Thread.owner_user_id == user_id,
            Thread.matter_id.in_(accessible_matters),
        )
        base_stmt = base_stmt.where(access_cond)
        count_stmt = count_stmt.where(access_cond)

    if matter_id is not None and matter_id.strip():
        clean_mid = matter_id.strip()
        base_stmt = base_stmt.where(Thread.matter_id == clean_mid)
        count_stmt = count_stmt.where(Thread.matter_id == clean_mid)

    total = int(session.scalar(count_stmt) or 0)
    threads = session.scalars(
        base_stmt
        .order_by(Thread.updated_at.desc(), Thread.created_at.desc(), Thread.id.asc())
        .offset(offset)
        .limit(limit)
    ).all()

    items: list[ThreadSummary] = []
    for thread in threads:
        answer_count = int(
            session.scalar(select(func.count(Answer.id)).where(Answer.thread_id == thread.id)) or 0
        )
        pin_count = int(
            session.scalar(select(func.count(ThreadPin.id)).where(ThreadPin.thread_id == thread.id))
            or 0
        )
        latest_question = session.scalar(
            select(Answer.question)
            .where(Answer.thread_id == thread.id)
            .order_by(Answer.created_at.desc(), Answer.id.desc())
            .limit(1)
        )
        items.append(
            ThreadSummary(
                id=thread.id,
                title=thread.title,
                owner_user_id=thread.owner_user_id,
                matter_id=thread.matter_id,
                matter_name=_matter_name_for(session, thread.matter_id),
                created_at=thread.created_at,
                updated_at=thread.updated_at,
                answer_count=answer_count,
                pin_count=pin_count,
                latest_question=latest_question,
            )
        )

    return ThreadListResponse(total=total, limit=limit, offset=offset, items=items)


def rename_thread(
    session: Session,
    thread_id: str,
    title: str,
    *,
    user_id: str | None = None,
) -> ThreadSummary:
    thread = _get_accessible_thread(session, thread_id, user_id)
    cleaned = _clean_title(title)
    thread.title = cleaned
    thread.updated_at = utc_now()
    session.commit()
    session.refresh(thread)

    answer_count = int(
        session.scalar(select(func.count(Answer.id)).where(Answer.thread_id == thread.id)) or 0
    )
    pin_count = int(
        session.scalar(select(func.count(ThreadPin.id)).where(ThreadPin.thread_id == thread.id)) or 0
    )
    latest_question = session.scalar(
        select(Answer.question)
        .where(Answer.thread_id == thread.id)
        .order_by(Answer.created_at.desc(), Answer.id.desc())
        .limit(1)
    )
    return ThreadSummary(
        id=thread.id,
        title=thread.title,
        owner_user_id=thread.owner_user_id,
        matter_id=thread.matter_id,
        matter_name=_matter_name_for(session, thread.matter_id),
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        answer_count=answer_count,
        pin_count=pin_count,
        latest_question=latest_question,
    )


def _hydrate_pin(pin: ThreadPin) -> ThreadPinResponse:
    if pin.target_type == "answer" and pin.answer is not None:
        excerpt = " ".join(pin.answer.answer_text.split())
        if len(excerpt) > 260:
            excerpt = f"{excerpt[:259].rstrip()}…"
        return ThreadPinResponse(
            id=pin.id,
            thread_id=pin.thread_id,
            target_type="answer",
            target_id=pin.answer.id,
            answer_id=pin.answer.id,
            section_id=None,
            title=pin.answer.question,
            document_id=None,
            document_title=None,
            provision_type=None,
            provision_number=None,
            canonical_citation=None,
            page_start=None,
            page_end=None,
            official_url=None,
            excerpt=excerpt,
            note=pin.note,
            suggestion_only=False,
            created_at=pin.created_at,
        )

    sec = pin.section
    doc = sec.document if sec is not None else None
    canonical = _safe_canonical_citation(sec)
    title = (
        f"{sec.provision_type.upper()} {sec.provision_number}"
        + (f" — {sec.heading}" if sec.heading else "")
        if sec is not None
        else (pin.section_id or "Unknown provision")
    )
    excerpt = " ".join(sec.full_text.split()) if sec is not None else None
    if excerpt and len(excerpt) > 260:
        excerpt = f"{excerpt[:259].rstrip()}…"

    return ThreadPinResponse(
        id=pin.id,
        thread_id=pin.thread_id,
        target_type="section",
        target_id=pin.section_id or "",
        answer_id=None,
        section_id=pin.section_id,
        title=title,
        document_id=sec.document_id if sec is not None else None,
        document_title=doc.title if doc is not None else None,
        provision_type=sec.provision_type if sec is not None else None,
        provision_number=sec.provision_number if sec is not None else None,
        canonical_citation=canonical,
        page_start=sec.page_start if sec is not None else None,
        page_end=sec.page_end if sec is not None else None,
        official_url=doc.official_url if doc is not None else None,
        excerpt=excerpt,
        note=pin.note,
        suggestion_only=pin.suggestion_only,
        created_at=pin.created_at,
    )


def _hydrate_closest_sections(session: Session, meta: dict[str, object]) -> list[ClosestSectionResponse]:
    raw_closest = meta.get("closest_sections")
    if isinstance(raw_closest, list) and raw_closest:
        hydrated: list[ClosestSectionResponse] = []
        for entry in raw_closest:
            if not isinstance(entry, dict):
                continue
            try:
                model = ClosestSectionResponse(**entry)
                model.suggestion_only = True
                hydrated.append(model)
            except Exception:
                continue
        if hydrated:
            return hydrated

    raw_ids = meta.get("closest_section_ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        return []

    sec_ids = [str(item) for item in raw_ids if item]
    sections = {
        row.id: row
        for row in session.scalars(
            select(Section).options(joinedload(Section.document)).where(Section.id.in_(sec_ids))
        ).all()
    }
    fallback: list[ClosestSectionResponse] = []
    for sec_id in sec_ids:
        sec = sections.get(sec_id)
        if sec is None or sec.document is None:
            continue
        fallback.append(
            ClosestSectionResponse(
                section_id=sec.id,
                document_id=sec.document_id,
                document_title=sec.document.title,
                provision_type=sec.provision_type,
                provision_number=sec.provision_number,
                heading=sec.heading,
                page_start=sec.page_start,
                page_end=sec.page_end,
                match_channels=[],
                suggestion_only=True,
                official_url=sec.document.official_url,
                reason="Stored closest provision suggestion",
            )
        )
    return fallback


def get_thread_detail(
    session: Session,
    thread_id: str,
    *,
    user_id: str | None = None,
) -> ThreadDetailResponse:
    thread = _get_accessible_thread(session, thread_id, user_id)

    answers = (
        session.scalars(
            select(Answer)
            .where(Answer.thread_id == thread_id)
            .options(
                joinedload(Answer.citations).joinedload(Citation.section).joinedload(Section.document),
                joinedload(Answer.claims).joinedload(AnswerClaim.claim_citations),
            )
            .order_by(Answer.created_at.asc(), Answer.id.asc())
        )
        .unique()
        .all()
    )

    answer_responses: list[ThreadAnswerResponse] = []
    for ans in answers:
        meta = _parse_json_dict(ans.retrieval_metadata_json)
        ordered_citations = sorted(ans.citations, key=lambda c: c.citation_order)
        citation_models: list[CitationResponse] = []
        for cit in ordered_citations:
            sec = cit.section
            doc = sec.document if sec is not None else None
            citation_models.append(
                CitationResponse(
                    section_id=cit.section_id,
                    document_id=sec.document_id if sec is not None else "",
                    document_title=doc.title if doc is not None else "",
                    provision_number=sec.provision_number if sec is not None else "",
                    heading=sec.heading if sec is not None else None,
                    page_start=cit.page_start,
                    page_end=cit.page_end,
                    official_url=doc.official_url if doc is not None else "",
                    verification_status=cit.verification_status,
                    excerpt=cit.cited_text,
                    chunk_id=cit.chunk_id,
                    canonical_citation=_safe_canonical_citation(sec),
                )
            )

        ordered_claims = sorted(ans.claims, key=lambda c: c.claim_order)
        claim_models = [
            ClaimResponse(
                text=claim.text,
                citation_ids=[
                    cc.section_id
                    for cc in sorted(claim.claim_citations, key=lambda item: item.citation_order)
                ],
                supported=claim.supported,
            )
            for claim in ordered_claims
        ]

        refusal_reason = (
            str(meta["refusal_reason"])
            if isinstance(meta.get("refusal_reason"), str)
            else (None if ans.answerable else ans.status)
        )
        closest = [] if ans.answerable else _hydrate_closest_sections(session, meta)

        answer_responses.append(
            ThreadAnswerResponse(
                id=ans.id,
                thread_id=ans.thread_id,
                question=ans.question,
                answer=ans.answer_text,
                answerable=ans.answerable,
                status=ans.status,
                model_name=ans.model_name,
                refusal_reason=refusal_reason,
                claims=claim_models,
                citations=citation_models,
                closest_sections=closest,
                retrieval=meta,
                created_at=ans.created_at,
            )
        )

    pins = list_thread_pins(session, thread_id, user_id=user_id)
    return ThreadDetailResponse(
        id=thread.id,
        title=thread.title,
        owner_user_id=thread.owner_user_id,
        matter_id=thread.matter_id,
        matter_name=_matter_name_for(session, thread.matter_id),
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        answer_count=len(answer_responses),
        answers=answer_responses,
        pins=pins,
    )


def list_thread_pins(
    session: Session,
    thread_id: str,
    *,
    user_id: str | None = None,
) -> list[ThreadPinResponse]:
    _get_accessible_thread(session, thread_id, user_id)
    pins = (
        session.scalars(
            select(ThreadPin)
            .where(ThreadPin.thread_id == thread_id)
            .options(
                joinedload(ThreadPin.answer),
                joinedload(ThreadPin.section).joinedload(Section.document),
            )
            .order_by(ThreadPin.created_at.desc(), ThreadPin.id.asc())
        )
        .unique()
        .all()
    )
    return [_hydrate_pin(pin) for pin in pins]


def create_thread_pin(
    session: Session,
    thread_id: str,
    payload: ThreadPinCreate,
    *,
    user_id: str | None = None,
) -> ThreadPinResponse:
    thread = _get_accessible_thread(session, thread_id, user_id)

    ans_id = payload.answer_id.strip() if payload.answer_id else None
    sec_id = payload.section_id.strip() if payload.section_id else None
    note = payload.note.strip() if payload.note else None

    if payload.target_type == "answer":
        if not ans_id or sec_id is not None:
            raise PinValidationError("Answer pins require answer_id and must omit section_id.")
        answer = session.get(Answer, ans_id)
        if answer is None:
            raise PinValidationError(f"Answer '{ans_id}' does not exist.")
        if answer.thread_id != thread_id:
            raise PinValidationError(
                f"Answer '{ans_id}' does not belong to thread '{thread_id}'."
            )
        existing = session.scalar(
            select(ThreadPin)
            .where(ThreadPin.thread_id == thread_id, ThreadPin.answer_id == ans_id)
            .options(joinedload(ThreadPin.answer))
        )
        if existing is not None:
            return _hydrate_pin(existing)

        pin = ThreadPin(
            id=str(uuid.uuid4()),
            thread_id=thread_id,
            target_type="answer",
            answer_id=ans_id,
            section_id=None,
            note=note,
            suggestion_only=False,
            created_at=utc_now(),
        )
    elif payload.target_type == "section":
        if not sec_id or ans_id is not None:
            raise PinValidationError("Section pins require section_id and must omit answer_id.")
        section = session.scalar(
            select(Section).options(joinedload(Section.document)).where(Section.id == sec_id)
        )
        if section is None or section.document is None:
            raise PinValidationError(f"Section '{sec_id}' does not exist.")
        if user_id is not None and section.document.visibility != "corpus" and section.document.uploaded_by_user_id != user_id:
            raise PinValidationError("You do not have permission to pin this private document section.")
        existing = session.scalar(
            select(ThreadPin)
            .where(ThreadPin.thread_id == thread_id, ThreadPin.section_id == sec_id)
            .options(joinedload(ThreadPin.section).joinedload(Section.document))
        )
        if existing is not None:
            return _hydrate_pin(existing)

        pin = ThreadPin(
            id=str(uuid.uuid4()),
            thread_id=thread_id,
            target_type="section",
            answer_id=None,
            section_id=sec_id,
            note=note,
            suggestion_only=bool(payload.suggestion_only),
            created_at=utc_now(),
        )
    else:
        raise PinValidationError(f"Unsupported pin target_type '{payload.target_type}'.")

    thread.updated_at = utc_now()
    session.add(pin)
    session.commit()

    hydrated = session.scalar(
        select(ThreadPin)
        .where(ThreadPin.id == pin.id)
        .options(
            joinedload(ThreadPin.answer),
            joinedload(ThreadPin.section).joinedload(Section.document),
        )
    )
    assert hydrated is not None
    return _hydrate_pin(hydrated)


def delete_thread_pin(
    session: Session,
    thread_id: str,
    pin_id: str,
    *,
    user_id: str | None = None,
) -> None:
    thread = _get_accessible_thread(session, thread_id, user_id)
    pin = session.scalar(
        select(ThreadPin).where(ThreadPin.id == pin_id, ThreadPin.thread_id == thread_id)
    )
    if pin is None:
        raise PinNotFoundError(f"Pin '{pin_id}' not found in thread '{thread_id}'")
    session.delete(pin)
    thread.updated_at = utc_now()
    session.commit()
