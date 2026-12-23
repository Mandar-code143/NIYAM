from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Answer, Chunk, Citation, Document, LegalStatus, PageExtraction, Section, Thread
from app.services.ingestion.ingestion_service import ingest_document
from app.services.ingestion.source_registry import SourceSpec


def test_database_models_and_relationships(db_session: Session) -> None:
    doc = Document(
        id="IT_ACT_2000",
        title="Information Technology Act, 2000",
        short_title="IT Act, 2000",
        document_type="act",
        jurisdiction="India",
        year=2000,
        issuing_authority="MeitY",
        official_url="https://indiacode.gov.in/handle/123456789/496511",
    )
    db_session.add(doc)
    db_session.flush()

    sec = Section(
        id="IT_ACT_2000_S43A",
        document_id=doc.id,
        provision_type="section",
        provision_number="43A",
        heading="Compensation for failure to protect data",
        full_text="43A. Compensation for failure to protect data...",
        hierarchy_path="CHAPTER IX / SECTION 43A",
        page_start=21,
        page_end=22,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="a" * 64,
    )
    db_session.add(sec)
    db_session.flush()

    chunk = Chunk(
        id="IT_ACT_2000_S43A_C01",
        document_id=doc.id,
        section_id=sec.id,
        chunk_index=1,
        text=sec.full_text,
        page_start=21,
        page_end=22,
        text_hash="a" * 64,
    )
    page = PageExtraction(
        id="IT_ACT_2000_P0021",
        document_id=doc.id,
        page_number=21,
        text="raw",
        normalized_text="raw",
        character_count=3,
        extraction_status="extracted",
        content_hash="b" * 64,
    )
    status = LegalStatus(
        id="LS_43A",
        provision_id=sec.id,
        status="unverified_effective_status",
    )
    thread = Thread(id="thread-1", title="Section 43A inquiry")
    answer = Answer(
        id="ans-1",
        thread_id=thread.id,
        question="What is Section 43A?",
        answer_text="Section 43A deals with compensation.",
        answerable=True,
        status="completed",
    )
    citation = Citation(
        id="cit-1",
        answer_id=answer.id,
        section_id=sec.id,
        chunk_id=chunk.id,
        citation_order=1,
        cited_text="43A...",
        page_start=21,
        page_end=22,
        verification_status="verified_source_reference",
    )
    db_session.add_all([chunk, page, status, thread, answer, citation])
    db_session.commit()

    assert db_session.get(Answer, "ans-1").citations[0].section_id == "IT_ACT_2000_S43A"
    assert db_session.get(Thread, "thread-1").answers[0].id == "ans-1"


def test_idempotent_repeated_ingestion(db_session: Session, tmp_path: Path, monkeypatch, pdf_factory) -> None:
    import app.services.ingestion.download_service as dl_mod

    monkeypatch.setattr(dl_mod, "MANIFEST_PATH", tmp_path / "manifest.json")
    pdf_path = tmp_path / "SYNTH_DOC.pdf"
    pdf_factory(
        pdf_path,
        [
            "1. Short title.-(1) These rules apply to data and electronic records.\n"
            "2. Security.-(1) Reasonable security safeguards are required by law."
        ],
    )
    src = SourceSpec(
        document_id="SYNTH_DOC",
        title="Synthetic Rules",
        short_title="Synth Rules",
        document_type="rules",
        jurisdiction="India",
        year=2025,
        issuing_authority="MeitY",
        landing_page_url="https://www.meity.gov.in/",
        direct_file_url="https://www.meity.gov.in/test.pdf",
        expected_filename="SYNTH_DOC.pdf",
        source_version="Test v1",
    )
    monkeypatch.setattr(SourceSpec, "file_path", property(lambda _self: pdf_path))

    first = ingest_document(db_session, src, track_live=False)
    assert first.persistence_status == "completed"
    assert first.provisions_parsed == 2
    assert first.reused_existing is False

    second = ingest_document(db_session, src, track_live=False)
    assert second.reused_existing is True
    assert db_session.scalar(select(func.count(Section.id))) == 2
    assert db_session.scalar(select(func.count(Chunk.id))) == 2
