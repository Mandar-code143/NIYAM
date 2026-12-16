from __future__ import annotations

from app.services.ingestion.pdf_extractor import ExtractedPage, PdfExtractionResult
from app.services.ingestion.section_parser import parse_document_provisions


def _make_extraction(doc_id: str, page_texts: list[str]) -> PdfExtractionResult:
    pages = [
        ExtractedPage(
            document_id=doc_id,
            page_number=idx + 1,
            original_text=txt,
            normalized_text=txt,
            character_count=len(txt),
            extraction_status="extracted" if txt.strip() else "empty",
            warnings=[],
            content_hash="h" * 64,
        )
        for idx, txt in enumerate(page_texts)
    ]
    return PdfExtractionResult(
        document_id=doc_id,
        file_path="synthetic.pdf",
        total_pages=len(pages),
        extracted_pages=len(pages),
        review_pages=0,
        empty_pages=0,
        failed_pages=0,
        pages=pages,
    )


def test_act_parser_suffixes_chapters_cross_page_and_clauses() -> None:
    ext = _make_extraction(
        "SYNTH_ACT",
        [
            (
                "CHAPTER IX\nPENALTIES AND COMPENSATION\n"
                "43. Penalty for damage to computer.\u2014If any person without permission—\n"
                "(a) accesses a computer;\n"
                "(b) downloads data,\n"
                "3[43A. Compensation for failure to protect data.\u2014Where a body corporate,\n"
                "possessing sensitive personal data, is negligent—"
            ),
            (
                "(i) in maintaining reasonable security practices;\n"
                "it shall be liable to pay compensation.\n"
                "44. Penalty for failure to furnish information.\u2014Whoever fails to furnish\n"
                "any document shall be liable to penalty."
            ),
        ],
    )
    res = parse_document_provisions("SYNTH_ACT", ext, document_type="act")
    by_num = {p.provision_number: p for p in res.provisions}
    assert set(by_num.keys()) == {"43", "43A", "44"}
    assert by_num["43A"].id == "SYNTH_ACT_S43A"
    assert by_num["43A"].heading == "Compensation for failure to protect data"
    assert by_num["43A"].chapter_name == "CHAPTER IX - PENALTIES AND COMPENSATION"
    assert by_num["43A"].page_start == 1
    assert by_num["43A"].page_end == 2
    assert "(i) in maintaining reasonable security practices" in by_num["43A"].full_text


def test_rules_parser_and_schedule_isolation() -> None:
    ext = _make_extraction(
        "SYNTH_RULES",
        [
            (
                "1. Short title and commencement.\u2014(1) These rules may be called Test Rules, 2025.\n"
                "(2) They shall come into force on publication.\n"
                "2. Definitions.\u2014(1) In these rules—\n"
                "(a) 'Act' means the parent Act.\n"
                "3. Sensitive personal data.\u2014Sensitive personal data includes passwords.\n"
                "FIRST SCHEDULE\n"
                "1. Item one inside schedule must not become Rule 1.\n"
                "2. Item two inside schedule must not become Rule 2."
            )
        ],
    )
    res = parse_document_provisions("SYNTH_RULES", ext, document_type="rules")
    ids = [p.id for p in res.provisions]
    assert ids == [
        "SYNTH_RULES_R1",
        "SYNTH_RULES_R2",
        "SYNTH_RULES_R3",
        "SYNTH_RULES_SCHFIRST_SCHEDULE",
    ]
    assert res.diagnostics.duplicate_ids == []


def test_duplicate_provision_prevention() -> None:
    ext = _make_extraction(
        "DUP_ACT",
        [
            "1. First.\u2014Text one.\n2. Second.\u2014Text two.",
            "2. Second.\u2014Duplicate occurrence should not overwrite or violate uniqueness.",
        ],
    )
    res = parse_document_provisions("DUP_ACT", ext, document_type="act")
    assert [p.id for p in res.provisions] == ["DUP_ACT_S1", "DUP_ACT_S2"]
    assert res.diagnostics.duplicate_ids == [] or "DUP_ACT_S2" in res.diagnostics.duplicate_ids


def test_it_act_profile_skips_front_matter() -> None:
    ext = _make_extraction(
        "IT_ACT_2000",
        [
            "ARRANGEMENT OF SECTIONS\n1. Short title.\n43A. Compensation.",
            "BE it enacted by Parliament as follows:-\nCHAPTER 1\n1. Short title.\u2014(1) This Act is IT Act.\n43A. Compensation for failure to protect data.\u2014Body corporate liability.",
        ],
    )
    res = parse_document_provisions("IT_ACT_2000", ext, document_type="act")
    assert len(res.provisions) == 2
    assert res.provisions[0].page_start == 2
    assert res.provisions[1].provision_number == "43A"
