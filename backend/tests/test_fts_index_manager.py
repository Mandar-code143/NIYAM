from __future__ import annotations

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document, Section
from app.services.retrieval.basic_retriever import retrieve_provisions, search_chunks_lexical
from app.services.retrieval.fts_index_manager import (
    get_fts_status,
    rebuild_fts_indexes,
    sync_fts_indexes,
)


def _seed_doc(session: Session) -> tuple[Document, Section, Chunk]:
    doc = Document(
        id="TEST_DOC",
        title="Test Act, 2025",
        short_title="Test Act",
        document_type="act",
        jurisdiction="India",
        year=2025,
        issuing_authority="MeitY",
        official_url="https://www.meity.gov.in/",
    )
    sec = Section(
        id="TEST_DOC_S1",
        document_id="TEST_DOC",
        provision_type="section",
        provision_number="1",
        heading="Sensitive personal information",
        full_text="1. Sensitive personal information requires encryption.",
        hierarchy_path="CHAPTER I / SECTION 1",
        page_start=1,
        page_end=1,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="hash_v1",
    )
    chk = Chunk(
        id="TEST_DOC_S1_C01",
        document_id="TEST_DOC",
        section_id="TEST_DOC_S1",
        chunk_index=1,
        text=sec.full_text,
        page_start=1,
        page_end=1,
        text_hash="hash_v1",
    )
    session.add_all([doc, sec, chk])
    session.commit()
    return doc, sec, chk


def test_fts_initial_build_update_with_same_row_count_delete_and_recovery(db_session: Session) -> None:
    _doc, sec, chk = _seed_doc(db_session)

    rep1 = sync_fts_indexes(db_session)
    assert rep1.fts5_available is True
    assert rep1.sections_inserted == 1
    assert rep1.chunks_inserted == 1
    assert get_fts_status(db_session).in_sync is True

    # Update text while keeping row count = 1 (catches Day 1 count-only bug)
    sec.full_text = "1. Updated statutory wording covering biometric safeguards."
    sec.text_hash = "hash_v2"
    chk.text = sec.full_text
    chk.text_hash = "hash_v2"
    db_session.commit()

    assert get_fts_status(db_session).in_sync is False
    rep2 = sync_fts_indexes(db_session)
    assert rep2.sections_updated == 1
    assert rep2.chunks_updated == 1
    assert get_fts_status(db_session).in_sync is True

    hits, method = search_chunks_lexical(db_session, "biometric safeguards")
    assert method == "fts5"
    assert len(hits) == 1
    assert hits[0][0].id == "TEST_DOC_S1_C01"

    # Insert second section/chunk
    sec2 = Section(
        id="TEST_DOC_S2",
        document_id="TEST_DOC",
        provision_type="section",
        provision_number="2",
        heading="Consent withdrawal",
        full_text="2. Data Principal may withdraw consent at any time.",
        hierarchy_path="CHAPTER I / SECTION 2",
        page_start=2,
        page_end=2,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="hash_s2",
    )
    chk2 = Chunk(
        id="TEST_DOC_S2_C01",
        document_id="TEST_DOC",
        section_id="TEST_DOC_S2",
        chunk_index=1,
        text=sec2.full_text,
        page_start=2,
        page_end=2,
        text_hash="hash_s2",
    )
    db_session.add_all([sec2, chk2])
    db_session.commit()
    rep3 = sync_fts_indexes(db_session)
    assert rep3.sections_inserted == 1
    assert rep3.chunks_inserted == 1

    # Delete section 2
    db_session.delete(chk2)
    db_session.delete(sec2)
    db_session.commit()
    rep4 = sync_fts_indexes(db_session)
    assert rep4.sections_deleted == 1
    assert rep4.chunks_deleted == 1
    assert get_fts_status(db_session).in_sync is True

    # Interrupted sync recovery via rebuild
    rep5 = rebuild_fts_indexes(db_session)
    assert rep5.rebuilt is True
    assert get_fts_status(db_session).in_sync is True


def test_read_only_retrieval_never_commits_and_supports_lexical_fallback(db_session: Session) -> None:
    _seed_doc(db_session)

    commits = 0

    @event.listens_for(db_session, "after_commit")
    def _track_commit(_sess):
        nonlocal commits
        commits += 1

    # Before FTS5 is synced, read-only retrieval uses lexical fallback with 0 commits
    res = retrieve_provisions(db_session, "encryption sensitive personal")
    assert commits == 0
    assert res.passages[0].section_id == "TEST_DOC_S1"
    assert res.passages[0].retrieval_method == "lexical_fallback"

    # Explicit forced lexical fallback on chunk search
    hits, method = search_chunks_lexical(db_session, "encryption", force_fallback=True)
    assert commits == 0
    assert method == "lexical_fallback"
    assert len(hits) == 1
