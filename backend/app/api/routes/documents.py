from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.database.database import get_db
from app.database.models import Document, LegalStatus, PageExtraction, Section, User
from app.database.schemas import (
    DocumentResponse,
    LegalStatusSummary,
    LibrarySearchItem,
    LibrarySearchResponse,
    SectionDetail,
    SectionListResponse,
    SectionSummary,
)
from app.services.citation_formatter import format_verified_citation
from app.services.ingestion.custom_ingestion_service import (
    CustomIngestionError,
    import_official_url_document,
    ingest_uploaded_file,
    retry_custom_document,
)
from app.services.ingestion.download_service import read_manifest
from app.services.ingestion.source_registry import SOURCE_BY_ID, SOURCES

router = APIRouter(tags=["documents"])


def _can_access_doc(doc: Document, user: User) -> bool:
    return doc.visibility == "corpus" or doc.uploaded_by_user_id == user.id


def _parse_warnings(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return [str(item) for item in val] if isinstance(val, list) else []
    except json.JSONDecodeError:
        return []


@router.get("/documents", response_model=list[DocumentResponse])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    db_docs = {doc.id: doc for doc in db.scalars(select(Document)).all()}
    manifest = read_manifest()
    now = datetime.now(timezone.utc)
    results: list[DocumentResponse] = []

    def _serialize_db_doc(db_doc: Document) -> DocumentResponse:
        prov_count = int(
            db.scalar(select(func.count(Section.id)).where(Section.document_id == db_doc.id)) or 0
        )
        ext_page_count = int(
            db.scalar(
                select(func.count(PageExtraction.id)).where(
                    PageExtraction.document_id == db_doc.id,
                    PageExtraction.extraction_status.in_(["extracted", "needs_review"]),
                )
            )
            or 0
        )
        m_entry = manifest.get(db_doc.id, {})
        total_pages = db_doc.page_count or (
            int(m_entry["page_count"]) if isinstance(m_entry.get("page_count"), int) else None
        )
        return DocumentResponse(
            id=db_doc.id,
            title=db_doc.title,
            short_title=db_doc.short_title,
            document_type=db_doc.document_type,
            jurisdiction=db_doc.jurisdiction,
            year=db_doc.year,
            issuing_authority=db_doc.issuing_authority,
            official_url=db_doc.official_url,
            source_file_path=db_doc.source_file_path,
            source_sha256=db_doc.source_sha256,
            source_version=db_doc.source_version,
            ingestion_status=db_doc.ingestion_status,
            extraction_status=db_doc.extraction_status,
            provision_count=prov_count,
            extracted_page_count=ext_page_count,
            page_count=total_pages,
            warnings=_parse_warnings(db_doc.warnings_json),
            is_custom_upload=bool(db_doc.is_custom_upload),
            visibility=db_doc.visibility,
            uploaded_by_user_id=db_doc.uploaded_by_user_id,
            source_format=db_doc.source_format,
            created_at=db_doc.created_at,
            updated_at=db_doc.updated_at,
        )

    for source in SOURCES:
        db_doc = db_docs.get(source.document_id)
        m_entry = manifest.get(source.document_id, {})
        if db_doc is not None:
            if _can_access_doc(db_doc, current_user):
                results.append(_serialize_db_doc(db_doc))
        else:
            file_exists = source.file_path.exists()
            m_sha = str(m_entry["sha256"]) if m_entry.get("sha256") else None
            m_pages = int(m_entry["page_count"]) if isinstance(m_entry.get("page_count"), int) else None
            m_warnings = (
                [str(w) for w in m_entry["warnings"]]
                if isinstance(m_entry.get("warnings"), list)
                else ([] if file_exists else [f"Source PDF missing at data/raw/{source.expected_filename}"])
            )
            results.append(
                DocumentResponse(
                    id=source.document_id,
                    title=source.title,
                    short_title=source.short_title,
                    document_type=source.document_type,
                    jurisdiction=source.jurisdiction,
                    year=source.year,
                    issuing_authority=source.issuing_authority,
                    official_url=source.landing_page_url,
                    source_file_path=f"data/raw/{source.expected_filename}" if file_exists else None,
                    source_sha256=m_sha,
                    source_version=source.source_version,
                    ingestion_status="registered" if file_exists else "missing_source",
                    extraction_status="pending",
                    provision_count=0,
                    extracted_page_count=0,
                    page_count=m_pages,
                    warnings=m_warnings,
                    is_custom_upload=False,
                    visibility="corpus",
                    uploaded_by_user_id=None,
                    source_format="pdf",
                    created_at=now,
                    updated_at=now,
                )
            )

    custom_docs = sorted(
        (d for doc_id, d in db_docs.items() if doc_id not in SOURCE_BY_ID and _can_access_doc(d, current_user)),
        key=lambda d: d.created_at,
        reverse=True,
    )
    for custom_doc in custom_docs:
        results.append(_serialize_db_doc(custom_doc))

    return results


@router.get("/documents/{document_id}/sections", response_model=SectionListResponse)
def list_document_sections(
    document_id: str,
    search: str | None = Query(default=None, max_length=200),
    provision_type: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SectionListResponse:
    db_doc = db.get(Document, document_id)
    if document_id not in SOURCE_BY_ID and db_doc is None:
        raise HTTPException(status_code=404, detail={"code": "document_not_found", "message": f"Unknown document '{document_id}'"})
    if db_doc is not None and not _can_access_doc(db_doc, current_user):
        raise HTTPException(status_code=403, detail={"code": "document_access_denied", "message": "Access to this document is restricted."})

    base_stmt = select(Section).where(Section.document_id == document_id)
    count_stmt = select(func.count(Section.id)).where(Section.document_id == document_id)

    if provision_type:
        base_stmt = base_stmt.where(Section.provision_type == provision_type)
        count_stmt = count_stmt.where(Section.provision_type == provision_type)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        cond = or_(
            Section.provision_number.ilike(pattern),
            Section.heading.ilike(pattern),
            Section.full_text.ilike(pattern),
        )
        base_stmt = base_stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        base_stmt.order_by(Section.page_start.asc(), Section.id.asc()).offset(offset).limit(limit)
    ).all()

    items = [
        SectionSummary(
            id=row.id,
            document_id=row.document_id,
            parent_section_id=row.parent_section_id,
            provision_type=row.provision_type,
            provision_number=row.provision_number,
            heading=row.heading,
            part_name=row.part_name,
            chapter_name=row.chapter_name,
            hierarchy_path=row.hierarchy_path,
            page_start=row.page_start,
            page_end=row.page_end,
            parse_status=row.parse_status,
            parse_confidence=row.parse_confidence,
        )
        for row in rows
    ]
    return SectionListResponse(
        document_id=document_id,
        total=total,
        limit=limit,
        offset=offset,
        items=items,
    )


@router.get("/sections/{section_id}", response_model=SectionDetail)
def get_section_detail(
    section_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SectionDetail:
    section = db.scalar(
        select(Section).options(joinedload(Section.document)).where(Section.id == section_id)
    )
    if section is None or section.document is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "section_not_found", "message": f"Provision '{section_id}' not found"},
        )
    if not _can_access_doc(section.document, current_user):
        raise HTTPException(
            status_code=403,
            detail={"code": "document_access_denied", "message": "Access to this provision is restricted."},
        )

    doc = section.document
    canonical = None
    try:
        canonical = format_verified_citation(section)
    except ValueError:
        canonical = None

    ls_row = db.scalar(
        select(LegalStatus)
        .where(LegalStatus.provision_id == section.id)
        .order_by(LegalStatus.verified_at.desc())
    )
    legal_status_payload = (
        LegalStatusSummary(
            status=ls_row.status,
            effective_from=ls_row.effective_from.isoformat() if ls_row.effective_from else None,
            effective_to=ls_row.effective_to.isoformat() if ls_row.effective_to else None,
            notification_source_id=ls_row.notification_source_id,
            verified_at=ls_row.verified_at,
        )
        if ls_row is not None
        else LegalStatusSummary(status="unverified")
    )

    return SectionDetail(
        id=section.id,
        document_id=section.document_id,
        parent_section_id=section.parent_section_id,
        provision_type=section.provision_type,
        provision_number=section.provision_number,
        heading=section.heading,
        part_name=section.part_name,
        chapter_name=section.chapter_name,
        hierarchy_path=section.hierarchy_path,
        page_start=section.page_start,
        page_end=section.page_end,
        parse_status=section.parse_status,
        parse_confidence=section.parse_confidence,
        full_text=section.full_text,
        warnings=_parse_warnings(section.warnings_json),
        document_title=doc.title,
        official_url=doc.official_url,
        source_sha256=doc.source_sha256,
        source_version=doc.source_version,
        canonical_citation=canonical,
        legal_status=legal_status_payload,
    )


def _build_search_excerpt(text: str, query: str, max_chars: int = 240) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned
    idx = cleaned.lower().find(query.lower())
    if idx < 0:
        return f"{cleaned[: max_chars - 1].rstrip()}…"
    start = max(0, idx - 60)
    end = min(len(cleaned), start + max_chars)
    snippet = cleaned[start:end].strip()
    if start > 0:
        snippet = f"…{snippet}"
    if end < len(cleaned):
        snippet = f"{snippet}…"
    return snippet


@router.get("/library/search", response_model=LibrarySearchResponse)
def search_library_provisions(
    q: str = Query(..., min_length=1, max_length=200),
    document_id: str | None = Query(default=None, max_length=80),
    provision_type: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LibrarySearchResponse:
    cleaned_q = " ".join(q.strip().split())
    if not cleaned_q:
        raise HTTPException(
            status_code=422,
            detail={"code": "empty_search_query", "message": "Search query must not be blank."},
        )

    pattern = f"%{cleaned_q}%"
    visibility_filter = or_(
        Document.visibility == "corpus",
        Document.uploaded_by_user_id == current_user.id,
    )
    base_stmt = (
        select(Section)
        .join(Document, Section.document_id == Document.id)
        .options(joinedload(Section.document))
        .where(visibility_filter)
    )
    count_stmt = (
        select(func.count(Section.id))
        .join(Document, Section.document_id == Document.id)
        .where(visibility_filter)
    )

    if document_id and document_id.strip():
        doc_filter = document_id.strip()
        target_doc = db.get(Document, doc_filter)
        if doc_filter not in SOURCE_BY_ID and target_doc is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "document_not_found", "message": f"Unknown document '{doc_filter}'"},
            )
        if target_doc is not None and not _can_access_doc(target_doc, current_user):
            raise HTTPException(
                status_code=403,
                detail={"code": "document_access_denied", "message": "Access to this document is restricted."},
            )
        base_stmt = base_stmt.where(Section.document_id == doc_filter)
        count_stmt = count_stmt.where(Section.document_id == doc_filter)

    if provision_type and provision_type.strip():
        ptype = provision_type.strip()
        base_stmt = base_stmt.where(Section.provision_type == ptype)
        count_stmt = count_stmt.where(Section.provision_type == ptype)

    norm_ident = cleaned_q.lower().replace("section", "").replace("rule", "").strip()
    ident_conditions = [
        Section.provision_number.ilike(pattern),
        Section.heading.ilike(pattern),
        Section.full_text.ilike(pattern),
        Section.chapter_name.ilike(pattern),
        Section.part_name.ilike(pattern),
        Document.title.ilike(pattern),
        Document.short_title.ilike(pattern),
    ]
    if norm_ident and norm_ident != cleaned_q.lower():
        ident_conditions.append(Section.provision_number.ilike(f"%{norm_ident}%"))
    cond = or_(*ident_conditions)
    base_stmt = base_stmt.where(cond)
    count_stmt = count_stmt.where(cond)

    # Prioritize exact provision identifier matches before heading and body hits.
    rank_expr = case(
        (func.lower(Section.provision_number) == norm_ident, 0),
        (Section.provision_number.ilike(pattern), 1),
        (Section.provision_number.ilike(f"%{norm_ident}%") if norm_ident else Section.provision_number.ilike(pattern), 1),
        (Section.heading.ilike(pattern), 2),
        else_=3,
    )

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        base_stmt.order_by(rank_expr.asc(), Section.document_id.asc(), Section.page_start.asc(), Section.id.asc())
        .offset(offset)
        .limit(limit)
    ).all()

    items: list[LibrarySearchItem] = []
    for row in rows:
        doc = row.document
        canonical = None
        if doc is not None:
            try:
                canonical = format_verified_citation(row)
            except ValueError:
                canonical = None
        items.append(
            LibrarySearchItem(
                section_id=row.id,
                document_id=row.document_id,
                document_title=doc.title if doc else row.document_id,
                document_short_title=doc.short_title if doc else row.document_id,
                provision_type=row.provision_type,
                provision_number=row.provision_number,
                heading=row.heading,
                part_name=row.part_name,
                chapter_name=row.chapter_name,
                hierarchy_path=row.hierarchy_path,
                page_start=row.page_start,
                page_end=row.page_end,
                parse_status=row.parse_status,
                match_excerpt=_build_search_excerpt(row.full_text, cleaned_q),
                canonical_citation=canonical,
            )
        )

    return LibrarySearchResponse(
        query=cleaned_q,
        total=total,
        limit=limit,
        offset=offset,
        items=items,
    )


class DocumentUrlImportRequest(BaseModel):
    url: str = Field(min_length=8, max_length=1000)
    title: str = Field(min_length=1, max_length=350)
    document_type: str = Field(default="act", max_length=40)
    year: int = Field(default=2025, ge=1850, le=2100)
    jurisdiction: str = Field(default="India", max_length=120)
    issuing_authority: str = Field(default="Official Government Source", max_length=240)
    visibility: str = Field(default="private", max_length=24)


def _doc_to_response(db: Session, doc: Document) -> DocumentResponse:
    prov_count = int(db.scalar(select(func.count(Section.id)).where(Section.document_id == doc.id)) or 0)
    ext_page_count = int(
        db.scalar(
            select(func.count(PageExtraction.id)).where(
                PageExtraction.document_id == doc.id,
                PageExtraction.extraction_status.in_(["extracted", "needs_review"]),
            )
        )
        or 0
    )
    return DocumentResponse(
        id=doc.id,
        title=doc.title,
        short_title=doc.short_title,
        document_type=doc.document_type,
        jurisdiction=doc.jurisdiction,
        year=doc.year,
        issuing_authority=doc.issuing_authority,
        official_url=doc.official_url,
        source_file_path=doc.source_file_path,
        source_sha256=doc.source_sha256,
        source_version=doc.source_version,
        ingestion_status=doc.ingestion_status,
        extraction_status=doc.extraction_status,
        provision_count=prov_count,
        extracted_page_count=ext_page_count,
        page_count=doc.page_count,
        warnings=_parse_warnings(doc.warnings_json),
        is_custom_upload=bool(doc.is_custom_upload),
        visibility=doc.visibility,
        uploaded_by_user_id=doc.uploaded_by_user_id,
        source_format=doc.source_format,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.post("/documents/upload", response_model=DocumentResponse, status_code=201)
async def upload_custom_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    document_type: str = Form("act"),
    year: int = Form(2025),
    jurisdiction: str = Form("India"),
    issuing_authority: str = Form("User Uploaded Legal Source"),
    official_url: str = Form(""),
    visibility: str = Form("private"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    raw_bytes = await file.read()
    try:
        doc = ingest_uploaded_file(
            session=db,
            owner_user=current_user,
            filename=file.filename or "",
            content_type=file.content_type,
            raw_bytes=raw_bytes,
            title=title,
            document_type=document_type,
            year=year,
            jurisdiction=jurisdiction,
            issuing_authority=issuing_authority,
            official_url=official_url or None,
            visibility=visibility,
        )
    except CustomIngestionError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return _doc_to_response(db, doc)


@router.post("/documents/import-url", response_model=DocumentResponse, status_code=201)
def import_document_from_url(
    payload: DocumentUrlImportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    try:
        doc = import_official_url_document(
            session=db,
            owner_user=current_user,
            url=payload.url,
            title=payload.title,
            document_type=payload.document_type,
            year=payload.year,
            jurisdiction=payload.jurisdiction,
            issuing_authority=payload.issuing_authority,
            visibility=payload.visibility,
        )
    except CustomIngestionError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return _doc_to_response(db, doc)


@router.get("/documents/{document_id}/status", response_model=DocumentResponse)
def get_document_processing_status(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail={"code": "document_not_found", "message": f"Unknown document '{document_id}'"})
    if not _can_access_doc(doc, current_user):
        raise HTTPException(status_code=403, detail={"code": "document_access_denied", "message": "Access denied."})
    return _doc_to_response(db, doc)


@router.post("/documents/{document_id}/retry", response_model=DocumentResponse)
def retry_document_ingestion(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    try:
        doc = retry_custom_document(session=db, document_id=document_id, acting_user=current_user)
    except CustomIngestionError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return _doc_to_response(db, doc)
