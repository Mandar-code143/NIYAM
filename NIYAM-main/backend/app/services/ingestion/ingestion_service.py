from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Citation, Document, PageExtraction, Section
from app.services.ingestion.chunker import LegalChunk, chunk_provisions
from app.services.ingestion.download_service import (
    read_manifest,
    update_manifest_stages,
    validate_pdf,
)
from app.services.ingestion.pdf_extractor import PdfExtractionResult, extract_pdf_pages
from app.services.ingestion.section_parser import ParseResult, parse_document_provisions
from app.services.ingestion.source_registry import SOURCE_BY_ID, SOURCES, SourceSpec
from app.services.retrieval.fts_index_manager import sync_fts_in_transaction


@dataclass
class DocumentIngestionSummary:
    document_id: str
    source_status: str
    extraction_status: str
    parsing_status: str
    chunking_status: str
    persistence_status: str
    source_sha256: str | None = None
    pages_processed: int = 0
    provisions_parsed: int = 0
    chunks_created: int = 0
    reused_existing: bool = False
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


class IngestionCoordinator:
    """Thread-safe coordinator tracking live ingestion state and preventing concurrent runs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running = False
        self._updated_at: datetime | None = None
        self._statuses: dict[str, DocumentIngestionSummary] = {}

    @property
    def is_running(self) -> bool:
        return self._running

    def acquire_run(self) -> bool:
        with self._lock:
            if self._running:
                return False
            self._running = True
            self._updated_at = datetime.now(timezone.utc)
            return True

    def release_run(self) -> None:
        with self._lock:
            self._running = False
            self._updated_at = datetime.now(timezone.utc)

    def set_status(self, summary: DocumentIngestionSummary) -> None:
        with self._lock:
            self._statuses[summary.document_id] = summary
            self._updated_at = datetime.now(timezone.utc)

    def get_snapshot(self, session: Session) -> dict[str, object]:
        manifest = read_manifest()
        docs_by_id = {
            doc.id: doc for doc in session.scalars(select(Document)).all()
        }
        items: list[dict[str, object]] = []
        for source in SOURCES:
            live = self._statuses.get(source.document_id)
            if live is not None:
                items.append(asdict(live))
                continue

            db_doc = docs_by_id.get(source.document_id)
            m_entry = manifest.get(source.document_id, {})
            if db_doc is not None:
                pages_count = session.scalar(
                    select(func.count(PageExtraction.id)).where(PageExtraction.document_id == db_doc.id)
                ) or 0
                sections_count = session.scalar(
                    select(func.count(Section.id)).where(Section.document_id == db_doc.id)
                ) or 0
                chunks_count = session.scalar(
                    select(func.count(Chunk.id)).where(Chunk.document_id == db_doc.id)
                ) or 0
                warnings = _safe_json_list(db_doc.warnings_json)
                items.append(
                    {
                        "document_id": source.document_id,
                        "source_status": str(m_entry.get("validation_status", "valid_pdf" if db_doc.source_sha256 else "pending")),
                        "extraction_status": db_doc.extraction_status,
                        "parsing_status": db_doc.ingestion_status,
                        "chunking_status": "completed" if chunks_count > 0 else db_doc.ingestion_status,
                        "persistence_status": db_doc.ingestion_status,
                        "source_sha256": db_doc.source_sha256,
                        "pages_processed": int(pages_count),
                        "provisions_parsed": int(sections_count),
                        "chunks_created": int(chunks_count),
                        "warnings": warnings,
                    }
                )
            else:
                items.append(
                    {
                        "document_id": source.document_id,
                        "source_status": str(m_entry.get("validation_status", "pending")),
                        "extraction_status": str(m_entry.get("extraction_status", "pending")),
                        "parsing_status": str(m_entry.get("parsing_status", "pending")),
                        "chunking_status": str(m_entry.get("chunking_status", "pending")),
                        "persistence_status": str(m_entry.get("persistence_status", "pending")),
                        "source_sha256": m_entry.get("sha256"),
                        "pages_processed": m_entry.get("page_count"),
                        "provisions_parsed": m_entry.get("provisions_parsed"),
                        "chunks_created": m_entry.get("chunks_created"),
                        "warnings": list(m_entry.get("warnings", [])) if isinstance(m_entry.get("warnings"), list) else [],
                    }
                )

        return {
            "running": self._running,
            "documents": items,
            "updated_at": self._updated_at or datetime.now(timezone.utc),
        }


coordinator = IngestionCoordinator()


def _safe_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def _persist_document_payload(
    session: Session,
    source: SourceSpec,
    checksum: str,
    extraction: PdfExtractionResult,
    parsed: ParseResult,
    chunks: list[LegalChunk],
    doc_warnings: list[str],
    final_status: str,
) -> None:
    """Persist Document, PageExtractions, Sections, and Chunks inside a single atomic transaction."""
    doc = session.get(Document, source.document_id)
    ext_status = "needs_review" if extraction.review_pages > 0 or extraction.failed_pages > 0 else "completed"

    if doc is None:
        doc = Document(
            id=source.document_id,
            title=source.title,
            short_title=source.short_title,
            document_type=source.document_type,
            jurisdiction=source.jurisdiction,
            year=source.year,
            issuing_authority=source.issuing_authority,
            official_url=source.landing_page_url,
            source_file_path=f"data/raw/{source.expected_filename}",
            source_sha256=checksum,
            publication_date=source.publication_date,
            source_version=source.source_version,
            page_count=extraction.total_pages,
            ingestion_status=final_status,
            extraction_status=ext_status,
            warnings_json=json.dumps(doc_warnings),
        )
        session.add(doc)
    else:
        doc.title = source.title
        doc.short_title = source.short_title
        doc.document_type = source.document_type
        doc.jurisdiction = source.jurisdiction
        doc.year = source.year
        doc.issuing_authority = source.issuing_authority
        doc.official_url = source.landing_page_url
        doc.source_file_path = f"data/raw/{source.expected_filename}"
        doc.source_sha256 = checksum
        doc.publication_date = source.publication_date
        doc.source_version = source.source_version
        doc.page_count = extraction.total_pages
        doc.ingestion_status = final_status
        doc.extraction_status = ext_status
        doc.warnings_json = json.dumps(doc_warnings)

    session.flush()

    # Replace PageExtraction rows cleanly
    session.execute(delete(PageExtraction).where(PageExtraction.document_id == source.document_id))
    for page in extraction.pages:
        session.add(
            PageExtraction(
                id=f"{source.document_id}_P{page.page_number:04d}",
                document_id=source.document_id,
                page_number=page.page_number,
                text=page.original_text,
                normalized_text=page.normalized_text,
                character_count=page.character_count,
                extraction_status=page.extraction_status,
                warnings_json=json.dumps(page.warnings),
                content_hash=page.content_hash,
            )
        )

    # Delete chunks before updating/cleaning sections
    session.execute(delete(Chunk).where(Chunk.document_id == source.document_id))

    existing_sections = {
        sec.id: sec
        for sec in session.scalars(select(Section).where(Section.document_id == source.document_id)).all()
    }
    incoming_ids = {prov.id for prov in parsed.provisions}

    # Remove stale sections only if they are not referenced by persisted citations
    for old_id, old_sec in existing_sections.items():
        if old_id not in incoming_ids:
            has_citations = session.scalar(
                select(func.count(Citation.id)).where(Citation.section_id == old_id)
            )
            if not has_citations:
                session.delete(old_sec)

    session.flush()

    for prov in parsed.provisions:
        sec = existing_sections.get(prov.id)
        if sec is None:
            sec = Section(
                id=prov.id,
                document_id=prov.document_id,
                parent_section_id=None,
                provision_type=prov.provision_type,
                provision_number=prov.provision_number,
                heading=prov.heading,
                full_text=prov.full_text,
                part_name=prov.part_name,
                chapter_name=prov.chapter_name,
                hierarchy_path=prov.hierarchy_path,
                page_start=prov.page_start,
                page_end=prov.page_end,
                parse_status=prov.parse_status,
                parse_confidence=prov.parse_confidence,
                warnings_json=json.dumps(prov.warnings),
                text_hash=prov.text_hash,
            )
            session.add(sec)
        else:
            sec.provision_type = prov.provision_type
            sec.provision_number = prov.provision_number
            sec.heading = prov.heading
            sec.full_text = prov.full_text
            sec.part_name = prov.part_name
            sec.chapter_name = prov.chapter_name
            sec.hierarchy_path = prov.hierarchy_path
            sec.page_start = prov.page_start
            sec.page_end = prov.page_end
            sec.parse_status = prov.parse_status
            sec.parse_confidence = prov.parse_confidence
            sec.warnings_json = json.dumps(prov.warnings)
            sec.text_hash = prov.text_hash

    session.flush()

    for ch in chunks:
        session.add(
            Chunk(
                id=ch.id,
                document_id=ch.document_id,
                section_id=ch.section_id,
                chunk_index=ch.chunk_index,
                text=ch.text,
                page_start=ch.page_start,
                page_end=ch.page_end,
                token_count=ch.token_count,
                metadata_json=json.dumps(ch.metadata),
                text_hash=ch.text_hash,
            )
        )

    session.flush()
    sync_fts_in_transaction(session)
    session.commit()


def ingest_document(
    session: Session,
    source: SourceSpec,
    force: bool = False,
    track_live: bool = True,
) -> DocumentIngestionSummary:
    """Run the full ingestion pipeline for a single statutory PDF with SHA-256 idempotency."""
    summary = DocumentIngestionSummary(
        document_id=source.document_id,
        source_status="validating",
        extraction_status="pending",
        parsing_status="pending",
        chunking_status="pending",
        persistence_status="pending",
    )
    if track_live:
        coordinator.set_status(summary)

    # Stage 1: Validate PDF on disk (outside DB transaction)
    if not source.file_path.exists():
        msg = f"Source PDF not found at data/raw/{source.expected_filename}"
        summary.source_status = "missing"
        summary.extraction_status = "failed"
        summary.parsing_status = "failed"
        summary.chunking_status = "failed"
        summary.persistence_status = "failed"
        summary.warnings = [msg]
        summary.error = msg
        if track_live:
            coordinator.set_status(summary)
        update_manifest_stages(
            source.document_id,
            validation_status="not_validated",
            download_status="missing",
            extraction_status="failed",
            parsing_status="failed",
            chunking_status="failed",
            persistence_status="failed",
            warnings=[msg],
        )
        return summary

    try:
        page_count, checksum = validate_pdf(source.file_path)
    except (OSError, ValueError, RuntimeError) as exc:
        msg = f"PDF validation failed: {exc}"
        summary.source_status = "invalid_pdf"
        summary.extraction_status = "failed"
        summary.parsing_status = "failed"
        summary.chunking_status = "failed"
        summary.persistence_status = "failed"
        summary.warnings = [msg]
        summary.error = msg
        if track_live:
            coordinator.set_status(summary)
        return summary

    summary.source_status = "valid_pdf"
    summary.source_sha256 = checksum

    # Idempotency check
    existing_doc = session.get(Document, source.document_id)
    if (
        not force
        and existing_doc is not None
        and existing_doc.source_sha256 == checksum
        and existing_doc.ingestion_status in {"completed", "needs_review"}
    ):
        pages_count = session.scalar(
            select(func.count(PageExtraction.id)).where(PageExtraction.document_id == source.document_id)
        ) or 0
        sections_count = session.scalar(
            select(func.count(Section.id)).where(Section.document_id == source.document_id)
        ) or 0
        chunks_count = session.scalar(
            select(func.count(Chunk.id)).where(Chunk.document_id == source.document_id)
        ) or 0
        if pages_count == page_count and sections_count > 0 and chunks_count > 0:
            summary.extraction_status = existing_doc.extraction_status
            summary.parsing_status = existing_doc.ingestion_status
            summary.chunking_status = "completed"
            summary.persistence_status = existing_doc.ingestion_status
            summary.pages_processed = int(pages_count)
            summary.provisions_parsed = int(sections_count)
            summary.chunks_created = int(chunks_count)
            summary.reused_existing = True
            summary.warnings = _safe_json_list(existing_doc.warnings_json)
            if track_live:
                coordinator.set_status(summary)
            return summary

    # Stage 2: Extract pages
    summary.extraction_status = "extracting"
    if track_live:
        coordinator.set_status(summary)
    try:
        extraction = extract_pdf_pages(source.document_id, source.file_path)
    except Exception as exc:
        summary.extraction_status = "failed"
        summary.parsing_status = "failed"
        summary.chunking_status = "failed"
        summary.persistence_status = "failed"
        summary.error = str(exc)
        summary.warnings = [str(exc)]
        if track_live:
            coordinator.set_status(summary)
        return summary

    summary.pages_processed = extraction.total_pages
    summary.extraction_status = (
        "needs_review" if extraction.review_pages > 0 or extraction.failed_pages > 0 else "completed"
    )

    # Stage 3: Parse legal structure
    summary.parsing_status = "parsing"
    if track_live:
        coordinator.set_status(summary)
    parsed = parse_document_provisions(
        document_id=source.document_id,
        extraction=extraction,
        document_type=source.document_type,
    )
    summary.provisions_parsed = len(parsed.provisions)
    if len(parsed.provisions) == 0:
        summary.parsing_status = "needs_review"
    elif parsed.diagnostics.low_confidence or parsed.diagnostics.duplicate_ids:
        summary.parsing_status = "needs_review"
    else:
        summary.parsing_status = "completed"

    # Stage 4: Chunk provisions with page-level text map for exact chunk page provenance
    summary.chunking_status = "chunking"
    if track_live:
        coordinator.set_status(summary)
    page_texts = {page.page_number: page.normalized_text for page in extraction.pages}
    chunks = chunk_provisions(parsed.provisions, page_texts=page_texts)
    summary.chunks_created = len(chunks)
    summary.chunking_status = "completed" if chunks else "needs_review"

    doc_warnings = list(dict.fromkeys([*extraction.warnings, *parsed.diagnostics.warnings]))
    final_status = (
        "needs_review"
        if (
            summary.extraction_status == "needs_review"
            or summary.parsing_status == "needs_review"
            or len(parsed.provisions) == 0
        )
        else "completed"
    )

    # Stage 5: Persist atomically
    summary.persistence_status = "persisting"
    if track_live:
        coordinator.set_status(summary)
    try:
        _persist_document_payload(
            session=session,
            source=source,
            checksum=checksum,
            extraction=extraction,
            parsed=parsed,
            chunks=chunks,
            doc_warnings=doc_warnings,
            final_status=final_status,
        )
        summary.persistence_status = final_status
        summary.warnings = doc_warnings
    except Exception as exc:
        session.rollback()
        summary.persistence_status = "failed"
        summary.error = f"Database persistence failed: {exc}"
        summary.warnings = [*doc_warnings, summary.error]
        if track_live:
            coordinator.set_status(summary)
        return summary

    if track_live:
        coordinator.set_status(summary)

    update_manifest_stages(
        source.document_id,
        sha256=checksum,
        page_count=extraction.total_pages,
        download_status="downloaded",
        validation_status="valid_pdf",
        extraction_status=summary.extraction_status,
        parsing_status=summary.parsing_status,
        chunking_status=summary.chunking_status,
        persistence_status=summary.persistence_status,
        provisions_parsed=summary.provisions_parsed,
        chunks_created=summary.chunks_created,
        warnings=doc_warnings,
    )
    return summary


def ingest_all(
    session: Session,
    document_ids: list[str] | None = None,
    force: bool = False,
) -> list[DocumentIngestionSummary]:
    """Ingest selected (or all) registered sources sequentially, isolating failures per document."""
    if not coordinator.acquire_run():
        raise RuntimeError("An ingestion run is already in progress")

    try:
        targets = (
            [SOURCE_BY_ID[doc_id] for doc_id in document_ids if doc_id in SOURCE_BY_ID]
            if document_ids
            else list(SOURCES)
        )
        results: list[DocumentIngestionSummary] = []
        for source in targets:
            results.append(ingest_document(session, source, force=force, track_live=True))
        return results
    finally:
        coordinator.release_run()
