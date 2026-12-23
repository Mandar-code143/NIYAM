from __future__ import annotations

from pathlib import Path

import pytest

from app.services.ingestion.pdf_extractor import extract_pdf_pages


def test_extract_valid_multipage_and_unicode(tmp_path: Path, pdf_factory) -> None:
    pdf = pdf_factory(
        tmp_path / "sample.pdf",
        [
            "CHAPTER I\n1. Short title.\u00a7 (1) This Act applies to infor-\nmation systems.",
            "2. Definitions.\u00a7 \"data\" means electronic data.",
        ],
    )
    res = extract_pdf_pages("TEST_DOC", pdf)
    assert res.total_pages == 2
    assert res.extracted_pages == 2
    assert res.failed_pages == 0
    assert res.pages[0].page_number == 1
    assert res.pages[1].page_number == 2
    assert "\u00a7" in res.pages[0].original_text
    assert "information systems" in res.pages[0].normalized_text
    assert len(res.pages[0].content_hash) == 64


def test_extract_empty_and_rotated_pages_emit_warnings(tmp_path: Path, pdf_factory) -> None:
    pdf = pdf_factory(
        tmp_path / "mixed.pdf",
        [
            "1. Valid page with sufficient legal text to pass character threshold.",
            "",
            "2. Rotated page with enough statutory content to extract properly.",
        ],
        rotate_page_idx=2,
    )
    res = extract_pdf_pages("MIXED_DOC", pdf)
    assert res.total_pages == 3
    assert res.pages[0].extraction_status == "extracted"
    assert res.pages[1].extraction_status == "empty"
    assert any("Empty page" in w for w in res.pages[1].warnings)
    assert any("rotation 90" in w for w in res.pages[2].warnings)


def test_extract_invalid_file_raises(tmp_path: Path) -> None:
    bad = tmp_path / "not_a_pdf.pdf"
    bad.write_text("<html>not a pdf</html>", encoding="utf-8")
    with pytest.raises(ValueError):
        extract_pdf_pages("BAD_DOC", bad)
