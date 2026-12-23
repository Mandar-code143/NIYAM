from __future__ import annotations

from app.services.ingestion.chunker import chunk_provision, chunk_provisions
from app.services.ingestion.section_parser import ParsedProvision


def _prov(num: str, text: str, p_start: int = 1, p_end: int = 1) -> ParsedProvision:
    return ParsedProvision(
        id=f"DOC_S{num}",
        document_id="DOC",
        provision_type="section",
        provision_number=num,
        heading=f"Heading {num}",
        part_name=None,
        chapter_name="CHAPTER I",
        hierarchy_path=f"CHAPTER I / SECTION {num}",
        full_text=text,
        page_start=p_start,
        page_end=p_end,
        parse_confidence=0.95,
        parse_status="parsed",
        warnings=[],
        text_hash="x" * 64,
    )


def test_one_provision_chunk_and_deterministic_id() -> None:
    p = _prov("43A", "43A. Compensation for failure to protect data.", p_start=21, p_end=22)
    chunks_a = chunk_provision(p, max_chars=3200)
    chunks_b = chunk_provision(p, max_chars=3200)
    assert len(chunks_a) == 1
    assert chunks_a[0].id == "DOC_S43A_C01"
    assert chunks_a[0].page_start == 21
    assert chunks_a[0].page_end == 22
    assert chunks_a[0].text_hash == chunks_b[0].text_hash


def test_long_provision_splits_at_subsection_boundaries() -> None:
    long_text = "\n".join(
        [
            "(1) " + ("alpha " * 60),
            "(2) " + ("beta " * 60),
            "(3) " + ("gamma " * 60),
        ]
    )
    p = _prov("8", long_text, p_start=7, p_end=9)
    chunks = chunk_provision(p, max_chars=500)
    assert len(chunks) >= 3
    assert [c.chunk_index for c in chunks] == list(range(1, len(chunks) + 1))
    assert all(c.section_id == "DOC_S8" for c in chunks)
    assert chunks[0].text.startswith("(1)")


def test_unrelated_provisions_never_merged() -> None:
    p1 = _prov("1", "Short text one.")
    p2 = _prov("2", "Short text two.")
    chunks = chunk_provisions([p1, p2], max_chars=5000)
    assert len(chunks) == 2
    assert chunks[0].section_id == "DOC_S1"
    assert chunks[1].section_id == "DOC_S2"
