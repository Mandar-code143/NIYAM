from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.database.database import get_db
from app.database.models import Document, PageExtraction, Section
from app.database.schemas import DocumentResponse, SectionDetail, SectionListResponse, SectionSummary
from app.services.citation_formatter import format_verified_citation
from app.services.ingestion.download_service import read_manifest
from app.services.ingestion.source_registry import SOURCE_BY_ID, SOURCES

router = APIRouter(tags=["documents"])


def _parse_warnings(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return [str(item) for item in val] if isinstance(val, list) else []
    except json.JSONDecodeError:
        return []


@router.get("/documents", response_model=list[DocumentResponse])
def list_documents(db: Session = Depends(get_db)) -> list[DocumentResponse]:
    db_docs = {doc.id: doc for doc in db.scalars(select(Document)).all()}
    manifest = read_manifest()
    now = datetime.now(timezone.utc)
    results: list[DocumentResponse] = []

    for source in SOURCES:
        db_doc = db_docs.get(source.document_id)
        m_entry = manifest.get(source.document_id, {})
        if db_doc is not None:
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
            total_pages = db_doc.page_count or (
                int(m_entry["page_count"]) if isinstance(m_entry.get("page_count"), int) else None
            )
            results.append(
                DocumentResponse(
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
                    created_at=db_doc.created_at,
                    updated_at=db_doc.updated_at,
                )
            )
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
                    created_at=now,
                    updated_at=now,
                )
            )
    return results


@router.get("/documents/{document_id}/sections", response_model=SectionListResponse)
def list_document_sections(
    document_id: str,
    search: str | None = Query(default=None, max_length=200),
    provision_type: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> SectionListResponse:
    if document_id not in SOURCE_BY_ID and db.get(Document, document_id) is None:
        raise HTTPException(status_code=404, detail={"code": "document_not_found", "message": f"Unknown document '{document_id}'"})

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
def get_section_detail(section_id: str, db: Session = Depends(get_db)) -> SectionDetail:
    section = db.scalar(
        select(Section).options(joinedload(Section.document)).where(Section.id == section_id)
    )
    if section is None or section.document is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "section_not_found", "message": f"Provision '{section_id}' not found"},
        )

    doc = section.document
    canonical = None
    try:
        canonical = format_verified_citation(section)
    except ValueError:
        canonical = None

    return SectionDetail(
        id=section.id,
        document_id=section.document_id,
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
    )
