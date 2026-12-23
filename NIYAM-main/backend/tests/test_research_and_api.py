from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database.database import create_database_engine, get_db, init_database
from app.database.models import Answer, Citation, Document, Section
from app.main import create_app
from tests.auth_helpers import authenticate_test_client
from app.services.generation.gemini_service import (
    GeminiAnswerPayload,
    GeminiCitationRef,
    GeminiClaimPayload,
)
from app.services.research_pipeline import run_research_query


class _MockGeminiService:
    def __init__(self, payload: GeminiAnswerPayload) -> None:
        self.payload = payload
        self.calls: list[tuple[str, list[str]]] = []

    def generate_answer(self, question: str, passages):
        self.calls.append((question, [p.section_id for p in passages]))
        return self.payload, "gemini-2.5-flash"


def _seed_43a(session: Session) -> None:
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
    sec = Section(
        id="IT_ACT_2000_S43A",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="43A",
        heading="Compensation for failure to protect data",
        full_text=(
            "43A. Compensation for failure to protect data.\u2014Where a body corporate, possessing, "
            "dealing or handling any sensitive personal data or information in a computer resource "
            "is negligent in implementing reasonable security practices and procedures and causes "
            "wrongful loss or wrongful gain, it shall be liable to pay damages by way of compensation."
        ),
        hierarchy_path="CHAPTER IX / SECTION 43A",
        page_start=21,
        page_end=22,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="s43a" * 16,
    )
    session.add_all([doc, sec])
    session.commit()


def test_research_pipeline_with_mock_gemini_and_citation_filtering(db_session: Session) -> None:
    _seed_43a(db_session)
    mock_llm = _MockGeminiService(
        GeminiAnswerPayload(
            answerable=True,
            answer="Section 43A provides compensation when a body corporate negligently fails to protect sensitive personal data.",
            claims=[
                GeminiClaimPayload(
                    text="Body corporate liability arises for negligence in reasonable security practices.",
                    citation_ids=["IT_ACT_2000_S43A", "FABRICATED_S999"],
                )
            ],
            citations=[
                GeminiCitationRef(section_id="IT_ACT_2000_S43A"),
                GeminiCitationRef(section_id="FABRICATED_S999"),
            ],
            refusal_reason=None,
        )
    )
    cfg = Settings(
        database_url="sqlite:///:memory:",
        gemini_api_key="dummy-test-key",
        gemini_model="gemini-2.5-flash",
        cors_origins=("http://localhost:3000",),
    )

    resp = run_research_query(
        session=db_session,
        question="What does Section 43A of the Information Technology Act deal with?",
        llm_service=mock_llm,
        settings=cfg,
    )
    assert resp.answerable is True
    assert len(mock_llm.calls) == 1
    assert "IT_ACT_2000_S43A" in mock_llm.calls[0][1]
    assert len(resp.citations) == 1
    assert resp.citations[0].section_id == "IT_ACT_2000_S43A"
    assert resp.citations[0].verification_status == "verified_source_reference"
    assert resp.claims[0].citation_ids == ["IT_ACT_2000_S43A"]
    assert db_session.scalar(select(func.count(Answer.id))) == 1
    assert db_session.scalar(select(func.count(Citation.id))) == 1


def test_research_pipeline_without_api_key_returns_honest_status(db_session: Session) -> None:
    _seed_43a(db_session)
    cfg = Settings(
        database_url="sqlite:///:memory:",
        gemini_api_key=None,
        gemini_model="gemini-2.5-flash",
        cors_origins=("http://localhost:3000",),
    )
    resp = run_research_query(
        session=db_session,
        question="What does Section 43A of the IT Act cover?",
        settings=cfg,
    )
    assert resp.answerable is False
    assert resp.processing["status"] == "llm_not_configured"
    assert len(resp.evidence) == 1
    assert resp.citations == []


def test_fastapi_routes_end_to_end(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "api_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)

    with SessionFactory() as seed_session:
        _seed_43a(seed_session)

    def override_get_db():
        with SessionFactory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        authenticate_test_client(client)
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["database_connected"] is True
        assert health.json()["section_count"] == 1

        docs = client.get("/api/documents")
        assert docs.status_code == 200
        assert len(docs.json()) == 4

        secs = client.get("/api/documents/IT_ACT_2000/sections?search=43A")
        assert secs.status_code == 200
        assert secs.json()["total"] == 1

        sec_detail = client.get("/api/sections/IT_ACT_2000_S43A")
        assert sec_detail.status_code == 200
        assert "Compensation for failure to protect data" in sec_detail.json()["heading"]

        missing = client.get("/api/sections/DOES_NOT_EXIST")
        assert missing.status_code == 404

        ing_status = client.get("/api/ingestion/status")
        assert ing_status.status_code == 200
        assert ing_status.json()["running"] is False

    engine.dispose()
