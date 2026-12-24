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
    assert {
        "IT_ACT_2000",
        "DPDP_ACT_2023",
        "SPDI_RULES_2011",
        "DPDP_RULES_2025",
        "IT_INTERMEDIARY_RULES_2021",
        "IT_INTERMEDIARY_AMENDMENT_2026",
        "DPDP_COMMENCEMENT_2025",
    }.issubset(ids)
    assert SOURCE_BY_ID["DPDP_COMMENCEMENT_2025"].document_type == "notification"
    assert SOURCE_BY_ID["IT_INTERMEDIARY_AMENDMENT_2026"].document_type == "amendment_rules"
    for src in SUPPORTING_SOURCES:
        assert src.verification_status == "metadata_only_unverified"


def test_dpdp_phased_commencement_classification_and_idempotent_sync(tmp_path: Path) -> None:
    # Verify exact G.S.R. 843(E) phase transitions across dates
    assert classify_dpdp_section_status("18", as_of=date(2025, 11, 12)) == (date(2025, 11, 13), "not_yet_in_force")
    assert classify_dpdp_section_status("18", as_of=date(2025, 11, 13)) == (date(2025, 11, 13), "in_force")
    assert classify_dpdp_section_status("6", as_of=date(2026, 11, 12)) == (date(2026, 11, 13), "not_yet_in_force")
    assert classify_dpdp_section_status("6", as_of=date(2026, 12, 24)) == (date(2026, 11, 13), "partially_in_force")
    assert classify_dpdp_section_status("27", as_of=date(2026, 12, 24)) == (date(2026, 11, 13), "partially_in_force")
    assert classify_dpdp_section_status("8", as_of=date(2026, 12, 24)) == (date(2027, 5, 13), "not_yet_in_force")
    assert classify_dpdp_section_status("8", as_of=date(2027, 5, 13)) == (date(2027, 5, 13), "in_force")
    assert classify_dpdp_section_status("1", as_of=date(2026, 12, 24)) == (date(2025, 11, 13), "partially_in_force")
    assert classify_dpdp_section_status("44", as_of=date(2026, 12, 24)) == (date(2025, 11, 13), "partially_in_force")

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
        for num in ("2", "6", "8", "18"):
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

        assert sync_dpdp_legal_status(s, as_of=date(2026, 12, 24)) == 4
        assert sync_dpdp_legal_status(s, as_of=date(2026, 12, 24)) == 4
        rows = {
            r.provision_id: r
            for r in s.scalars(select(LegalStatus)).all()
        }
        assert len(rows) == 4
        assert rows["DPDP_ACT_2023_S18"].status == "in_force"
        assert rows["DPDP_ACT_2023_S6"].status == "partially_in_force"
        assert rows["DPDP_ACT_2023_S8"].status == "not_yet_in_force"
        assert rows["DPDP_ACT_2023_S8"].notification_source_id == DPDP_COMMENCEMENT_SOURCE_ID
    engine.dispose()


def test_intermediary_rules_and_notifications_parse_when_pdfs_present() -> None:
    rules_pdf = PROJECT_ROOT / "data" / "raw" / "IT_INTERMEDIARY_RULES_2021.pdf"
    if not rules_pdf.is_file():
        pytest.skip("Runtime official PDFs are downloaded during install and excluded from source-only ZIP.")

    ex = extract_pdf_pages("IT_INTERMEDIARY_RULES_2021", rules_pdf)
    pr = parse_document_provisions("IT_INTERMEDIARY_RULES_2021", ex, "rules")
    by_num = {p.provision_number: p for p in pr.provisions}
    assert len(pr.provisions) == 23
    assert "3" in by_num and by_num["3"].page_start == 5 and by_num["3"].page_end == 12
    assert "3A" in by_num and "4" in by_num and "19" in by_num
    assert "Non-observance" in (by_num["7"].heading or "")
    assert "Self-Regulating" in (by_num["11"].heading or "")
    assert "Inter-Departmental" in (by_num["14"].heading or "")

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
