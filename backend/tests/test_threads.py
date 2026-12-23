from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database.database import create_database_engine, get_db, init_database
from app.database.models import AnswerClaim, Document, Section
from app.main import create_app
from tests.auth_helpers import authenticate_test_client
from app.services.generation.gemini_service import (
    GeminiAnswerPayload,
    GeminiCitationRef,
    GeminiClaimPayload,
)
from app.services.research_pipeline import run_research_query


class _MockGeminiSeq:
    def __init__(self, payloads: list[GeminiAnswerPayload]) -> None:
        self.payloads = list(payloads)
        self.calls = 0

    def generate_answer(self, question: str, passages):
        idx = min(self.calls, len(self.payloads) - 1)
        self.calls += 1
        return self.payloads[idx], "gemini-2.5-flash"


def _seed_docs(session: Session) -> None:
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
    s43a = Section(
        id="IT_ACT_2000_S43A",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="43A",
        heading="Compensation for failure to protect data",
        full_text=(
            "Where a body corporate possessing or handling sensitive personal data is negligent "
            "in implementing reasonable security practices and procedures, it shall be liable to pay damages."
        ),
        hierarchy_path="CHAPTER IX / SECTION 43A",
        page_start=21,
        page_end=22,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="s43a" * 16,
    )
    s79 = Section(
        id="IT_ACT_2000_S79",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="79",
        heading="Exemption from liability of intermediary in certain cases",
        full_text=(
            "An intermediary shall not be liable for any third party information, data, or "
            "communication link made available or hosted by him if due diligence is observed."
        ),
        hierarchy_path="CHAPTER XII / SECTION 79",
        page_start=31,
        page_end=32,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="s79" * 20 + "abcd",
    )
    session.add_all([doc, s43a, s79])
    session.commit()


def _setup(tmp_path: Path) -> tuple[sessionmaker, TestClient]:
    db_file = tmp_path / "threads_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with sf() as s:
        _seed_docs(s)

    app = create_app()

    def override_db():
        with sf() as s:
            yield s

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    authenticate_test_client(client)
    return sf, client


def test_threads_lifecycle_claims_chronology_and_reload(tmp_path: Path) -> None:
    sf, client = _setup(tmp_path)

    # Create two threads via API
    r_create1 = client.post("/api/threads", json={"title": "  Section 43A & Intermediary Research  "})
    assert r_create1.status_code == 201
    t1 = r_create1.json()
    assert t1["title"] == "Section 43A & Intermediary Research"
    assert t1["answer_count"] == 0

    r_create2 = client.post("/api/threads", json={"title": "Secondary Research Thread"})
    assert r_create2.status_code == 201
    t2 = r_create2.json()

    # Blank title rejected
    assert client.post("/api/threads", json={"title": "   "}).status_code == 422

    # Rename thread 1
    r_rename = client.patch(f"/api/threads/{t1['id']}", json={"title": "IT Act Compliance Notes"})
    assert r_rename.status_code == 200
    assert r_rename.json()["title"] == "IT Act Compliance Notes"

    # Unknown thread returns 404
    assert client.get("/api/threads/missing-thread-id").status_code == 404
    assert client.patch("/api/threads/missing-thread-id", json={"title": "X"}).status_code == 404

    # Run two research queries inside t1 (1 answerable, 1 out_of_scope refusal)
    mock_llm = _MockGeminiSeq(
        [
            GeminiAnswerPayload(
                answerable=True,
                answer="Section 43A imposes liability for negligent protection of sensitive personal data.",
                claims=[
                    GeminiClaimPayload(
                        text="Body corporate must pay compensation for negligent security practices.",
                        citation_ids=["IT_ACT_2000_S43A", "FAKE_SEC"],
                    )
                ],
                citations=[GeminiCitationRef(section_id="IT_ACT_2000_S43A")],
            ),
            GeminiAnswerPayload(
                answerable=True,
                answer="Section 79 provides conditional safe harbour to intermediaries.",
                claims=[
                    GeminiClaimPayload(
                        text="Intermediary liability exemption requires due diligence.",
                        citation_ids=["IT_ACT_2000_S79"],
                    )
                ],
                citations=[GeminiCitationRef(section_id="IT_ACT_2000_S79")],
            ),
        ]
    )
    cfg = Settings(
        database_url=f"sqlite:///{(tmp_path / 'threads_test.db').as_posix()}",
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        cors_origins=("http://localhost:3000",),
    )
    with sf() as s:
        res1 = run_research_query(
            session=s,
            question="What does Section 43A cover?",
            thread_id=t1["id"],
            enable_semantic=False,
            llm_service=mock_llm,
            settings=cfg,
        )
        res2 = run_research_query(
            session=s,
            question="What are grounds for divorce under Hindu Marriage Act?",
            thread_id=t1["id"],
            enable_semantic=False,
            llm_service=mock_llm,
            settings=cfg,
        )
        res3 = run_research_query(
            session=s,
            question="What does Section 79 say about intermediary liability?",
            thread_id=t2["id"],
            enable_semantic=False,
            llm_service=mock_llm,
            settings=cfg,
        )
        # Refused answer should persist zero claims
        refused_claims = s.scalars(select(AnswerClaim).where(AnswerClaim.answer_id == res2.answer_id)).all()
        assert refused_claims == []

    assert res1.thread_id == t1["id"]
    assert res3.thread_id == t2["id"]
    # Refused answer never invoked LLM extra time (calls == 2 total)
    assert mock_llm.calls == 2

    # List threads ordered by recent activity (t2 was updated last)
    r_list = client.get("/api/threads?limit=10&offset=0")
    assert r_list.status_code == 200
    list_data = r_list.json()
    assert list_data["total"] == 2
    assert list_data["items"][0]["id"] == t2["id"]
    assert list_data["items"][1]["id"] == t1["id"]
    assert list_data["items"][1]["answer_count"] == 2
    assert "Hindu Marriage Act" in (list_data["items"][1]["latest_question"] or "")

    # Reopen t1 without calling Gemini: verify chronology, citations, and persisted claim-links
    r_detail = client.get(f"/api/threads/{t1['id']}")
    assert r_detail.status_code == 200
    detail = r_detail.json()
    assert detail["title"] == "IT Act Compliance Notes"
    assert detail["answer_count"] == 2
    ans_first, ans_second = detail["answers"]
    assert ans_first["question"] == "What does Section 43A cover?"
    assert ans_first["answerable"] is True
    assert ans_first["citations"][0]["canonical_citation"] == "[IT Act, 2000, Section 43A, PDF pp. 21–22]"
    assert ans_first["claims"][0]["citation_ids"] == ["IT_ACT_2000_S43A"]
    assert ans_first["claims"][0]["supported"] is True

    assert ans_second["answerable"] is False
    assert ans_second["status"] == "out_of_scope"
    assert ans_second["claims"] == []
    assert ans_second["citations"] == []

    # Verify t2 isolation (only res3)
    r_detail2 = client.get(f"/api/threads/{t2['id']}")
    assert r_detail2.status_code == 200
    assert r_detail2.json()["answer_count"] == 1
    assert r_detail2.json()["answers"][0]["id"] == res3.answer_id


def test_thread_empty_and_print_data_closest_sections_and_pins(tmp_path: Path) -> None:
    sf, client = _setup(tmp_path)
    cfg = Settings(
        database_url=f"sqlite:///{(tmp_path / 'threads_test.db').as_posix()}",
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        cors_origins=("http://localhost:3000",),
    )

    # Empty thread ready for print view
    empty_thread = client.post("/api/threads", json={"title": "Empty Printable Thread"}).json()
    empty_detail = client.get(f"/api/threads/{empty_thread['id']}").json()
    assert empty_detail["answers"] == []
    assert empty_detail["pins"] == []

    # Add a missing-identifier query that refuses with no_evidence and closest_sections + pin a section
    mock_llm = _MockGeminiSeq([])
    with sf() as s:
        res_refused = run_research_query(
            session=s,
            question="What does Section 999 of IT Act say about data?",
            thread_id=empty_thread["id"],
            enable_semantic=False,
            llm_service=mock_llm,
            settings=cfg,
        )
    assert res_refused.answerable is False
    assert res_refused.refusal_reason == "no_evidence"

    client.post(
        f"/api/threads/{empty_thread['id']}/pins",
        json={
            "target_type": "section",
            "section_id": "IT_ACT_2000_S43A",
            "note": "Check S43A compensation standard",
            "suggestion_only": True,
        },
    )

    reloaded = client.get(f"/api/threads/{empty_thread['id']}").json()
    assert len(reloaded["answers"]) == 1
    assert reloaded["answers"][0]["answerable"] is False
    assert reloaded["answers"][0]["citations"] == []
    assert reloaded["pins"][0]["suggestion_only"] is True
    assert reloaded["pins"][0]["canonical_citation"] == "[IT Act, 2000, Section 43A, PDF pp. 21–22]"

