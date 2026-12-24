from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import PROJECT_ROOT
from app.database.database import create_database_engine, init_database
from app.database.models import Document, LegalStatus, Section
from app.services.ingestion.dpdp_legal_status import (
    DPDP_COMMENCEMENT_SOURCE_ID,
    classify_dpdp_section_status,
    sync_dpdp_legal_status,
)
from app.services.ingestion.pdf_extractor import extract_pdf_pages
from app.services.ingestion.section_parser import parse_document_provisions
from app.services.ingestion.source_registry import SOURCE_BY_ID, SOURCES, SUPPORTING_SOURCES


def test_source_registry_includes_verified_2025_2026_instruments() -> None:
    ids = {s.document_id for s in SOURCES}
    assert ids == {
        "IT_ACT_2000",
        "DPDP_ACT_2023",
        "SPDI_RULES_2011",
        "DPDP_RULES_2025",
        "IT_INTERMEDIARY_RULES_2021",
        "IT_INTERMEDIARY_AMENDMENT_2026",
        "IT_INTERMEDIARY_CORRIGENDUM_2026",
        "DPDP_COMMENCEMENT_2025",
    }
    assert SOURCE_BY_ID["DPDP_COMMENCEMENT_2025"].document_type == "notification"
    assert SOURCE_BY_ID["IT_INTERMEDIARY_CORRIGENDUM_2026"].document_type == "notification"
    assert SOURCE_BY_ID["IT_INTERMEDIARY_AMENDMENT_2026"].document_type == "amendment_rules"
    assert "2026/03/0b576f2071694b52e4cd6bb1b6dfab1e.pdf" in SOURCE_BY_ID["IT_INTERMEDIARY_RULES_2021"].direct_file_url
    assert "2026/03/20c30107195f68865104dd4e16176f4d.pdf" in SOURCE_BY_ID["IT_INTERMEDIARY_CORRIGENDUM_2026"].direct_file_url
    supporting_ids = {s.supporting_id for s in SUPPORTING_SOURCES}
    assert "IT_INTERMEDIARY_CORRIGENDUM_GSR_148E_2026" not in supporting_ids
    for src in SUPPORTING_SOURCES:
        assert src.verification_status == "metadata_only_unverified"


def test_dpdp_phased_commencement_classification_and_idempotent_sync(tmp_path: Path) -> None:
    # Exact G.S.R. 843(E) aggregate section transitions across deterministic dates
    p1 = date(2025, 11, 13)
    p2 = date(2026, 11, 13)
    p3 = date(2027, 5, 13)

    # Phase 1 full section (S.18)
    assert classify_dpdp_section_status("18", as_of=date(2025, 11, 12)) == (p1, "not_yet_in_force")
    assert classify_dpdp_section_status("18", as_of=p1) == (p1, "in_force")
    assert classify_dpdp_section_status("18", as_of=date(2027, 6, 1)) == (p1, "in_force")

    # Phase 3 full section (S.8)
    assert classify_dpdp_section_status("8", as_of=date(2025, 11, 12)) == (p3, "not_yet_in_force")
    assert classify_dpdp_section_status("8", as_of=date(2026, 11, 13)) == (p3, "not_yet_in_force")
    assert classify_dpdp_section_status("8", as_of=date(2027, 5, 12)) == (p3, "not_yet_in_force")
    assert classify_dpdp_section_status("8", as_of=p3) == (p3, "in_force")
    assert classify_dpdp_section_status("8", as_of=date(2027, 6, 1)) == (p3, "in_force")

    # Section 1: only S.1(2) notified in G.S.R. 843(E) — never auto-promoted to in_force
    assert classify_dpdp_section_status("1", as_of=date(2025, 11, 12)) == (p1, "not_yet_in_force")
    assert classify_dpdp_section_status("1", as_of=p1) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("1", as_of=date(2026, 11, 12)) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("1", as_of=p2) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("1", as_of=date(2027, 5, 12)) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("1", as_of=p3) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("1", as_of=date(2027, 6, 1)) == (p1, "partially_in_force")

    # Sections 6 and 27: Phase 2 partial (13 Nov 2026) -> Phase 3 full (13 May 2027)
    for sec_num in ("6", "27"):
        assert classify_dpdp_section_status(sec_num, as_of=date(2025, 11, 12)) == (p2, "not_yet_in_force")
        assert classify_dpdp_section_status(sec_num, as_of=p1) == (p2, "not_yet_in_force")
        assert classify_dpdp_section_status(sec_num, as_of=date(2026, 11, 12)) == (p2, "not_yet_in_force")
        assert classify_dpdp_section_status(sec_num, as_of=p2) == (p2, "partially_in_force")
        assert classify_dpdp_section_status(sec_num, as_of=date(2027, 5, 12)) == (p2, "partially_in_force")
        assert classify_dpdp_section_status(sec_num, as_of=p3) == (p3, "in_force")
        assert classify_dpdp_section_status(sec_num, as_of=date(2027, 6, 1)) == (p3, "in_force")

    # Section 44: Phase 1 partial (13 Nov 2025) -> Phase 3 full (13 May 2027)
    assert classify_dpdp_section_status("44", as_of=date(2025, 11, 12)) == (p1, "not_yet_in_force")
    assert classify_dpdp_section_status("44", as_of=p1) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("44", as_of=date(2026, 11, 12)) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("44", as_of=p2) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("44", as_of=date(2027, 5, 12)) == (p1, "partially_in_force")
    assert classify_dpdp_section_status("44", as_of=p3) == (p3, "in_force")
    assert classify_dpdp_section_status("44", as_of=date(2027, 6, 1)) == (p3, "in_force")

    # Unknown provision returns None
    assert classify_dpdp_section_status("999", as_of=p3) is None

    db_file = tmp_path / "dpdp_ls.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with sf() as s:
        s.add(
            Document(
                id="DPDP_ACT_2023",
                title="DPDP Act, 2023",
                short_title="DPDP Act",
                document_type="act",
                jurisdiction="India",
                year=2023,
                issuing_authority="MeitY",
                official_url="https://www.meity.gov.in/",
                ingestion_status="completed",
                extraction_status="completed",
            )
        )
        for num in ("1", "2", "6", "8", "18", "27", "44"):
            s.add(
                Section(
                    id=f"DPDP_ACT_2023_S{num}",
                    document_id="DPDP_ACT_2023",
                    provision_type="section",
                    provision_number=num,
                    heading=f"Section {num}",
                    full_text="Test text",
                    hierarchy_path=f"SECTION {num}",
                    page_start=1,
                    page_end=1,
                    parse_status="parsed",
                    parse_confidence=0.9,
                    text_hash="h" * 64,
                )
            )
        s.commit()

        # Pre-Phase-3 sync (idempotent)
        assert sync_dpdp_legal_status(s, as_of=date(2026, 12, 25)) == 7
        assert sync_dpdp_legal_status(s, as_of=date(2026, 12, 25)) == 7
        pre_rows = {r.provision_id: r for r in s.scalars(select(LegalStatus)).all()}
        assert len(pre_rows) == 7
        assert pre_rows["DPDP_ACT_2023_S1"].status == "partially_in_force"
        assert pre_rows["DPDP_ACT_2023_S6"].status == "partially_in_force"
        assert pre_rows["DPDP_ACT_2023_S6"].effective_from == p2
        assert pre_rows["DPDP_ACT_2023_S27"].status == "partially_in_force"
        assert pre_rows["DPDP_ACT_2023_S44"].status == "partially_in_force"
        assert pre_rows["DPDP_ACT_2023_S8"].status == "not_yet_in_force"
        assert pre_rows["DPDP_ACT_2023_S18"].status == "in_force"
        assert pre_rows["DPDP_ACT_2023_S8"].notification_source_id == DPDP_COMMENCEMENT_SOURCE_ID

        # Post-Phase-3 transition updates existing rows in place with zero duplicates
        assert sync_dpdp_legal_status(s, as_of=date(2027, 5, 13)) == 7
        post_rows = {r.provision_id: r for r in s.scalars(select(LegalStatus)).all()}
        assert len(post_rows) == 7
        assert post_rows["DPDP_ACT_2023_S1"].status == "partially_in_force"
        assert post_rows["DPDP_ACT_2023_S6"].status == "in_force"
        assert post_rows["DPDP_ACT_2023_S6"].effective_from == p3
        assert post_rows["DPDP_ACT_2023_S27"].status == "in_force"
        assert post_rows["DPDP_ACT_2023_S27"].effective_from == p3
        assert post_rows["DPDP_ACT_2023_S44"].status == "in_force"
        assert post_rows["DPDP_ACT_2023_S44"].effective_from == p3
        assert post_rows["DPDP_ACT_2023_S8"].status == "in_force"
    engine.dispose()


def test_intermediary_rules_and_notifications_parse_when_pdfs_present() -> None:
    import hashlib
    from app.services.ingestion.download_service import read_manifest

    rules_pdf = PROJECT_ROOT / "data" / "raw" / "IT_INTERMEDIARY_RULES_2021.pdf"
    if not rules_pdf.is_file():
        pytest.skip("Runtime official PDFs are downloaded during install and excluded from source-only ZIP.")

    manifest = read_manifest()
    ex = extract_pdf_pages("IT_INTERMEDIARY_RULES_2021", rules_pdf)
    pr = parse_document_provisions("IT_INTERMEDIARY_RULES_2021", ex, "rules")
    by_num = {p.provision_number: p for p in pr.provisions}
    assert len(pr.provisions) == 23
    assert "3" in by_num and by_num["3"].page_start == 5 and by_num["3"].page_end == 13
    assert "3A" in by_num and "4" in by_num and "19" in by_num
    assert "Non-observance" in (by_num["7"].heading or "")
    assert "Self-Regulating" in (by_num["11"].heading or "")
    assert "Inter-Departmental" in (by_num["14"].heading or "")
    # Corrected March 2026 consolidated Rules contain BNS read with BNSS wording
    r3_norm = " ".join(by_num["3"].full_text.split())
    assert "Bharatiya Nyaya Sanhita, 2023 (45 of 2023) read with the Bharatiya Nagarik Suraksha Sanhita, 2023 (46 of 2023)" in r3_norm

    rules_sha = hashlib.sha256(rules_pdf.read_bytes()).hexdigest()
    assert manifest["IT_INTERMEDIARY_RULES_2021"]["sha256"] == rules_sha

    comm_pdf = PROJECT_ROOT / "data" / "raw" / "DPDP_COMMENCEMENT_2025.pdf"
    if comm_pdf.is_file():
        ex2 = extract_pdf_pages("DPDP_COMMENCEMENT_2025", comm_pdf)
        pr2 = parse_document_provisions("DPDP_COMMENCEMENT_2025", ex2, "notification")
        assert len(pr2.provisions) == 1
        assert pr2.provisions[0].parse_status == "needs_review"
        assert "G.S.R. 843(E)" in pr2.provisions[0].full_text

    amd_pdf = PROJECT_ROOT / "data" / "raw" / "IT_INTERMEDIARY_AMENDMENT_2026.pdf"
    if amd_pdf.is_file():
        ex3 = extract_pdf_pages("IT_INTERMEDIARY_AMENDMENT_2026", amd_pdf)
        pr3 = parse_document_provisions("IT_INTERMEDIARY_AMENDMENT_2026", ex3, "amendment_rules")
        assert len(pr3.provisions) == 1
        assert pr3.provisions[0].parse_status == "needs_review"
        assert pr3.provisions[0].page_start == 8
        assert pr3.provisions[0].page_end == 12
        assert "G.S.R." in pr3.provisions[0].full_text and "120(E)" in pr3.provisions[0].full_text
        assert "synthetically generated information" in pr3.provisions[0].full_text
        assert "Bharatiya Nyaya Sanhita, 2023" in pr3.provisions[0].full_text

    corr_pdf = PROJECT_ROOT / "data" / "raw" / "IT_INTERMEDIARY_CORRIGENDUM_2026.pdf"
    if corr_pdf.is_file():
        corr_sha = hashlib.sha256(corr_pdf.read_bytes()).hexdigest()
        assert manifest["IT_INTERMEDIARY_CORRIGENDUM_2026"]["sha256"] == corr_sha
        ex4 = extract_pdf_pages("IT_INTERMEDIARY_CORRIGENDUM_2026", corr_pdf)
        pr4 = parse_document_provisions("IT_INTERMEDIARY_CORRIGENDUM_2026", ex4, "notification")
        assert len(pr4.provisions) == 1
        p4 = pr4.provisions[0]
        assert p4.parse_status == "needs_review"
        assert p4.page_start == 2 and p4.page_end == 2
        norm4 = " ".join(p4.full_text.split())
        assert "G.S.R. 148(E)" in norm4
        assert "26th February, 2026" in norm4
        assert "the Bharatiya Nagarik Suraksha Sanhita, 2023 (46 of 2023)" in norm4
        assert "the Bharatiya Nyaya Sanhita, 2023 (45 of 2023) read with the Bharatiya Nagarik Suraksha Sanhita, 2023 (46 of 2023)" in norm4
        # Ensure Hindi Devanagari script did not leak into the English provision
        assert not any("\u0900" <= ch <= "\u097f" for ch in p4.full_text)
