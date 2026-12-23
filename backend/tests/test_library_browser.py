from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.database.database import create_database_engine, get_db, init_database
from app.database.models import Document, Section
from app.main import create_app
from tests.auth_helpers import authenticate_test_client


def _seed_library_corpus(session: Session) -> None:
    doc_it = Document(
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
    doc_dpdp = Document(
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
    doc_spdi = Document(
        id="SPDI_RULES_2011",
        title="IT (Reasonable Security Practices and Procedures and SPDI) Rules, 2011",
        short_title="IT SPDI Rules, 2011",
        document_type="rules",
        jurisdiction="India",
        year=2011,
        issuing_authority="MeitY",
        official_url="https://indiacode.gov.in/handle/123456789/510187",
        ingestion_status="completed",
        extraction_status="completed",
        page_count=5,
    )

    sec_43a = Section(
        id="IT_ACT_2000_S43A",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="43A",
        heading="Compensation for failure to protect data",
        chapter_name="CHAPTER IX - PENALTIES, COMPENSATION AND ADJUDICATION",
        hierarchy_path="CHAPTER IX / SECTION 43A",
        full_text="Where a body corporate handles sensitive personal data and fails to implement reasonable security practices...",
        page_start=21,
        page_end=22,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="h1" * 32,
    )
    sec_43a_child = Section(
        id="IT_ACT_2000_S43A_EXP",
        document_id="IT_ACT_2000",
        parent_section_id="IT_ACT_2000_S43A",
        provision_type="explanation",
        provision_number="43A-Exp",
        heading="Explanation of body corporate",
        chapter_name="CHAPTER IX - PENALTIES, COMPENSATION AND ADJUDICATION",
        hierarchy_path="CHAPTER IX / SECTION 43A / EXPLANATION",
        full_text="Explanation: body corporate means any company and includes a firm...",
        page_start=22,
        page_end=22,
        parse_status="needs_review",
        parse_confidence=0.72,
        warnings_json='["Check marginal footnote marker"]',
        text_hash="h2" * 32,
    )
    sec_dpdp_8 = Section(
        id="DPDP_ACT_2023_S8",
        document_id="DPDP_ACT_2023",
        provision_type="section",
        provision_number="8",
        heading="General obligations of Data Fiduciary",
        chapter_name="CHAPTER II - OBLIGATIONS OF DATA FIDUCIARY",
        hierarchy_path="CHAPTER II / SECTION 8",
        full_text="A Data Fiduciary shall protect personal data in its possession and notify personal data breaches...",
        page_start=7,
        page_end=8,
        parse_status="parsed",
        parse_confidence=0.96,
        text_hash="h3" * 32,
    )
    rule_spdi_8 = Section(
        id="SPDI_RULES_2011_R8",
        document_id="SPDI_RULES_2011",
        provision_type="rule",
        provision_number="8",
        heading="Reasonable Security Practices and Procedures",
        hierarchy_path="RULE 8",
        full_text="A body corporate shall be considered to have complied with reasonable security practices...",
        page_start=5,
        page_end=5,
        parse_status="parsed",
        parse_confidence=0.94,
        text_hash="h4" * 32,
    )

    session.add_all([doc_it, doc_dpdp, doc_spdi, sec_43a, sec_43a_child, sec_dpdp_8, rule_spdi_8])
    session.commit()


def _make_client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "library_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with session_factory() as s:
        _seed_library_corpus(s)

    app = create_app()

    def override_get_db():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    authenticate_test_client(client)
    return client


def test_library_sections_expose_parent_and_unknown_doc_404(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    resp_404 = client.get("/api/documents/NONEXISTENT_DOC/sections")
    assert resp_404.status_code == 404

    resp = client.get("/api/documents/IT_ACT_2000/sections?limit=50&offset=0")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    by_id = {item["id"]: item for item in data["items"]}
    assert by_id["IT_ACT_2000_S43A"]["parent_section_id"] is None
    assert by_id["IT_ACT_2000_S43A_EXP"]["parent_section_id"] == "IT_ACT_2000_S43A"


def test_library_search_identifiers_headings_filters_pagination_and_validation(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    # Exact identifier match including "Section 43A" syntax
    r_ident = client.get("/api/library/search", params={"q": "Section 43A"})
    assert r_ident.status_code == 200
    ident_data = r_ident.json()
    assert ident_data["total"] >= 1
    assert ident_data["items"][0]["section_id"] == "IT_ACT_2000_S43A"
    assert ident_data["items"][0]["canonical_citation"] == "[IT Act, 2000, Section 43A, PDF pp. 21–22]"

    # Heading / full-text search across instruments
    r_text = client.get("/api/library/search", params={"q": "reasonable security"})
    assert r_text.status_code == 200
    text_ids = {item["section_id"] for item in r_text.json()["items"]}
    assert "IT_ACT_2000_S43A" in text_ids
    assert "SPDI_RULES_2011_R8" in text_ids

    # Document filter excludes other instruments
    r_doc = client.get(
        "/api/library/search",
        params={"q": "reasonable security", "document_id": "SPDI_RULES_2011"},
    )
    assert r_doc.status_code == 200
    assert r_doc.json()["total"] == 1
    assert r_doc.json()["items"][0]["section_id"] == "SPDI_RULES_2011_R8"

    # Provision type filter
    r_type = client.get(
        "/api/library/search",
        params={"q": "8", "provision_type": "rule"},
    )
    assert r_type.status_code == 200
    assert [item["section_id"] for item in r_type.json()["items"]] == ["SPDI_RULES_2011_R8"]

    # Pagination
    r_page1 = client.get("/api/library/search", params={"q": "a", "limit": 1, "offset": 0})
    r_page2 = client.get("/api/library/search", params={"q": "a", "limit": 1, "offset": 1})
    assert r_page1.status_code == 200 and r_page2.status_code == 200
    assert r_page1.json()["items"][0]["section_id"] != r_page2.json()["items"][0]["section_id"]

    # Validation rejections: blank & > 200 chars & unknown doc filter
    assert client.get("/api/library/search", params={"q": "   "}).status_code == 422
    assert client.get("/api/library/search", params={"q": "x" * 201}).status_code == 422
    assert client.get("/api/library/search", params={"q": "data", "document_id": "BAD_DOC"}).status_code == 404
