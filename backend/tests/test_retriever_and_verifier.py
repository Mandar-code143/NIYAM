from __future__ import annotations

from sqlalchemy.orm import Session

from app.database.models import Document, Section
from app.services.citation_verifier import CitationCandidate, verify_citations
from app.services.retrieval.basic_retriever import retrieve_provisions


def _seed_corpus(db_session: Session) -> None:
    it_act = Document(
        id="IT_ACT_2000",
        title="Information Technology Act, 2000",
        short_title="IT Act, 2000",
        document_type="act",
        jurisdiction="India",
        year=2000,
        issuing_authority="MeitY",
        official_url="https://indiacode.gov.in/handle/123456789/496511",
    )
    spdi = Document(
        id="SPDI_RULES_2011",
        title="IT SPDI Rules, 2011",
        short_title="IT SPDI Rules, 2011",
        document_type="rules",
        jurisdiction="India",
        year=2011,
        issuing_authority="MeitY",
        official_url="https://indiacode.gov.in/handle/123456789/510187",
    )
    db_session.add_all([it_act, spdi])
    db_session.flush()

    db_session.add_all(
        [
            Section(
                id="IT_ACT_2000_S43A",
                document_id="IT_ACT_2000",
                provision_type="section",
                provision_number="43A",
                heading="Compensation for failure to protect data",
                full_text="43A. Where a body corporate handling sensitive personal data is negligent in maintaining reasonable security practices...",
                hierarchy_path="CHAPTER IX / SECTION 43A",
                page_start=21,
                page_end=22,
                parse_status="parsed",
                parse_confidence=0.95,
                text_hash="h1" * 32,
            ),
            Section(
                id="SPDI_RULES_2011_R3",
                document_id="SPDI_RULES_2011",
                provision_type="rule",
                provision_number="3",
                heading="Sensitive personal data or information",
                full_text="3. Sensitive personal data or information means password, financial information, biometric information...",
                hierarchy_path="RULE 3",
                page_start=2,
                page_end=2,
                parse_status="parsed",
                parse_confidence=0.95,
                text_hash="h2" * 32,
            ),
        ]
    )
    db_session.commit()


def test_retriever_exact_keyword_filter_and_no_result(db_session: Session) -> None:
    _seed_corpus(db_session)

    res_43a = retrieve_provisions(db_session, "What does Section 43A of the IT Act cover?")
    assert res_43a.recognized_identifiers == ["43A"]
    assert res_43a.passages[0].section_id == "IT_ACT_2000_S43A"
    assert res_43a.passages[0].retrieval_method == "exact_identifier"

    res_kw = retrieve_provisions(db_session, "biometric password", document_id="SPDI_RULES_2011")
    assert len(res_kw.passages) == 1
    assert res_kw.passages[0].section_id == "SPDI_RULES_2011_R3"

    res_none = retrieve_provisions(db_session, "quantum entanglement astrophysics")
    assert res_none.passages == []


def test_citation_verifier_rules(db_session: Session) -> None:
    _seed_corpus(db_session)
    retrieved = {"IT_ACT_2000_S43A"}

    results = verify_citations(
        db_session,
        [
            CitationCandidate(section_id="IT_ACT_2000_S43A"),  # valid
            CitationCandidate(section_id="IT_ACT_2000_S43A"),  # duplicate removed
            CitationCandidate(section_id="IT_ACT_2000_S999"),  # missing_source
            CitationCandidate(section_id="SPDI_RULES_2011_R3"),  # not_in_retrieved_context
        ],
        retrieved_section_ids=retrieved,
    )
    assert len(results) == 3
    assert results[0].verification_status == "verified_source_reference"
    assert results[0].is_valid is True
    assert results[1].verification_status == "missing_source"
    assert results[1].is_valid is False
    assert results[2].verification_status == "not_in_retrieved_context"
    assert results[2].is_valid is False

    mismatch = verify_citations(
        db_session,
        [
            CitationCandidate(section_id="IT_ACT_2000_S43A", document_id="DPDP_ACT_2023"),
        ],
        retrieved_section_ids=retrieved,
    )
    assert mismatch[0].verification_status == "invalid_identifier"

    bad_num = verify_citations(
        db_session,
        [
            CitationCandidate(section_id="IT_ACT_2000_S43A", provision_number="43"),
        ],
        retrieved_section_ids=retrieved,
    )
    assert bad_num[0].verification_status == "invalid_identifier"

    bad_pages = verify_citations(
        db_session,
        [
            CitationCandidate(section_id="IT_ACT_2000_S43A", page_start=99, page_end=100),
        ],
        retrieved_section_ids=retrieved,
    )
    assert bad_pages[0].verification_status == "invalid_page_range"
