from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.database.database import create_database_engine, get_db, init_database
from app.database.models import Answer, Document, Section, Thread
from app.main import create_app
from tests.auth_helpers import authenticate_test_client


def _setup_pins(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "pins_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with sf() as s:
        doc = Document(
            id="DPDP_ACT_2023",
            title="Digital Personal Data Protection Act, 2023",
            short_title="DPDP Act, 2023",
            document_type="act",
            jurisdiction="India",
            year=2023,
            issuing_authority="MeitY",
            official_url="https://www.meity.gov.in/static/uploads/2024/02/Digital-Personal-Data-Protection-Act-2023.pdf",
            ingestion_status="completed",
            extraction_status="completed",
            page_count=21,
        )
        sec = Section(
            id="DPDP_ACT_2023_S8",
            document_id="DPDP_ACT_2023",
            provision_type="section",
            provision_number="8",
            heading="General obligations of Data Fiduciary",
            full_text="A Data Fiduciary shall protect personal data...",
            hierarchy_path="CHAPTER II / SECTION 8",
            page_start=7,
            page_end=8,
            parse_status="parsed",
            parse_confidence=0.96,
            text_hash="s8" * 32,
        )
        t1 = Thread(id="thread-1", title="Thread One")
        t2 = Thread(id="thread-2", title="Thread Two")
        ans1 = Answer(
            id="ans-1",
            thread_id="thread-1",
            question="Explain Section 8",
            answer_text="Section 8 specifies Data Fiduciary duties.",
            answerable=True,
            status="completed",
        )
        ans2 = Answer(
            id="ans-2",
            thread_id="thread-2",
            question="Other question",
            answer_text="Other answer.",
            answerable=True,
            status="completed",
        )
        s.add_all([doc, sec, t1, t2, ans1, ans2])
        s.commit()

    app = create_app()

    def override_db():
        with sf() as s:
            yield s

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    authenticate_test_client(client)
    return client


def test_thread_pin_validation_idempotency_and_unpin(tmp_path: Path) -> None:
    client = _setup_pins(tmp_path)

    # Pin valid section (with optional note & suggestion_only flag)
    r_sec = client.post(
        "/api/threads/thread-1/pins",
        json={
            "target_type": "section",
            "section_id": "DPDP_ACT_2023_S8",
            "note": "Check breach rule cross-reference",
            "suggestion_only": False,
        },
    )
    assert r_sec.status_code == 201
    pin_sec = r_sec.json()
    assert pin_sec["target_type"] == "section"
    assert pin_sec["section_id"] == "DPDP_ACT_2023_S8"
    assert pin_sec["canonical_citation"] == "[DPDP Act, 2023, Section 8, PDF pp. 7–8]"
    assert pin_sec["note"] == "Check breach rule cross-reference"

    # Duplicate section pin returns idempotently without creating second row
    r_dup_sec = client.post(
        "/api/threads/thread-1/pins",
        json={"target_type": "section", "section_id": "DPDP_ACT_2023_S8"},
    )
    assert r_dup_sec.status_code == 201
    assert r_dup_sec.json()["id"] == pin_sec["id"]

    # Pin valid answer from thread-1
    r_ans = client.post(
        "/api/threads/thread-1/pins",
        json={"target_type": "answer", "answer_id": "ans-1"},
    )
    assert r_ans.status_code == 201
    pin_ans = r_ans.json()
    assert pin_ans["target_type"] == "answer"
    assert pin_ans["answer_id"] == "ans-1"

    # Reject cross-thread answer pinning
    r_cross = client.post(
        "/api/threads/thread-1/pins",
        json={"target_type": "answer", "answer_id": "ans-2"},
    )
    assert r_cross.status_code == 400

    # Reject missing section, missing thread, and ambiguous mixed targets
    assert (
        client.post(
            "/api/threads/thread-1/pins",
            json={"target_type": "section", "section_id": "MISSING_S999"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/threads/unknown-thread/pins",
            json={"target_type": "section", "section_id": "DPDP_ACT_2023_S8"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/threads/thread-1/pins",
            json={"target_type": "section", "answer_id": "ans-1", "section_id": "DPDP_ACT_2023_S8"},
        ).status_code
        == 400
    )

    # Confirm GET lists both pins
    r_list = client.get("/api/threads/thread-1/pins")
    assert r_list.status_code == 200
    assert len(r_list.json()) == 2

    # Unpin section and verify persistence
    r_del = client.delete(f"/api/threads/thread-1/pins/{pin_sec['id']}")
    assert r_del.status_code == 204
    r_list_after = client.get("/api/threads/thread-1/pins")
    assert [p["id"] for p in r_list_after.json()] == [pin_ans["id"]]

    # Deleting unknown pin returns 404
    assert client.delete(f"/api/threads/thread-1/pins/{pin_sec['id']}").status_code == 404
