from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database.database import create_database_engine, get_db, init_database
from app.database.models import Chunk, Document, Section
from app.main import create_app
from tests.auth_helpers import authenticate_test_client
from app.services.citation_formatter import format_verified_citation
from app.services.citation_verifier import CitationCandidate, verify_citations
from app.services.generation.gemini_service import (
    GeminiAnswerPayload,
    GeminiCitationRef,
    GeminiClaimPayload,
)
from app.services.research_pipeline import run_research_query
from app.services.retrieval.embedding_service import EmbeddingService
from app.services.retrieval.fts_index_manager import sync_fts_indexes
from app.services.retrieval.vector_index_manager import sync_vector_index
from app.services.retrieval.vector_store import VectorStore


class _TinyModel:
    def get_embedding_dimension(self) -> int:
        return 4

    def encode(self, texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False):
        out = []
        for t in texts:
            tl = t.lower()
            v = np.array(
                [
                    1.0 if ("43a" in tl or "sensitive" in tl or "security" in tl) else 0.05,
                    1.0 if ("consent" in tl or "dpdp" in tl) else 0.05,
                    0.2,
                    0.1,
                ],
                dtype=np.float32,
            )
            if normalize_embeddings:
                v = v / np.linalg.norm(v)
            out.append(v)
        return np.vstack(out)


class _MockGemini:
    def __init__(self, payload: GeminiAnswerPayload) -> None:
        self.payload = payload
        self.calls = 0

    def generate_answer(self, question: str, passages):
        self.calls += 1
        return self.payload, "gemini-2.5-flash"


def _seed_day2_corpus(session: Session) -> tuple[Section, Chunk]:
    doc = Document(
        id="IT_ACT_2000",
        title="Information Technology Act, 2000",
        short_title="IT Act, 2000",
        document_type="act",
        jurisdiction="India",
        year=2000,
        issuing_authority="MeitY",
        official_url="https://indiacode.gov.in/handle/123456789/496511",
        ingestion_status="completed",
        extraction_status="completed",
        page_count=44,
    )
    doc2 = Document(
        id="DPDP_ACT_2023",
        title="Digital Personal Data Protection Act, 2023",
        short_title="DPDP Act, 2023",
        document_type="act",
        jurisdiction="India",
        year=2023,
        issuing_authority="MeitY",
        official_url="https://www.meity.gov.in/",
        ingestion_status="completed",
        extraction_status="completed",
        page_count=21,
    )
    s43a = Section(
        id="IT_ACT_2000_S43A",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="43A",
        heading="Compensation for failure to protect data",
        full_text="43A. Body corporate handling sensitive personal data must maintain reasonable security practices.",
        hierarchy_path="CHAPTER IX / SECTION 43A",
        page_start=21,
        page_end=22,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="s43a_h",
    )
    s8_it = Section(
        id="IT_ACT_2000_S8",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="8",
        heading="Electronic Gazette",
        full_text="8. Publication in Electronic Gazette.",
        hierarchy_path="CHAPTER III / SECTION 8",
        page_start=12,
        page_end=12,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="s8_it_h",
    )
    s8_dp = Section(
        id="DPDP_ACT_2023_S8",
        document_id="DPDP_ACT_2023",
        provision_type="section",
        provision_number="8",
        heading="General obligations of Data Fiduciary",
        full_text="8. Data Fiduciary obligations and consent compliance.",
        hierarchy_path="CHAPTER II / SECTION 8",
        page_start=7,
        page_end=8,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="s8_dp_h",
    )
    c43a = Chunk(
        id="IT_ACT_2000_S43A_C01",
        document_id="IT_ACT_2000",
        section_id="IT_ACT_2000_S43A",
        chunk_index=1,
        text=s43a.full_text,
        page_start=21,
        page_end=22,
        text_hash="s43a_h",
    )
    c8_it = Chunk(
        id="IT_ACT_2000_S8_C01",
        document_id="IT_ACT_2000",
        section_id="IT_ACT_2000_S8",
        chunk_index=1,
        text=s8_it.full_text,
        page_start=12,
        page_end=12,
        text_hash="s8_it_h",
    )
    c8_dp = Chunk(
        id="DPDP_ACT_2023_S8_C01",
        document_id="DPDP_ACT_2023",
        section_id="DPDP_ACT_2023_S8",
        chunk_index=1,
        text=s8_dp.full_text,
        page_start=7,
        page_end=8,
        text_hash="s8_dp_h",
    )
    session.add_all([doc, doc2, s43a, s8_it, s8_dp, c43a, c8_it, c8_dp])
    session.commit()
    sync_fts_indexes(session)
    return s43a, c43a


def test_canonical_citation_formatter_and_chunk_verification(db_session: Session) -> None:
    s43a, c43a = _seed_day2_corpus(db_session)
    assert format_verified_citation(s43a) == "[IT Act, 2000, Section 43A, PDF pp. 21–22]"

    # Valid section + matching chunk
    ok = verify_citations(
        db_session,
        [CitationCandidate(section_id="IT_ACT_2000_S43A", chunk_id="IT_ACT_2000_S43A_C01")],
        retrieved_section_ids={"IT_ACT_2000_S43A"},
        retrieved_chunk_ids={"IT_ACT_2000_S43A_C01"},
    )
    assert ok[0].is_valid is True
    assert ok[0].canonical_citation == "[IT Act, 2000, Section 43A, PDF pp. 21–22]"

    # Chunk belonging to a different section must fail
    mismatch = verify_citations(
        db_session,
        [CitationCandidate(section_id="IT_ACT_2000_S43A", chunk_id="IT_ACT_2000_S8_C01")],
        retrieved_section_ids={"IT_ACT_2000_S43A"},
    )
    assert mismatch[0].is_valid is False
    assert mismatch[0].verification_status == "chunk_section_mismatch"


def test_day2_refusal_closest_sections_and_citation_downgrade(db_session: Session, tmp_path: Path) -> None:
    _seed_day2_corpus(db_session)
    emb = EmbeddingService(model_name="fake/tiny", model_loader=lambda _n, _d: _TinyModel())
    store = VectorStore(persist_dir=tmp_path / "chroma", collection_name="ref_v1", embedding_model="fake/tiny")
    sync_vector_index(db_session, embedding_service=emb, vector_store=store)

    cfg = Settings(
        database_url="sqlite:///:memory:",
        gemini_api_key="dummy-key",
        gemini_model="gemini-2.5-flash",
        cors_origins=("http://localhost:3000",),
        min_semantic_similarity_threshold=0.55,
        min_top_lexical_score=0.35,
        closest_section_min_similarity=0.30,
    )
    mock_llm = _MockGemini(
        GeminiAnswerPayload(
            answerable=True,
            answer="This should never be called on refused queries.",
            claims=[],
            citations=[],
        )
    )

    # 1. Out-of-scope query skips Gemini and returns empty closest_sections
    oos = run_research_query(
        session=db_session,
        question="What are the grounds for divorce under the Hindu Marriage Act?",
        llm_service=mock_llm,
        embedding_service=emb,
        vector_store=store,
        settings=cfg,
    )
    assert oos.answerable is False
    assert oos.refusal_reason == "out_of_scope"
    assert oos.closest_sections == []
    assert mock_llm.calls == 0

    # 2. Ambiguous bare Section 8 query refuses with closest suggestions
    amb = run_research_query(
        session=db_session,
        question="Explain Section 8",
        llm_service=mock_llm,
        embedding_service=emb,
        vector_store=store,
        settings=cfg,
    )
    assert amb.answerable is False
    assert amb.refusal_reason == "ambiguous_provision"
    assert len(amb.closest_sections) == 2
    assert all(cs.suggestion_only is True for cs in amb.closest_sections)
    assert mock_llm.calls == 0

    # 3. Missing explicit identifier refuses as no_evidence
    missing_sec = run_research_query(
        session=db_session,
        question="What does Section 999 of the IT Act say?",
        llm_service=mock_llm,
        embedding_service=emb,
        vector_store=store,
        settings=cfg,
    )
    assert missing_sec.answerable is False
    assert missing_sec.refusal_reason == "no_evidence"
    assert mock_llm.calls == 0

    # 4. If LLM returns ONLY fabricated citations, pipeline downgrades to citation_validation_failed
    bad_llm = _MockGemini(
        GeminiAnswerPayload(
            answerable=True,
            answer="Fabricated claim.",
            claims=[GeminiClaimPayload(text="Fabricated.", citation_ids=["FAKE_S999"])],
            citations=[GeminiCitationRef(section_id="FAKE_S999")],
        )
    )
    downgraded = run_research_query(
        session=db_session,
        question="What does Section 43A cover?",
        llm_service=bad_llm,
        embedding_service=emb,
        vector_store=store,
        settings=cfg,
    )
    assert downgraded.answerable is False
    assert downgraded.refusal_reason == "citation_validation_failed"
    assert downgraded.citations == []
    assert len(downgraded.closest_sections) >= 1

    # 5. Valid answer returns canonical citation and retrieval trace
    good_llm = _MockGemini(
        GeminiAnswerPayload(
            answerable=True,
            answer="Section 43A covers compensation for failure to protect sensitive personal data.",
            claims=[
                GeminiClaimPayload(
                    text="Body corporate must maintain reasonable security practices.",
                    citation_ids=["IT_ACT_2000_S43A"],
                )
            ],
            citations=[GeminiCitationRef(section_id="IT_ACT_2000_S43A")],
        )
    )
    ok = run_research_query(
        session=db_session,
        question="What does Section 43A cover?",
        llm_service=good_llm,
        embedding_service=emb,
        vector_store=store,
        settings=cfg,
    )
    assert ok.answerable is True
    assert ok.citations[0].canonical_citation == "[IT Act, 2000, Section 43A, PDF pp. 21–22]"
    assert "rrf" in ok.retrieval["methods_used"]


def test_retrieval_status_endpoint(tmp_path: Path) -> None:
    db_file = tmp_path / "status_api.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)

    def override_db():
        with SessionFactory() as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        authenticate_test_client(client)
        resp = client.get("/api/retrieval/status")
        assert resp.status_code == 200
        body = resp.json()
        assert "chroma_available" in body
        assert "fts5_available" in body
    engine.dispose()
